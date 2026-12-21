import re
from calendar import month_name
from datetime import date, timedelta
from decimal import Decimal

from app.agent.planner import Call, Step
from app.ai.provider import suggest_category
from app.core.config import Settings
from app.services.analytics import month_offset
from app.services.monthly import parse_month

_AMOUNTS = re.compile(r"(?:₹\s*|rs\.?\s*|inr\s+|(?<=spent\s)|(?<=add\s)|(?<=and\s))([\d,]+(?:\.\d{1,2})?)", re.I)
_MONTHS = {name.lower(): f"{index:02d}" for index, name in enumerate(month_name) if name}


class MockPlanner:
    """Deterministic, offline prompts for development and browser verification."""

    def __init__(self, settings: Settings, question: str, context: dict):
        self.settings = settings
        self.question = question
        self.text = question.lower()
        self.today = date.fromisoformat(context["today"])
        current = self.today.isoformat()[:7]
        self.month = month_offset(current, -1) if "last month" in self.text else current
        for name, number in _MONTHS.items():
            if match := re.search(rf"\b{name}(?:\s+(\d{{4}}))?\b", self.text):
                self.month = f"{match[1] or self.today.year}-{number}"
                break
        self.prior = next(iter(reversed(context["recent_periods"])), None)
        self.calls: list[Call] = []
        self.answer = "The figures below come from your recorded financial data."
        self.clarification = False
        self._prepare()

    def _add(self, name: str, **args) -> None:
        self.calls.append(Call(name, args))

    def _prepare(self) -> None:
        text, month = self.text, self.month
        amounts = [(hit, hit[1].replace(",", "")) for hit in _AMOUNTS.finditer(self.question)]
        if "report" in text:
            if "quarter" in text or "three months" in text:
                last = month_offset(self.today.isoformat()[:7], -1)
                first = month_offset(last, -2)
                start, end = parse_month(first)[0], parse_month(last)[1]
                period = {"period": "custom", "start": start.isoformat(), "end": end.isoformat()}
            else:
                period = {"month": month}
            self._add("financial_summary", **period)
            self._add("unusual_expenses", **period)
            self._add("prepare_report", **period)
        elif ("spent" in text or "salary" in text) and amounts and "how much" not in text:
            day = self.today - timedelta(days=1) if "yesterday" in text else self.today
            actions = []
            for index, (match, value) in enumerate(amounts):
                label = self.question[match.end():amounts[index + 1][0].start() if index + 1 < len(amounts) else None]
                label = re.split(r"\b(?:today|yesterday|and|add|then)\b|[.!?]", label, maxsplit=1, flags=re.I)[0].strip(" ,-")
                label = re.sub(r"^(?:on|for|as)\s+", "", label, flags=re.I).strip()
                if "salary" in text:
                    actions.append({"action": "create_income", "data": {
                        "description": label or "Salary", "amount": value, "income_date": day.isoformat(), "category": "Salary",
                    }})
                    break
                if not label:
                    break
                category = "Transportation" if "transport" in label.lower() else suggest_category(label, self.settings)
                actions.append({"action": "create_expense", "data": {
                    "description": label, "amount": value, "expense_date": day.isoformat(), "category": category,
                }})
            if len(actions) != len(amounts) and "salary" not in text:
                self.answer, self.clarification = "What did you purchase for each of those amounts?", True
                return
            if "budget" in text:
                self._add("budget_utilization", month=day.isoformat()[:7])
            if "budget" in text and "salary" in text:
                target = amounts[-1][1] if len(amounts) > 1 else None
                self._add("financial_plan", target=target, proposed_income=actions[0]["data"]["amount"])
                self.pending_income = actions
            else:
                self._add("prepare_changes", actions=actions, check_budget="budget" in text)
        elif "forecast" in text or "month-end" in text or "likely to spend" in text:
            self._add("monthly_trend", last_month=month, months=3)
            self._add("forecast_expenses")
        elif "save" in text or "create a budget" in text or "budget for me" in text:
            args = {"target": amounts[0][1]} if amounts else {}
            if "laptop" in text:
                match = re.search(r"\bin (\d{1,2}) months", text)
                months = int(match[1]) if match else 6 if "six months" in text else 0
                if months:
                    target_month = month_offset(self.today.isoformat()[:7], months)
                    args["target_date"] = parse_month(target_month)[1].isoformat()
            if "create" in text and "food budget" in text and amounts:
                self._add("budget_utilization", month=month)
                self._add("prepare_changes", actions=[{"action": "create_budget",
                          "data": {"month": month, "category": "Food and Dining", "amount": amounts[0][1]}}])
            else:
                self._add("financial_plan", **args)
                if "target_date" in args and "laptop" in text and "goal" in text:
                    self.pending_goal = {"name": "Laptop", "target_date": args["target_date"], "target": args["target"]}
        elif "compare" in text and ("months" in text or "three" in text):
            self._add("monthly_trend", last_month=month_offset(self.today.isoformat()[:7], -1), months=3)
            self._add("unusual_expenses", month=month)
        elif "compare" in text:
            self._add("compare_periods", first={"month": self.prior or month_offset(month, -1)}, second={"month": month})
        elif "goal" in text:
            self._add("savings_goals")
        elif "recurring" in text or "upcoming" in text:
            self._add("recurring_payments")
        elif "budget" in text:
            self._add("budget_utilization", month=month)
        elif "delete" in text or "change" in text or "update" in text:
            self.answer, self.clarification = "Which transaction should I change? Please supply its exact date, description, and amount.", True
        elif "last week" in text or "transactions" in text or "show all" in text:
            last = self.today - timedelta(days=self.today.weekday() + 1)
            self._add("find_transactions", start=(last - timedelta(days=6)).isoformat(), end=last.isoformat(),
                      kind="expense" if "expense" in text else None)
        elif any(word in text for word in ("spend", "spent", "expense", "income", "analyse", "analyze", "savings")):
            self._add("financial_summary", month=month)
        else:
            self.answer, self.clarification = "What period, budget, goal, or transaction would you like me to look at?", True

    def next(self, _time_left: float) -> Step:
        if self.calls:
            return Step([self.calls.pop(0)])
        return Step([Call("finish", {"message": self.answer, "clarification": self.clarification})])

    def observe(self, observations: list[tuple[Call, dict]]) -> None:
        for call, data in observations:
            if call.name != "financial_plan":
                continue
            if hasattr(self, "pending_income"):
                actions = self.pending_income
                if (recommended := data.get("recommended_budget_paise")) and recommended > 0:
                    actions = [*actions, {"action": "create_budget", "data": {
                        "month": self.month, "category": "Overall", "amount": str(Decimal(recommended) / 100),
                    }}]
                self._add("prepare_changes", actions=actions, check_budget=True)
            if hasattr(self, "pending_goal") and data.get("possible_at_estimated_limits") is not None:
                self._add("prepare_changes", actions=[{"action": "create_goal", "data": self.pending_goal}])
