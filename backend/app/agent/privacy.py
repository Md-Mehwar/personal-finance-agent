import re

from app.core.config import Settings

_SENSITIVE = re.compile(
    r"\b(?:AIza[\w-]{35}|AQ\.[\w-]{30,}|sk-[\w-]{24,}|gh[pousr]_[A-Za-z0-9]{25,})(?![\w-])"
    r"|[\w.+%-]+@[\w.-]+\.[A-Za-z]{2,}"
    r"|\b(?:postgres(?:ql)?(?:\+\w+)?|mysql|redis)://[^\s]+"
    r"|\b(?:password|session[_ -]?token|api[_ -]?key|authorization|cookie)\s*[:=]\s*[^\s]+"
    r"|(?<!\d)(?:\d[ -]?){12,19}(?!\d)",
    re.IGNORECASE,
)


def redact(text: str, settings: Settings) -> str:
    for secret in (settings.gemini_api_key, settings.openai_api_key):
        if secret and (value := secret.get_secret_value().strip()):
            text = text.replace(value, "[redacted]")
    return _SENSITIVE.sub("[redacted]", text)
