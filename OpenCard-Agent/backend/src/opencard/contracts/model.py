"""Provider-neutral contracts for the first two bounded agent roles."""

from dataclasses import dataclass
from typing import Literal, Protocol

from pydantic import Field

from opencard.contracts import CardSpec, LayoutSpec
from opencard.contracts.base import Contract

from .internal import CancellationToken

AgentRole = Literal["requirements", "layout"]


class ModelRequest(Contract):
    role: AgentRole
    template_version: Literal["0.1.0"] = "0.1.0"
    system_prompt: str
    user_prompt: str
    max_output_tokens: int = Field(default=4096, ge=1, le=8192)
    timeout_seconds: float = Field(default=90, gt=0, le=90)
    max_attempts: int = Field(default=2, ge=1, le=3)


class ModelResponse(Contract):
    content: str
    model: str
    finish_reason: str
    prompt_tokens: int | None
    completion_tokens: int | None
    total_tokens: int | None
    attempts: int
    duration_ms: int
    execution_kind: Literal["tool", "test"]


class ModelAttempt(Contract):
    ordinal: int
    role: AgentRole
    requested_model: str
    state: Literal["STARTED", "SUCCEEDED", "FAILED", "CANCELLED"] = "STARTED"
    error_code: str | None = None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None


class ModelClient(Protocol):
    async def generate(
        self, request: ModelRequest, cancellation: CancellationToken | None = None
    ) -> ModelResponse: ...


@dataclass(frozen=True)
class Candidate:
    payload: CardSpec | LayoutSpec
    response: ModelResponse
