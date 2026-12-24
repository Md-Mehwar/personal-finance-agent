from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import AfterValidator, Field, JsonValue, model_validator

from app.schemas.analytics import PeriodQuery
from app.schemas.expense import ExpenseCreate
from app.schemas.common import Category
from app.schemas.ledger import BudgetInput, Day, Description, IncomeCategory, IncomeInput, Input, LedgerFilters, Money, Month, Notes, Read, clean_text
from app.schemas.planning import ConfirmOccurrence, ContributionInput, GoalInput, ScheduleInput

ShortText = Annotated[str, Field(min_length=1, max_length=100), AfterValidator(clean_text)]
Prompt = Annotated[str, Field(min_length=1, max_length=1600), AfterValidator(clean_text)]
Reference = Annotated[str, Field(pattern=r"^[a-z][0-9]{1,3}$")]
TimePriority = Literal["balanced", "reduce_spending", "build_savings"]
ToolData = dict[str, JsonValue]


class MessageInput(Input):
    text: Prompt
    run_id: UUID | None = None


class CancelInput(Input):
    run_id: UUID


class ConversationInput(Input):
    title: ShortText = "New conversation"


class PreferenceInput(Input):
    enabled: bool
    external_consent: bool = False
    timezone: Annotated[str, Field(max_length=64)]
    priority: TimePriority = "balanced"

    @model_validator(mode="after")
    def valid_timezone(self):
        try:
            ZoneInfo(self.timezone)
        except (ZoneInfoNotFoundError, ValueError) as error:
            raise ValueError("Choose a valid IANA timezone") from error
        return self


class Finish(Input):
    message: Annotated[str, Field(min_length=1, max_length=1200), AfterValidator(clean_text)]
    clarification: bool = False


class FinancialPeriod(PeriodQuery):
    """Calendar month, year, or explicit dates."""


class Compare(Input):
    first: FinancialPeriod
    second: FinancialPeriod


class Records(LedgerFilters):
    """Find account transactions using concrete dates or a search phrase."""

    @model_validator(mode="after")
    def bound_window(self):
        if self.start is not None and self.end is not None and (self.end - self.start).days > 366:
            raise ValueError("Choose a transaction window of at most one year")
        return self


class Monthly(Input):
    month: Month


class History(Input):
    last_month: Month
    months: int = Field(default=3, ge=2, le=12, strict=True)


class GoalQuery(Input):
    ref: Reference | None = None


class Upcoming(Input):
    days: int = Field(default=30, ge=0, le=90, strict=True)
    upcoming_only: bool = True


class Plan(Input):
    history_months: int = Field(default=3, ge=2, le=12, strict=True)
    target: Money | None = None
    target_date: Day | None = None
    proposed_income: Money | None = None

    @model_validator(mode="after")
    def dated_target(self):
        if self.target_date is not None and self.target is None:
            raise ValueError("A dated goal needs a target amount")
        return self


class CreateExpense(Input):
    action: Literal["create_expense"]
    data: ExpenseCreate


class CreateIncome(Input):
    action: Literal["create_income"]
    data: IncomeInput


class ExpensePatch(Input):
    description: Description | None = None
    amount: Money | None = None
    expense_date: Day | None = None
    category: Category | None = None


class IncomePatch(Input):
    description: Description | None = None
    amount: Money | None = None
    income_date: Day | None = None
    category: IncomeCategory | None = None
    notes: Notes | None = None


class UpdateExpense(Input):
    action: Literal["update_expense"]
    ref: Reference
    data: ExpensePatch


class UpdateIncome(Input):
    action: Literal["update_income"]
    ref: Reference
    data: IncomePatch


class DeleteTransaction(Input):
    action: Literal["delete_transaction"]
    ref: Reference


class CreateBudget(Input):
    action: Literal["create_budget"]
    data: BudgetInput


class UpdateBudget(Input):
    action: Literal["update_budget"]
    ref: Reference
    data: BudgetInput


class CreateGoal(Input):
    action: Literal["create_goal"]
    data: GoalInput


class AddContribution(Input):
    action: Literal["add_contribution"]
    ref: Reference
    data: ContributionInput


class CreateSchedule(Input):
    action: Literal["create_schedule"]
    data: ScheduleInput


class UpdateSchedule(Input):
    action: Literal["update_schedule"]
    ref: Reference
    data: ScheduleInput


class ConfirmSchedule(Input):
    action: Literal["confirm_schedule"]
    ref: Reference
    data: ConfirmOccurrence


Action = Annotated[
    CreateExpense | CreateIncome | UpdateExpense | UpdateIncome | DeleteTransaction | CreateBudget | UpdateBudget
    | CreateGoal | AddContribution | CreateSchedule | UpdateSchedule | ConfirmSchedule,
    Field(discriminator="action"),
]


class ProposalInput(Input):
    actions: Annotated[list[Action], Field(min_length=1, max_length=8)]
    check_budget: bool = False


class Decision(Input):
    decision: Literal["approve", "reject"]
    confirm_destructive: bool = False


class ResultBlock(Read):
    title: str
    data: ToolData


class ToolEvent(Read):
    tool: str
    label: str
    status: Literal["completed", "failed", "proposed"]


class ConversationView(Read):
    id: str
    title: str
    updated_at: datetime


class MessageView(Read):
    id: int
    role: str
    text: str
    details: dict
    created_at: datetime


class ApprovalView(Read):
    id: str
    status: str
    expires_at: datetime
    preview: list[dict]
    ledger_change: dict[str, int]
    result: dict | None


class ConversationDetail(ConversationView):
    messages: list[MessageView]
    approvals: list[ApprovalView]
    active: bool
    older_messages: bool
    activity: list[ToolEvent]


class TurnResult(Read):
    message: MessageView
    approval: ApprovalView | None = None
