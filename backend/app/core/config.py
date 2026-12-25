from functools import lru_cache
from typing import Literal, Self
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import certifi
from pydantic import Field, SecretStr, ValidationError, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError


class Settings(BaseSettings):
    app_env: Literal["development", "test", "production"] = "development"
    pfa_deployment: Literal["render", "vercel"] = "render"
    frontend_origin: str = ""
    backend_url: str = ""
    health_only: bool = False
    pfa_proxy_secret: SecretStr | None = None
    log_level: Literal["debug", "info", "warning", "error"] = "info"
    session_hours: int = Field(default=168, ge=1, le=720)
    request_max_bytes: int = Field(default=65_536, ge=1024, le=262_144)
    download_max_bytes: int = Field(default=4_000_000, ge=1024, le=4_000_000)
    pdf_max_rows: int = Field(default=100, ge=1, le=200)
    pdf_max_budget_rows: int = Field(default=360, ge=1, le=1000)
    pdf_max_per_minute: int = Field(default=4, ge=1, le=30)
    app_timezone: str = "Asia/Kolkata"
    database_url: str = Field(default="sqlite:///./finance.db", repr=False)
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
    ai_enabled: bool = True
    agent_max_concurrent: int = Field(default=2, ge=1, le=4)
    agent_max_calls: int = Field(default=8, ge=1, le=20)
    agent_max_iterations: int = Field(default=8, ge=2, le=20)
    agent_timeout_seconds: int = Field(default=50, ge=5, le=120)
    agent_context_messages: int = Field(default=8, ge=2, le=30)
    agent_input_tokens: int = Field(default=24_000, ge=4096, le=80_000)
    agent_output_tokens: int = Field(default=1400, ge=256, le=4096)
    agent_max_retries: int = Field(default=1, ge=0, le=3)
    agent_max_records: int = Field(default=20, ge=1, le=50)
    agent_user_daily_calls: int = Field(default=60, ge=1, le=10_000)
    agent_global_daily_calls: int = Field(default=300, ge=1, le=100_000)
    agent_approval_minutes: int = Field(default=15, ge=1, le=120)

    model_config = SettingsConfigDict(
        env_file=".env", extra="ignore", case_sensitive=False, hide_input_in_errors=True,
    )

    @property
    def production(self) -> bool:
        return self.app_env == "production"

    @property
    def serverless(self) -> bool:
        return self.pfa_deployment == "vercel"

    @property
    def ai_configured(self) -> bool:
        if self.ai_provider == "gemini":
            return bool(self.gemini_api_key and self.gemini_api_key.get_secret_value().strip() and self.gemini_model.strip())
        if self.ai_provider == "openai":
            return bool(self.openai_api_key and self.openai_api_key.get_secret_value().strip() and self.openai_model)
        return True

    @property
    def allowed_hosts(self) -> list[str]:
        return [urlsplit(self.backend_url).hostname] if self.production else ["*"]

    @field_validator("backend_url", "frontend_origin")
    @classmethod
    def validate_origin(cls, value: str) -> str:
        if not value:
            return value
        url = urlsplit(value)
        if (not url.hostname or value != f"https://{url.hostname}" or "." not in url.hostname
                or not all(part.isascii() and part.replace("-", "").isalnum() for part in url.hostname.split("."))):
            raise ValueError("Use an exact HTTPS origin with no port, path or trailing slash.")
        return value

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
    def validate_production(self) -> Self:
        if self.serverless:
            if not self.production or not self.frontend_origin:
                raise ValueError("Vercel requires production mode and an exact frontend origin.")
            if self.backend_url and self.backend_url != self.frontend_origin:
                raise ValueError("The Vercel frontend and API must share one origin.")
            self.backend_url = self.frontend_origin
        if not self.production:
            return self
        if not self.cookie_secure or not self.backend_url:
            raise ValueError("Production requires COOKIE_SECURE=true and BACKEND_URL.")
        if self.log_level == "debug":
            raise ValueError("Debug logging is disabled in production.")
        for field in ("session_cookie_name", "csrf_cookie_name"):
            name = getattr(self, field)
            if not name.startswith("__Host-"):
                setattr(self, field, "__Host-" + name)
        if self.session_cookie_name == self.csrf_cookie_name:
            raise ValueError("Session and CSRF cookies must have distinct names.")
        if not self.health_only and not self.serverless:
            if not self.frontend_origin or self.frontend_origin == self.backend_url:
                raise ValueError("Set the exact public FRONTEND_ORIGIN.")
            secret = self.pfa_proxy_secret.get_secret_value() if self.pfa_proxy_secret else ""
            if len(secret) < 32 or not secret.isascii() or not secret.isalnum():
                raise ValueError("PFA_PROXY_SECRET must contain at least 32 ASCII letters or digits.")
        if self.agent_timeout_seconds > 50 or self.csv_max_bytes > 4_000_000:
            raise ValueError("The production proxy requires AGENT_TIMEOUT_SECONDS <= 50 and CSV_MAX_BYTES <= 4000000.")
        if self.ai_enabled:
            if self.serverless and self.ai_provider == "mock":
                if self.gemini_api_key or self.openai_api_key:
                    raise ValueError("Remove external provider keys from the simulated demo.")
            elif self.ai_provider != "gemini" or not self.ai_configured:
                raise ValueError("Enabled production AI requires Gemini and GEMINI_API_KEY.")
            if self.ai_provider == "gemini" and self.gemini_model != "gemini-3.5-flash-lite":
                raise ValueError("Only the reviewed Gemini model is enabled for this deployment.")
        self.database_url = self.production_database_url(self.database_url)
        if self.serverless and "-pooler." not in make_url(self.database_url).host:
            raise ValueError("Vercel requires the pooled Neon URL. Use a direct URL only for migrations.")
        return self

    @staticmethod
    def production_database_url(value: str) -> str:
        url = make_url(value)
        if (url.drivername not in {"postgres", "postgresql", "postgresql+psycopg"}
                or not url.host or not url.host.endswith(".neon.tech")
                or not (url.username and url.password and url.database)
                or url.query.get("sslmode") not in {"require", "verify-full"}
                or set(url.query) - {"sslmode", "channel_binding", "sslrootcert"}):
            raise ValueError("Use the TLS-enabled Neon PostgreSQL connection from the Connect dialog.")
        # Psycopg's macOS binary can have an empty OpenSSL system trust store.
        # Always use the packaged public roots, never a CA path supplied by the URI.
        url = url.set(drivername="postgresql+psycopg").update_query_dict({
            "sslmode": "verify-full", "sslrootcert": certifi.where(), "channel_binding": "require",
        })
        return url.render_as_string(hide_password=False)


@lru_cache
def get_settings() -> Settings:
    try:
        return Settings()
    except (ValidationError, ValueError, ArgumentError) as exc:
        # Never print the rejected input, even for malformed credentials.
        fields = ", ".join(str(item["loc"][0]) for item in exc.errors() if item["loc"]) if isinstance(exc, ValidationError) else ""
        raise RuntimeError(f"Invalid application settings. Check production configuration. {fields}") from None
