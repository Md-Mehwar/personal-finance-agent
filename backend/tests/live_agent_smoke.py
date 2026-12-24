"""Opt-in Gemini smoke tests using a disposable ledger and synthetic data."""
import argparse
import logging
import os
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from zoneinfo import ZoneInfo

logging.disable(logging.CRITICAL)


def run(directory: str, scenario: str) -> None:
    os.environ.update(AI_PROVIDER="gemini", APP_ENV="test", COOKIE_SECURE="false",
                      DATABASE_URL=f"sqlite:///{Path(directory) / 'live.sqlite'}")
    from fastapi.testclient import TestClient
    from app.core.config import get_settings
    from app.core.database import Base, engine
    from app.main import app
    from app.services.analytics import month_offset
    from tests.conftest import add_expense, csrf, register

    settings = get_settings()
    if not settings.gemini_api_key or not settings.gemini_api_key.get_secret_value().strip():
        raise SystemExit("No configured Gemini credential for live verification.")
    Base.metadata.create_all(engine)

    with TestClient(app) as client, TestClient(app) as other:
        register(client, "agent-v3-live-owner@example.com", "Synthetic V3 Owner")
        register(other, "agent-v3-live-isolation@example.com", "Synthetic V3 Other")
        add_expense(other, description="Synthetic other account purchase", amount="7777.77", date="2024-11-11")

        def request(path, payload, method="POST"):
            response = client.request(method, "/api" + path, headers={"X-CSRF-Token": csrf(client)}, json=payload)
            if response.is_error:
                code = response.json().get("error", {}).get("code", "unknown")
                print(f"Live endpoint stopped with HTTP {response.status_code}, code {code}.", flush=True)
                raise SystemExit(2)
            return response.json() if response.status_code != 204 else None

        request("/agent/preferences", {"enabled": True, "external_consent": True, "timezone": "Asia/Kolkata", "priority": "balanced"}, "PUT")
        cid = request("/agent/conversations", {"title": "Synthetic V3 live check"})["id"]
        today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
        current = today.isoformat()[:7]
        for offset in (1, 2, 3):
            month = month_offset(current, -offset)
            add_expense(client, description="Synthetic household spending", amount="17000", date=month + "-04", key=f"live-history-{offset}")
            result = client.post("/api/income", headers={"X-CSRF-Token": csrf(client), "Idempotency-Key": f"live-salary-{offset}"},
                                 json={"description": "Synthetic payroll", "amount": "30000", "income_date": month + "-10", "category": "Salary"})
            assert result.status_code == 201
        add_expense(client, description="Synthetic November item", amount="125", date="2024-11-11", key="live-november")
        add_expense(client, description="Synthetic October item", amount="95", date="2024-10-11", key="live-october")

        def ask(text: str, label: str):
            answer = request(f"/agent/conversations/{cid}/messages", {"text": text})
            events = answer["message"]["details"]["events"]
            outcomes = [event["tool"] for event in events if event["status"] != "failed"]
            print(label + ": " + ", ".join(outcomes), flush=True)
            return answer, outcomes

        if scenario in {"all", "analysis"}:
            first, names = ask("Tell me my November 2024 spending total and check it for unusual expenses.", "Multi-tool analysis")
            assert {"financial_summary", "unusual_expenses"}.issubset(names)
            assert any(
                block["data"].get("expense_paise") == 12500 for block in first["message"]["details"]["blocks"])

            answer, names = ask("Compare that month with October 2024.", "Contextual follow-up")
            assert "compare_periods" in names
            period_block = next(b["data"] for b in answer["message"]["details"]["blocks"] if b["title"] == "Period comparison")
            assert {period_block["first"]["expense_paise"], period_block["second"]["expense_paise"]} == {12500, 9500}

        if scenario in {"all", "approval"}:
            expense_prompt = f"On {today} I spent ₹350 on lunch and ₹120 on a bus fare. Add both expenses, using Food and Dining and Transportation."
            answer, names = ask(expense_prompt, "Multi-transaction proposal")
            assert "prepare_changes" in names and len(answer["approval"]["preview"]) == 2
            before = len(client.get("/api/expenses").json()["items"])
            rejected = request(f"/agent/approvals/{answer['approval']['id']}/decision", {"decision": "reject"})
            assert rejected["status"] == "rejected" and len(client.get("/api/expenses").json()["items"]) == before
            print("Rejected action left records unchanged.", flush=True)

            request("/budgets", {"month": current, "category": "Overall", "amount": "4000"})
            answer, names = ask(expense_prompt + " Check the existing overall budget, then show my remaining budget after I approve both expenses.", "Approval with budget check")
            approved_path = f"/agent/approvals/{answer['approval']['id']}/decision"
            approved = request(approved_path, {"decision": "approve"})
            assert approved["status"] == "completed"
            assert {record["amount_paise"] for record in approved["result"]["records"]} == {35000, 12000}
            assert request(approved_path, {"decision": "approve"}) == approved
            assert len(client.get("/api/expenses").json()["items"]) == before + 2
            print("Approval saved exactly two expenses. Replay returned the same result.", flush=True)

        if scenario in {"all", "planning"}:
            _, names = ask("I want to save ₹60,000 for a laptop in six months. Analyse my spending and calculate a savings plan.", "Savings planning")
            assert "financial_plan" in names

            for budget in client.get(f"/api/budgets?month={current}").json():
                request("/budgets/" + budget["id"], None, "DELETE")
            answer, names = ask(f"On {today} I received ₹25,000 as salary. Add it, analyse my previous three completed months, and create an overall budget for {current} that helps me save ₹8,000 monthly. Treat the new salary as one-time until approved.", "Income and budget workflow")
            assert "financial_plan" in names and "prepare_changes" in names
            verify = request(f"/agent/approvals/{answer['approval']['id']}/decision", {"decision": "approve"})
            assert verify["status"] == "completed"
            assert {record["kind"] for record in verify["result"]["records"]} == {"income", "budget"}
            print("Synthetic live workflow checks passed.", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run explicitly authorized synthetic Gemini workflows.")
    parser.add_argument("--scenario", choices=("all", "analysis", "approval", "planning"), default="all")
    args = parser.parse_args()
    if os.environ.get("PFA_LIVE_GEMINI") != "1":
        parser.error("Set PFA_LIVE_GEMINI=1 to authorize external requests using synthetic fixtures.")
    with TemporaryDirectory(prefix="pfa-v3-live-") as path:
        try:
            run(path, args.scenario)
        except (AssertionError, KeyError, StopIteration, TypeError) as failure:
            print("Live verification stopped on a workflow assertion:", type(failure).__name__, flush=True)
            raise SystemExit(3) from None


if __name__ == "__main__":
    main()
