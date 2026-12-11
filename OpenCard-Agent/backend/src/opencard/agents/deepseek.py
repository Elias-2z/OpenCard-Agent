"""DeepSeek JSON chat adapter; no raw provider bodies, keys or reasoning are logged."""

import asyncio
import json
import math
import os
import time
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Literal

import httpx
from pydantic import SecretStr

from opencard.contracts.internal import PortError
from opencard.contracts.ports import CancellationToken

from .types import ModelAttempt, ModelRequest, ModelResponse

ENDPOINT = "https://api.deepseek.com/chat/completions"


@dataclass
class CallBudget:
    max_calls: int = 4
    attempts: list[ModelAttempt] = field(default_factory=list)

    def reserve(self, request: ModelRequest, model: str) -> ModelAttempt:
        if len(self.attempts) >= self.max_calls:
            raise PortError("MODEL_BUDGET_EXHAUSTED", "Model request budget exhausted")
        attempt = ModelAttempt(
            ordinal=len(self.attempts) + 1, role=request.role, requested_model=model
        )
        self.attempts.append(attempt)
        return attempt


class ProviderError(PortError):
    def __init__(self, code: str, *, retryable: bool = False, retry_after: float = 0.25) -> None:
        super().__init__(code, "DeepSeek request failed: " + code, retryable=retryable)
        self.retry_after = retry_after


def _retry_after(value: str | None) -> float:
    try:
        delay = float(value) if value is not None else 0.25
    except ValueError:
        try:
            delay = (parsedate_to_datetime(value or "") - datetime.now(UTC)).total_seconds()
        except (ValueError, TypeError, OverflowError):
            return 0.25
    return max(0, delay) if math.isfinite(delay) else 0.25


class DeepSeekClient:
    def __init__(
        self,
        api_key: str,
        *,
        model: str = "deepseek-flash",
        budget: CallBudget | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        if not api_key.strip():
            raise PortError("MISSING_API_KEY", "Configure DEEPSEEK_API_KEY locally")
        self._key = SecretStr(api_key.strip())
        self.model = model
        self.budget = budget if budget is not None else CallBudget()
        if not 1 <= self.budget.max_calls <= 12:
            raise ValueError("max_calls must be in 1..12")
        self.transport = transport
        self.execution_kind: Literal["tool", "test"] = "test" if transport is not None else "tool"

    @classmethod
    def from_env(
        cls, *, model: str | None = None, budget: CallBudget | None = None
    ) -> "DeepSeekClient":
        return cls(
            os.environ.get("DEEPSEEK_API_KEY", ""),
            model=model or os.environ.get("DEEPSEEK_MODEL", "deepseek-flash"),
            budget=budget,
        )

    async def _request(self, client: httpx.AsyncClient, request: ModelRequest) -> ModelResponse:
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": request.system_prompt},
                {"role": "user", "content": request.user_prompt},
            ],
            "response_format": {"type": "json_object"},
            "stream": False,
            "thinking": {"type": "disabled"},
            "max_tokens": request.max_output_tokens,
        }
        try:
            async with client.stream(
                "POST",
                ENDPOINT,
                json=payload,
                headers={"Authorization": "Bearer " + self._key.get_secret_value()},
                follow_redirects=False,
            ) as response:
                if response.status_code != 200:
                    code = {
                        401: "MODEL_AUTH_FAILED",
                        402: "MODEL_BALANCE_INSUFFICIENT",
                        429: "MODEL_RATE_LIMIT",
                        500: "MODEL_SERVER_ERROR",
                        503: "MODEL_OVERLOADED",
                    }.get(response.status_code, "MODEL_HTTP_ERROR")
                    raise ProviderError(
                        code,
                        retryable=response.status_code in (429, 500, 503),
                        retry_after=_retry_after(response.headers.get("Retry-After")),
                    )
                body = bytearray()
                async for chunk in response.aiter_bytes():
                    body.extend(chunk)
                    if len(body) > 2 * 1024 * 1024:
                        raise ProviderError("MODEL_RESPONSE_TOO_LARGE")
            data = json.loads(body)
            choice = data["choices"][0]
            content = choice["message"].get("content")
            finish = choice["finish_reason"]
            usage = data.get("usage") or {}
            counts = {
                key: usage.get(key)
                for key in ("prompt_tokens", "completion_tokens", "total_tokens")
            }
            if any(v is not None and (type(v) is not int or v < 0) for v in counts.values()):
                raise ProviderError("MODEL_INVALID_RESPONSE")
            if not isinstance(content, str) or not isinstance(data["model"], str):
                raise ProviderError("MODEL_INVALID_RESPONSE")
            return ModelResponse(
                content=content,
                model=data["model"],
                finish_reason=finish,
                attempts=1,
                duration_ms=0,
                execution_kind=self.execution_kind,
                **counts,
            )
        except httpx.HTTPError:
            # An interrupted request may already be billable; never retry it blindly.
            raise ProviderError("MODEL_TRANSPORT_ERROR") from None
        except (ValueError, KeyError, IndexError, TypeError):
            raise ProviderError("MODEL_INVALID_RESPONSE") from None

    async def _request_cancelable(
        self,
        client: httpx.AsyncClient,
        request: ModelRequest,
        cancellation: CancellationToken | None,
    ) -> ModelResponse:
        task = asyncio.create_task(self._request(client, request))
        try:
            while not task.done():
                if cancellation and cancellation.is_cancelled():
                    raise ProviderError("CANCELLED")
                await asyncio.wait({task}, timeout=0.1)
            return task.result()
        finally:
            if not task.done():
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task

    async def _backoff(self, delay: float, cancellation: CancellationToken | None) -> None:
        deadline = time.monotonic() + delay
        while time.monotonic() < deadline:
            if cancellation and cancellation.is_cancelled():
                raise ProviderError("CANCELLED")
            await asyncio.sleep(min(0.1, max(0, deadline - time.monotonic())))

    async def generate(
        self, request: ModelRequest, cancellation: CancellationToken | None = None
    ) -> ModelResponse:
        if len(request.system_prompt) + len(request.user_prompt) > 100000:
            raise ProviderError("MODEL_INPUT_TOO_LARGE")
        start = time.monotonic()
        current: ModelAttempt | None = None
        try:
            async with asyncio.timeout(request.timeout_seconds):
                async with httpx.AsyncClient(
                    transport=self.transport, timeout=request.timeout_seconds
                ) as client:
                    for number in range(request.max_attempts):
                        if cancellation and cancellation.is_cancelled():
                            raise ProviderError("CANCELLED")
                        current = self.budget.reserve(request, self.model)
                        try:
                            result = await self._request_cancelable(client, request, cancellation)
                            current.prompt_tokens = result.prompt_tokens
                            current.completion_tokens = result.completion_tokens
                            current.total_tokens = result.total_tokens
                            if result.finish_reason != "stop":
                                raise ProviderError("MODEL_OUTPUT_INCOMPLETE")
                            if not result.content.strip():
                                raise ProviderError("MODEL_EMPTY_OUTPUT")
                            current.state = "SUCCEEDED"
                            return result.model_copy(
                                update={
                                    "attempts": number + 1,
                                    "duration_ms": int((time.monotonic() - start) * 1000),
                                }
                            )
                        except ProviderError as exc:
                            current.state = "CANCELLED" if exc.code == "CANCELLED" else "FAILED"
                            current.error_code = exc.code
                            remaining = request.timeout_seconds - (time.monotonic() - start)
                            if (
                                not exc.retryable
                                or number + 1 >= request.max_attempts
                                or len(self.budget.attempts) >= self.budget.max_calls
                                or exc.retry_after >= remaining
                            ):
                                raise
                            await self._backoff(exc.retry_after, cancellation)
        except TimeoutError:
            if current:
                current.state = "FAILED"
                current.error_code = "MODEL_TIMEOUT"
            raise ProviderError("MODEL_TIMEOUT") from None
        except asyncio.CancelledError:
            if current:
                current.state = "CANCELLED"
                current.error_code = "CANCELLED"
            raise
        raise ProviderError("MODEL_INVALID_RESPONSE")
