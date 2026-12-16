import json
from datetime import datetime

import httpx
import openai
import pytest

from app.ai import provider
from app.ai.provider import AIUnavailable, InvalidAIResponse, interpret_spending_question, suggest_category
from app.core.config import Settings


@pytest.fixture
def mock_openai(monkeypatch):
    sdk = openai.OpenAI

    def install(handler):
        def create_client(**kwargs):
            return sdk(**kwargs, http_client=httpx.Client(transport=httpx.MockTransport(handler)))

        monkeypatch.setattr(openai, "OpenAI", create_client)
        return Settings(ai_provider="openai", openai_api_key="test-placeholder", openai_model="test-model")

    return install


def _text_response(text: str) -> httpx.Response:
    return httpx.Response(200, json={"status": "completed", "output": [{
        "type": "message", "role": "assistant", "status": "completed", "content": [
            {"type": "output_text", "text": text, "annotations": []},
        ],
    }]})


@pytest.mark.parametrize("name, arguments, accepted", [
    ("get_monthly_spending", {"month": "2024-11", "view": "count", "category": None}, True),
    ("get_monthly_spending", {"month": "2024-11", "view": "count", "category": None, "user_id": "other"}, False),
    ("get_monthly_spending", {"month": "2024-12", "view": "count", "category": None}, False),
    ("get_monthly_spending", {"month": "2024-11", "view": "category", "category": "Unsupported"}, False),
    ("unknown_function", {"month": "2024-11", "view": "count", "category": None}, False),
])
def test_responses_tool_arguments_are_revalidated(mock_openai, name, arguments, accepted):
    def respond(request):
        body = json.loads(request.content)
        assert request.url.path == "/v1/responses"
        assert body["store"] is False and body["parallel_tool_calls"] is False
        tool, = body["tools"]
        assert tool["name"] == "get_monthly_spending" and tool["strict"] is True
        assert set(tool["parameters"]["properties"]) == {"month", "category", "view"}
        return httpx.Response(200, json={"status": "completed", "output": [{
            "type": "function_call", "name": name, "arguments": json.dumps(arguments), "call_id": "test-call",
        }]})

    settings = mock_openai(respond)
    question = "How many expenses did I record in November 2024?"
    if accepted:
        assert interpret_spending_question(question, None, settings).model_dump() == arguments
    else:
        with pytest.raises(InvalidAIResponse):
            interpret_spending_question(question, None, settings)


def test_structured_category_and_clarification(mock_openai):
    settings = mock_openai(lambda _request: _text_response('{"category":"Groceries"}'))
    assert suggest_category("Supermarket", settings) == "Groceries"
    settings = mock_openai(lambda _request: _text_response('{"category":"Unknown"}'))
    with pytest.raises(InvalidAIResponse):
        suggest_category("Supermarket", settings)
    settings = mock_openai(lambda _request: _text_response('{"clarification":"question"}'))
    assert interpret_spending_question("Hi", None, settings) == "question"


@pytest.mark.parametrize("upstream, expected", [(401, 503), (429, 429), ("timeout", 503), ("network", 503)])
def test_provider_errors_have_safe_statuses(mock_openai, upstream, expected):
    def respond(request):
        if upstream == "timeout":
            raise httpx.ReadTimeout("timeout", request=request)
        if upstream == "network":
            raise httpx.ConnectError("network", request=request)
        return httpx.Response(upstream, json={"error": {"message": "provider response detail"}})

    with pytest.raises(AIUnavailable) as failure:
        suggest_category("Coffee", mock_openai(respond))
    assert failure.value.status_code == expected
    assert "provider response detail" not in str(failure.value)


def test_relative_month_uses_local_date_and_crosses_the_year(monkeypatch):
    class FixedClock(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime.fromisoformat("2026-12-31T20:00:00+00:00").astimezone(tz)

    monkeypatch.setattr(provider, "datetime", FixedClock)
    settings = Settings(app_timezone="Asia/Kolkata", ai_provider="mock")
    assert interpret_spending_question("How much did I spend this month?", None, settings).month == "2027-01"
    assert interpret_spending_question("How much did I spend last month?", None, settings).month == "2026-12"
    assert interpret_spending_question("Compare expenses this month and last month", None, settings) == "month"
