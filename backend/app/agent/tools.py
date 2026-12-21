from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, timedelta

from fastapi.encoders import jsonable_encoder
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.analysis import financial_plan, forecast, unusual_expenses
from app.agent.schemas import (
    Compare, FinancialPeriod, GoalQuery, History, Monthly, Plan, ProposalInput,
    Records, ResultBlock, ToolData, Upcoming,
)
from app.core.config import Settings
from app.models.planning import RecurringSchedule
from app.schemas.ledger import Input, LedgerQuery
from app.services.analytics import monthly_trend, period_bounds, summarize
from app.services.ledger import ledger_page, month_budgets, percentage
from app.services.planning import goals_for, schedule_view


@dataclass(frozen=True)
class Target:
    kind: str
    id: str
    unambiguous: bool


@dataclass
class ToolContext:
    db: Session
    user_id: str
    today: date
    settings: Settings
    priority: str
    references: dict[str, Target] = field(default_factory=dict)
    proposal: dict | None = None

    def reference(self, kind: str, record_id: str, *, unique: bool = True) -> str:
        for ref, target in self.references.items():
            if (target.kind, target.id) == (kind, record_id):
                if unique:
                    self.references[ref] = Target(kind, record_id, True)
                return ref
        ref = f"r{len(self.references) + 1}"
        self.references[ref] = Target(kind, record_id, unique)
        return ref


@dataclass(frozen=True)
class Tool:
    label: str
    description: str
    schema: type[Input]
    execute: Callable


@dataclass(frozen=True)
class ToolResult:
    model: ToolData
    block: ResultBlock | None


def result(title: str, data: dict, *, model: dict | None = None) -> ToolResult:
    block = ResultBlock(title=title, data=jsonable_encoder(data))
    return ToolResult(block.data if model is None else jsonable_encoder(model), block)


def summary_data(ctx: ToolContext, period: FinancialPeriod) -> dict:
    start, end = period_bounds(period, ctx.today)
    return summarize(ctx.db, ctx.user_id, start, end).model_dump(exclude={"daily", "highest_spending_day"})


def summary(ctx: ToolContext, args: FinancialPeriod) -> ToolResult:
    return result("Financial summary", summary_data(ctx, args))


def comparison(ctx: ToolContext, args: Compare) -> ToolResult:
    first, second = summary_data(ctx, args.first), summary_data(ctx, args.second)
    return result("Period comparison", {
        "first": first, "second": second,
        "expense_change_paise": second["expense_paise"] - first["expense_paise"],
        "expense_change_percent": percentage(second["expense_paise"] - first["expense_paise"], first["expense_paise"]),
        "savings_change_paise": second["net_savings_paise"] - first["net_savings_paise"],
    })


def transaction_view(ctx: ToolContext, row, *, unique: bool) -> tuple[dict, dict]:
    summary = row.model_dump(exclude={"id", "notes", "description"})
    summary["ref"] = ctx.reference(row.kind, row.id, unique=unique)
    return {**summary, "description": row.description}, summary


def transactions(ctx: ToolContext, args: Records) -> ToolResult:
    filters = LedgerQuery(**args.model_dump(), page_size=ctx.settings.agent_max_records)
    page = ledger_page(ctx.db, ctx.user_id, filters)
    private, minimal = [], []
    for row in page.items:
        display, shared = transaction_view(ctx, row, unique=page.total == 1)
        private.append(display)
        minimal.append(shared)
    common = {"matched_count": page.total, "truncated": page.total > len(page.items)}
    return result("Matching transactions", {**common, "rows": private}, model={**common, "rows": minimal})


def trend(ctx: ToolContext, args: History) -> ToolResult:
    return result("Monthly trend", {
        "rows": monthly_trend(ctx.db, ctx.user_id, args.last_month, args.months),
        "method": "Monthly totals from recorded income and expenses.",
    })


def budgets(ctx: ToolContext, args: Monthly) -> ToolResult:
    data = []
    for row in month_budgets(ctx.db, ctx.user_id, args.month, limit=ctx.settings.agent_max_records):
        data.append({**row.model_dump(exclude={"id"}), "ref": ctx.reference("budget", row.id)})
    return result("Budget utilization", {"month": args.month, "rows": data})


def goals(ctx: ToolContext, args: GoalQuery) -> ToolResult:
    target = ctx.references.get(args.ref) if args.ref else None
    if args.ref and (target is None or target.kind != "goal"):
        raise ValueError("Retrieve the savings goals before selecting one")
    private, minimal = [], []
    rows = goals_for(ctx.db, ctx.user_id, ctx.today, target.id if target else None, limit=ctx.settings.agent_max_records)
    if ctx.priority == "build_savings":
        rows.sort(key=lambda row: (row.completed or row.expired, row.remaining_paise, row.target_date, row.id))
    for row in rows:
        shared = {**row.model_dump(exclude={"id", "name", "description"}), "ref": ctx.reference("goal", row.id)}
        private.append({**shared, "name": row.name})
        minimal.append(shared)
    return result("Savings goal progress", {"rows": private}, model={"rows": minimal})


def recurring(ctx: ToolContext, args: Upcoming) -> ToolResult:
    statement = select(RecurringSchedule).where(RecurringSchedule.user_id == ctx.user_id)
    if args.upcoming_only:
        end = ctx.today + timedelta(days=min(args.days, (date.max - ctx.today).days))
        statement = statement.where(RecurringSchedule.active.is_(True), RecurringSchedule.next_due_date <= end)
    rows = ctx.db.scalars(
        statement.order_by(RecurringSchedule.next_due_date.asc().nulls_last(), RecurringSchedule.id)
        .limit(ctx.settings.agent_max_records)
    ).all()
    private, minimal = [], []
    for row in rows:
        shared = schedule_view(row, ctx.today).model_dump(exclude={"id", "description"})
        shared["ref"] = ctx.reference("schedule", row.id)
        private.append({**shared, "description": row.description})
        minimal.append(shared)
    return result("Recurring payments", {"rows": private}, model={"rows": minimal})


def unusual(ctx: ToolContext, args: FinancialPeriod) -> ToolResult:
    start, end = period_bounds(args, ctx.today)
    data = unusual_expenses(ctx.db, ctx.user_id, start, end, ctx.settings.agent_max_records)
    private, minimal = [], []
    for row in data.pop("rows"):
        display, shared = transaction_view(ctx, row, unique=False)
        private.append(display)
        minimal.append(shared)
    return result("Unusual expenses", {**data, "rows": private}, model={**data, "rows": minimal})


def expense_forecast(ctx: ToolContext, args: Plan) -> ToolResult:
    return result("Expense and savings forecasts", forecast(ctx.db, ctx.user_id, ctx.today, args.history_months))


def plan(ctx: ToolContext, args: Plan) -> ToolResult:
    return result("Budget and savings plan", financial_plan(ctx.db, ctx.user_id, ctx.today, args, ctx.priority))


def report(ctx: ToolContext, args: FinancialPeriod) -> ToolResult:
    start, end = period_bounds(args, ctx.today)
    path = f"/api/reports/pdf?period=custom&start={start}&end={end}"
    return result("Financial report", {"start": start, "end": end, "report_path": path},
                  model={"start": start, "end": end, "download_ready": True})


def propose(ctx: ToolContext, args: ProposalInput) -> ToolResult:
    from app.agent.approvals import stage

    if ctx.proposal is not None:
        raise ValueError("This turn already has a proposed batch")
    ctx.proposal = stage(ctx, args)
    return ToolResult({"count": len(args.actions), "state": "awaiting_user_approval"}, None)


TOOLS = {
    "financial_summary": Tool("Retrieving financial totals", "Get income, expenses, net savings and category spending for a calendar period.", FinancialPeriod, summary),
    "compare_periods": Tool("Comparing periods", "Compare two calendar periods, including monthly or yearly changes.", Compare, comparison),
    "find_transactions": Tool("Retrieving transactions", "Filter income or expenses by dates, search, category or amount. A unique match supplies a reference for edits and deletions.", Records, transactions),
    "monthly_trend": Tool("Analysing trends", "Get monthly income, spending and savings rates through the last month specified.", History, trend),
    "budget_utilization": Tool("Checking budgets", "Get limits, usage, and remaining budgets for a month.", Monthly, budgets),
    "savings_goals": Tool("Checking savings goals", "Get contribution totals and goal progress, optionally for a reference from this turn.", GoalQuery, goals),
    "recurring_payments": Tool("Checking recurring payments", "List schedules or upcoming and overdue payment occurrences within a time window.", Upcoming, recurring),
    "unusual_expenses": Tool("Checking unusual expenses", "Find unusually large expenses against category medians.", FinancialPeriod, unusual),
    "forecast_expenses": Tool("Calculating forecasts", "Estimate month-end expenses and future expenses and savings from recorded history.", Plan, expense_forecast),
    "financial_plan": Tool("Calculating a plan", "Calculate budget and savings limits for an optional monthly savings target or a goal with a target date. Proposed income is a separate hypothetical scenario.", Plan, plan),
    "prepare_report": Tool("Preparing a report", "Make a secure PDF download available for the requested period.", FinancialPeriod, report),
    "prepare_changes": Tool("Preparing proposed changes", "Stage all related changes as one batch for human approval. Include exact amounts in INR and complete dates and categories. Changes are never applied by this tool.", ProposalInput, propose),
}
