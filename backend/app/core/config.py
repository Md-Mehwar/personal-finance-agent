from functools import lru_cache
from typing import Self
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_env: str = "development"
    app_timezone: str = "Asia/Kolkata"
    database_url: str = "sqlite:///./finance.db"
    session_cookie_name: str = "pfa_session"
    csrf_cookie_name: str = "pfa_csrf"
    cookie_secure: bool = False
    csv_max_bytes: int = Field(default=1_048_576, ge=1024, le=5_242_880)
    csv_max_rows: int = Field(default=1000, ge=2, le=2000)
    ai_provider: str = "mock"
    openai_api_key: SecretStr | None = None
    openai_model: str | None = None
    gemini_api_key: SecretStr | None = None
    gemini_model: str = "gemini-3.5-flash-lite"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)

    @field_validator("app_timezone")
    @classmethod
    def validate_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise ValueError("APP_TIMEZONE must be a valid IANA timezone") from exc
        return value

    @field_validator("ai_provider")
    @classmethod
    def validate_ai_provider(cls, value: str) -> str:
        normalized = value.strip().lower()
        if normalized not in {"mock", "openai", "gemini"}:
            raise ValueError("AI_PROVIDER must be 'mock', 'openai', or 'gemini'")
        return normalized

    @model_validator(mode="after")
    def validate_production_cookies(self) -> Self:
        if self.app_env.strip().lower() == "production" and not self.cookie_secure:
            raise ValueError("Production requires COOKIE_SECURE=true and HTTPS")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
