from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.common import Category
from app.services.monthly import parse_month


class AIUnavailable(Exception):
    def __init__(self, message: str = "The AI service is unavailable right now.", status_code: int = 503, *, retryable: bool = False):
        self.message = message
        self.status_code = status_code
        self.retryable = retryable
        super().__init__(message)


class InvalidAIResponse(Exception):
    pass


SpendingView = Literal["total", "count", "top", "breakdown", "category"]
Clarification = Literal["month", "question"]
SPENDING_TOOL = "get_monthly_spending"


class SpendingToolArguments(BaseModel):
    model_config = ConfigDict(extra="forbid")

    month: str = Field(description="A calendar month in YYYY-MM format")
    view: SpendingView
    category: Category | None

    @model_validator(mode="after")
    def validate_arguments(self):
        parse_month(self.month)
        if (self.view == "category") != (self.category is not None):
            raise ValueError("Provide a category only for the category view")
        return self
