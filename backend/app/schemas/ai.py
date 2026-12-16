from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.common import Category


class CategorySuggestionRequest(BaseModel):
    description: str = Field(min_length=1, max_length=240)

    model_config = ConfigDict(extra="forbid")

    @field_validator("description")
    @classmethod
    def normalize_description(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Description is required")
        return value


class CategorySuggestion(BaseModel):
    category: Category
