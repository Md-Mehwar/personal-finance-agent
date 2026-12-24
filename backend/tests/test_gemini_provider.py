import json

import httpx
import httpx2
import pytest
from fastapi.testclient import TestClient
from google import genai

from app.ai.provider import AIUnavailable, InvalidAIResponse, interpret_spending_question, suggest_category
from app.core.config import Settings, get_settings
from tests.conftest import add_expense, ask, csrf, register


_KEY_FIXTURE = "gemini-placeholder-for-transport-tests"
_MONTH = "2024-11"


@pytest.fixture
def mock_gemini(monkeypatch):
    sdk = genai.Client

    def install(handler, transport=httpx2):
        calls = []

        def respond(request):
            assert request.url.host == "generativelanguage.googleapis.com"
            assert request.url.path == "/v1beta/models/gemini-3.5-flash-lite:generateContent"
            assert request.headers["x-goog-api-key"] == _KEY_FIXTURE
            assert _KEY_FIXTURE not in str(request.url)
            body = json.loads(request.content)
            assert _KEY_FIXTURE not in json.dumps(body)
            calls.append(body)
            return handler(request, body)

        def create_client(**kwargs):
            options = kwargs["http_options"]
            assert options.timeout == 12_000 and options.retry_options.attempts == 1
            kwargs["http_options"] = options.model_copy(update={
                "httpx_client": transport.Client(transport=transport.MockTransport(respond)),
            })
            return sdk(**kwargs)

        monkeypatch.setattr(genai, "Client", create_client)
        monkeypatch.setenv("GOOGLE_GENAI_HTTP_CLIENT", transport.__name__)
        monkeypatch.setenv("AI_PROVIDER", "gemini")
        monkeypatch.setenv("GEMINI_API_KEY", _KEY_FIXTURE)
        monkeypatch.setenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
        get_settings.cache_clear()
        return calls

    return install


def response(*parts, finish="STOP"):
    return httpx2.Response(200, json={"candidates": [
        {"finishReason": finish, "content": {"role": "model", "parts": list(parts)}},
    ]})


def function(name, args):
    return {"functionCall": {"name": name, "args": args}}


def prompt_data(body):
    return json.loads(body["contents"][0]["parts"][0]["text"])


def test_gemini_category_uses_json_schema(mock_gemini):
    def respond(_request, body):
        assert prompt_data(body) == {"description": "Synthetic grocery shop"}
        config = body["generationConfig"]
        assert config["responseMimeType"] == "application/json"
        assert "Groceries" in config["responseJsonSchema"]["properties"]["category"]["enum"]
        assert "tools" not in body
        return response({"thought": True, "text": "Hidden output"}, {"text": '{"category":"Groceries"}'})

    calls = mock_gemini(respond)
    assert suggest_category("Synthetic grocery shop", get_settings()) == "Groceries"
    assert len(calls) == 1


@pytest.mark.parametrize("text", ['{"category":"Unknown"}', '{"category":"Groceries","amount":3}', "invalid"])
def test_gemini_rejects_invalid_category_payloads(mock_gemini, text):
    mock_gemini(lambda *_: response({"text": text}))
    with pytest.raises(InvalidAIResponse):
        suggest_category("Synthetic grocery shop", get_settings())


@pytest.mark.parametrize("parts", [
    (function("unapproved_function", {"month": _MONTH, "view": "total"}),),
    (function("get_monthly_spending", {"month": _MONTH, "view": "total", "user_id": "other"}),),
    (function("get_monthly_spending", {"month": "2024-12", "view": "total"}),),
    (function("get_monthly_spending", {"month": _MONTH, "view": "category"}),),
    (function("get_monthly_spending", {"month": _MONTH, "view": "total", "amount": 99}),),
    (function("get_monthly_spending", {"month": _MONTH, "view": "total"}), function("request_clarification", {"clarification": "month"})),
    ({"text": "The total is ₹1,000."},),
])
def test_gemini_rejects_invalid_tool_requests(mock_gemini, parts):
    mock_gemini(lambda *_: response(*parts))
    with pytest.raises(InvalidAIResponse):
        interpret_spending_question("What did I spend in November 2024?", None, get_settings())


def test_gemini_clarification_keeps_followup_context(mock_gemini):
    def respond(_request, body):
        prompt = prompt_data(body)
        if prompt["follow_up"] is None:
            return response(function("request_clarification", {"clarification": "question"}))
        assert prompt == {"question": "Tell me something", "follow_up": "Spending total for November 2024"}
        return response(function("get_monthly_spending", {"month": _MONTH, "view": "total"}))

    calls = mock_gemini(respond)
    settings = get_settings()
    assert interpret_spending_question("Tell me something", None, settings) == "question"
    intent = interpret_spending_question("Spending total for November 2024", "Tell me something", settings)
    assert intent.month == _MONTH and intent.category is None
    assert len(calls) == 2


@pytest.mark.parametrize(("status", "message", "expected_status", "hint"), [
    (400, "API key is invalid", 503, "credentials"),
    (401, "unauthenticated", 503, "credentials"),
    (403, "access denied", 503, "credentials"),
    (404, "model not found", 503, "model"),
    (429, "resource exhausted", 429, "rate limited"),
    (504, "deadline exceeded", 503, "timed out"),
    (503, "service unavailable", 503, "unavailable"),
])
def test_gemini_http_errors_are_sanitized(mock_gemini, status, message, expected_status, hint, caplog):
    upstream = f"{message}. Private provider response {_KEY_FIXTURE}"
    calls = mock_gemini(lambda *_: httpx2.Response(status, json={"error": {"message": upstream, "code": status}}))

    with pytest.raises(AIUnavailable) as raised:
        suggest_category("Synthetic expense", get_settings())
    assert raised.value.status_code == expected_status
    assert hint in raised.value.message
    assert _KEY_FIXTURE not in raised.value.message + caplog.text
    assert raised.value.__suppress_context__
    assert len(calls) == 1


def test_gemini_handles_malformed_error_message(mock_gemini):
    mock_gemini(lambda *_: httpx2.Response(400, json={"error": {"message": {"unexpected": _KEY_FIXTURE}}}))
    with pytest.raises(AIUnavailable, match="unavailable") as raised:
        suggest_category("Synthetic expense", get_settings())
    assert _KEY_FIXTURE not in raised.value.message


@pytest.mark.parametrize("transport", [httpx, httpx2])
@pytest.mark.parametrize(("failure", "hint"), [("ReadTimeout", "timed out"), ("ConnectError", "unavailable")])
def test_gemini_transport_failures_are_sanitized(mock_gemini, transport, failure, hint):
    def respond(request, _body):
        raise getattr(transport, failure)(_KEY_FIXTURE, request=request)

    mock_gemini(respond, transport)
    with pytest.raises(AIUnavailable, match=hint) as raised:
        suggest_category("Synthetic expense", get_settings())
    assert _KEY_FIXTURE not in raised.value.message


@pytest.mark.parametrize("body", [b"not JSON", b'{"candidates": 13}', b'{"candidates": [42]}'])
def test_gemini_rejects_invalid_response_body(mock_gemini, body):
    mock_gemini(lambda *_: httpx2.Response(200, content=body))
    with pytest.raises(InvalidAIResponse):
        suggest_category("Synthetic expense", get_settings())


def test_gemini_rejects_continuation_without_another_request(mock_gemini):
    def respond(*_):
        assert len(calls) == 1
        return httpx2.Response(200, json={"candidates": [
            {"finishReason": "CONTINUATION", "continuationToken": "Y2hlY2s="},
        ]})

    calls = mock_gemini(respond)
    with pytest.raises(InvalidAIResponse):
        suggest_category("Synthetic expense", get_settings())
    assert len(calls) == 1


def test_gemini_rejects_blocked_response_and_missing_key(mock_gemini):
    calls = mock_gemini(lambda *_: response({"text": '{"category":"Groceries"}'}, finish="SAFETY"))
    with pytest.raises(InvalidAIResponse):
        suggest_category("Synthetic expense", get_settings())
    with pytest.raises(AIUnavailable, match="not configured"):
        suggest_category("Synthetic expense", Settings(ai_provider="gemini", gemini_api_key=None))
    assert len(calls) == 1


def opt_in(client):
    response = client.put("/api/agent/preferences", headers={"X-CSRF-Token": csrf(client)},
                          json={"enabled": True, "external_consent": True, "timezone": "Asia/Kolkata"})
    assert response.status_code == 200


def test_gemini_api_routes_keep_accounts_and_amounts_local(client, mock_gemini):
    def respond(_request, body):
        if "tools" not in body:
            assert prompt_data(body) == {"description": "Synthetic supermarket purchase"}
            return response({"text": '{"category":"Groceries"}'})
        config = body["toolConfig"]["functionCallingConfig"]
        assert config["mode"] == "ANY"
        assert config["allowedFunctionNames"] == ["get_monthly_spending", "request_clarification"]
        assert len(body["tools"]) == 1
        definitions = body["tools"][0]["functionDeclarations"]
        assert set(definitions[0]["parameters"]["properties"]) == {"month", "view", "category"}
        assert prompt_data(body) == {"question": "How much did I spend in November 2024?", "follow_up": None}
        assert "Owner first expense" not in json.dumps(body)
        assert "Other account expense" not in json.dumps(body)
        return response(function("get_monthly_spending", {"month": _MONTH, "view": "total"}))

    calls = mock_gemini(respond)
    assert client.post("/api/chat", json={"message": "How much did I spend in November 2024?"}).status_code == 401
    register(client, "gemini-owner@example.com")
    add_expense(client, description="Owner first expense", date="2024-11-10", amount="42.50")
    with TestClient(client.app) as other:
        register(other, "gemini-other@example.com")
        add_expense(other, description="Other account expense", date="2024-11-10", amount="850")
    assert client.post("/api/chat", json={"message": "How much did I spend in November 2024?"}).status_code == 403
    assert not calls
    assert ask(client, "How much did I spend in November 2024?").status_code == 403
    assert client.post("/api/expenses/suggest-category", headers={"X-CSRF-Token": csrf(client)},
                       json={"description": "Synthetic supermarket purchase"}).status_code == 403
    assert not calls
    assert client.put("/api/agent/preferences", headers={"X-CSRF-Token": csrf(client)},
                      json={"enabled": True, "timezone": "Asia/Kolkata"}).status_code == 422
    opt_in(client)

    category = client.post("/api/expenses/suggest-category", headers={"X-CSRF-Token": csrf(client)},
                           json={"description": "Synthetic supermarket purchase"})
    assert category.status_code == 200 and category.json()["category"] == "Groceries"
    answer = ask(client, "How much did I spend in November 2024?")
    assert answer.status_code == 200 and "₹42.50" in answer.json()["answer"]
    assert "850" not in answer.json()["answer"]
    assert len(calls) == 2
    assert client.delete("/api/agent/preferences", headers={"X-CSRF-Token": csrf(client)}).status_code == 200
    assert ask(client, "How much did I spend in November 2024?").status_code == 403
    assert len(calls) == 2


def test_gemini_api_returns_safe_errors(client, mock_gemini):
    mock_gemini(lambda *_: httpx2.Response(429, json={"error": {"message": _KEY_FIXTURE}}))
    register(client, "gemini-failed@example.com")
    opt_in(client)
    failed = ask(client, "How much did I spend in November 2024?")
    assert failed.status_code == 429
    assert "rate limited" in failed.json()["error"]["message"]
    assert _KEY_FIXTURE not in failed.text
