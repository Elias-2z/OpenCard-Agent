import asyncio
import json

import httpx
import pytest

from opencard.agents import CallBudget, DeepSeekClient
from opencard.agents.deepseek import ProviderError
from opencard.agents.types import ModelRequest
from opencard.contracts.internal import PortError


def response(content='{"ok":true}', finish="stop", **extra):
    return {
        "model": "provider-test-model",
        "choices": [
            {
                "finish_reason": finish,
                "message": {"content": content, "reasoning_content": "DO_NOT_PERSIST_REASONING"},
            }
        ],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
        **extra,
    }


def request(**extra):
    return ModelRequest(
        role="requirements", system_prompt="Return JSON.", user_prompt="Test", **extra
    )


def client(handler, budget=None):
    return DeepSeekClient(
        "not-a-real-api-key", transport=httpx.MockTransport(handler), budget=budget
    )


def test_json_request_and_usage_without_reasoning():
    captured = []

    def handler(req):
        captured.append(req)
        body = json.loads(req.content)
        assert req.url == httpx.URL("https://api.deepseek.com/chat/completions")
        assert req.headers["Authorization"] == "Bearer not-a-real-api-key"
        assert body["response_format"] == {"type": "json_object"}
        assert body["thinking"] == {"type": "disabled"} and body["stream"] is False
        return httpx.Response(200, json=response())

    adapter = client(handler)
    result = asyncio.run(adapter.generate(request()))
    assert result.execution_kind == "test" and result.total_tokens == 15
    assert "DO_NOT_PERSIST_REASONING" not in result.model_dump_json()
    assert adapter.budget.attempts[0].state == "SUCCEEDED"
    assert len(captured) == 1


@pytest.mark.parametrize(
    "status,code",
    [
        (401, "MODEL_AUTH_FAILED"),
        (402, "MODEL_BALANCE_INSUFFICIENT"),
        (400, "MODEL_HTTP_ERROR"),
        (422, "MODEL_HTTP_ERROR"),
        (302, "MODEL_HTTP_ERROR"),
    ],
)
def test_permanent_errors_never_retry_or_redirect(status, code):
    captured = []

    def handler(req):
        captured.append(req)
        return httpx.Response(
            status,
            text="not-a-real-api-key private error",
            headers={"Location": "https://other.example/collect"},
        )

    adapter = client(handler)
    with pytest.raises(ProviderError) as exc:
        asyncio.run(adapter.generate(request()))
    assert exc.value.code == code and len(captured) == 1
    assert "not-a-real-api-key" not in str(exc.value)


def test_rate_limit_retries_within_budget():
    calls = []

    def handler(req):
        calls.append(req)
        return (
            httpx.Response(429, headers={"Retry-After": "0"})
            if len(calls) == 1
            else httpx.Response(200, json=response())
        )

    adapter = client(handler, CallBudget(2))
    result = asyncio.run(adapter.generate(request()))
    assert result.attempts == 2 and len(adapter.budget.attempts) == 2
    assert [a.state for a in adapter.budget.attempts] == ["FAILED", "SUCCEEDED"]


def test_budget_is_shared_across_roles():
    adapter = client(lambda r: httpx.Response(200, json=response()), CallBudget(1))
    asyncio.run(adapter.generate(request()))
    with pytest.raises(PortError) as exc:
        asyncio.run(adapter.generate(request()))
    assert exc.value.code == "MODEL_BUDGET_EXHAUSTED"
    assert len(adapter.budget.attempts) == 1


def test_transient_error_is_bounded():
    adapter = client(lambda r: httpx.Response(503, headers={"Retry-After": "0"}))
    with pytest.raises(ProviderError):
        asyncio.run(adapter.generate(request()))
    assert len(adapter.budget.attempts) == 2


def test_transport_interruption_does_not_resend_unknown_billable_request():
    def handler(req):
        raise httpx.ReadTimeout("private secret")

    adapter = client(handler)
    with pytest.raises(ProviderError) as exc:
        asyncio.run(adapter.generate(request()))
    assert exc.value.code == "MODEL_TRANSPORT_ERROR"
    assert len(adapter.budget.attempts) == 1
    assert "private secret" not in str(exc.value)


@pytest.mark.parametrize(
    "content,finish,code",
    [
        ("   ", "stop", "MODEL_EMPTY_OUTPUT"),
        ("{}", "length", "MODEL_OUTPUT_INCOMPLETE"),
        (None, "stop", "MODEL_INVALID_RESPONSE"),
    ],
)
def test_invalid_completion_is_not_success(content, finish, code):
    adapter = client(lambda r: httpx.Response(200, json=response(content, finish)))
    with pytest.raises(ProviderError) as exc:
        asyncio.run(adapter.generate(request()))
    assert exc.value.code == code and len(adapter.budget.attempts) == 1


def test_oversized_response():
    adapter = client(lambda r: httpx.Response(200, content=b"x" * (2 * 1024 * 1024 + 1)))
    with pytest.raises(ProviderError) as exc:
        asyncio.run(adapter.generate(request()))
    assert exc.value.code == "MODEL_RESPONSE_TOO_LARGE"


def test_absent_usage_stays_unknown():
    adapter = client(lambda r: httpx.Response(200, json=response(usage=None)))
    result = asyncio.run(adapter.generate(request()))
    assert result.total_tokens is None and adapter.budget.attempts[0].total_tokens is None


def test_timeout_and_token_cancellation():
    async def handler(req):
        await asyncio.sleep(2)
        return httpx.Response(200, json=response())

    adapter = client(handler)
    with pytest.raises(ProviderError) as exc:
        asyncio.run(adapter.generate(request(timeout_seconds=0.02)))
    assert exc.value.code == "MODEL_TIMEOUT"

    class Token:
        cancelled = False

        def is_cancelled(self):
            return self.cancelled

    async def scenario():
        token = Token()
        other = client(handler)
        task = asyncio.create_task(other.generate(request(), token))
        await asyncio.sleep(0.02)
        token.cancelled = True
        with pytest.raises(ProviderError) as exc:
            await task
        assert exc.value.code == "CANCELLED"
        assert other.budget.attempts[0].state == "CANCELLED"

    asyncio.run(scenario())


def test_missing_key_never_starts_request(monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    with pytest.raises(PortError) as exc:
        DeepSeekClient.from_env()
    assert exc.value.code == "MISSING_API_KEY"


def test_cancellation_during_retry_delay_never_sends_second_request():
    class Token:
        cancelled = False

        def is_cancelled(self):
            return self.cancelled

    calls = []

    def handler(req):
        calls.append(req)
        return httpx.Response(429, headers={"Retry-After": "2"})

    async def scenario():
        token = Token()
        adapter = client(handler)
        task = asyncio.create_task(adapter.generate(request(), token))
        await asyncio.sleep(0.02)
        token.cancelled = True
        with pytest.raises(ProviderError) as exc:
            await task
        assert exc.value.code == "CANCELLED"

    asyncio.run(scenario())
    assert len(calls) == 1
