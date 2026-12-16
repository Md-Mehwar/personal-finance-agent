from pydantic import BaseModel, ConfigDict, Field


class MonthlyStats(BaseModel):
    month: str
    total_paise: int
    expense_count: int
    category_totals: dict[str, int]


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=500)
    context: str | None = Field(default=None, max_length=500)

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ChatResponse(BaseModel):
    answer: str
    month: str | None = None
    clarification_needed: bool = False
