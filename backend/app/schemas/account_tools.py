from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from app.schemas.auth import UserRead
from app.schemas.ledger import Input, Read, clean_text


class Preferences(Input):
    dashboard_period: Literal["current", "previous"] = "current"
    budget_notifications: bool = True
    recurring_notifications: bool = True
    goal_notifications: bool = True


class AccountSettings(Read):
    profile: UserRead
    preferences: Preferences
    currency: Literal["INR"] = "INR"
    timezone: str
    sample_available: bool


class ProfileInput(Input):
    name: Annotated[str, Field(min_length=1, max_length=100), AfterValidator(clean_text)]


class DeleteAccount(BaseModel):
    model_config = ConfigDict(extra="forbid")
    password: str = Field(min_length=1, max_length=128)
    confirm: Literal[True]


class SampleInput(Input):
    confirm: Literal[True]


class PasswordInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=10, max_length=128)


class NotificationRead(Read):
    id: str
    message: str
    destination: Literal["/budgets", "/recurring", "/goals"]
    created_at: datetime
    read_at: datetime | None


class NotificationList(Read):
    items: list[NotificationRead]
    unread: int
