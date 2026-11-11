"""Discriminated message envelopes; sender authorization is a separate semantic gate."""

from typing import Annotated, Literal

from pydantic import Field, RootModel

from .base import ArtifactRef, Contract, Role, Stage


class Envelope(Contract):
    protocol_version: Literal["0.1.0"]
    message_id: str
    task_id: str
    request_id: str
    correlation_id: str
    causation_id: str | None
    idempotency_key: str
    created_at: str
    sender: Role
    recipient: Role
    stage: Stage
    attempt: int
    input_revision: int


class DispatchConstraints(Contract):
    deadline_at: str
    max_output_bytes: int
    remaining_repair_rounds: int


class DispatchPayload(Contract):
    inputs: list[ArtifactRef]
    expected_output: Literal[
        "card_spec", "layout_spec", "code_change_set", "repair_proposal", "validation_report"
    ]
    constraints: DispatchConstraints


class ResultPayload(Contract):
    outputs: list[ArtifactRef]
    summary: str


class Choice(Contract):
    id: str
    label: str


class Question(Contract):
    question_id: str
    reason: str
    question: str
    blocking: bool
    choices: list[Choice]


class ClarificationPayload(Contract):
    questions: list[Question]


class ErrorPayload(Contract):
    code: str
    message: str
    retryable: bool
    evidence_refs: list[ArtifactRef]


class DecisionPayload(Contract):
    decision: Literal["accept", "reject", "supersede"]
    output_refs: list[ArtifactRef]
    reason: str


class CancelPayload(Contract):
    reason: str


class DispatchMessage(Envelope):
    kind: Literal["dispatch"]
    payload: DispatchPayload


class ResultMessage(Envelope):
    kind: Literal["result"]
    payload: ResultPayload


class ClarificationMessage(Envelope):
    kind: Literal["clarification"]
    payload: ClarificationPayload


class ErrorMessage(Envelope):
    kind: Literal["error"]
    payload: ErrorPayload


class DecisionMessage(Envelope):
    kind: Literal["decision"]
    payload: DecisionPayload


class CancelMessage(Envelope):
    kind: Literal["cancel"]
    payload: CancelPayload


MessageVariant = Annotated[
    DispatchMessage
    | ResultMessage
    | ClarificationMessage
    | ErrorMessage
    | DecisionMessage
    | CancelMessage,
    Field(discriminator="kind"),
]


class Message(RootModel[MessageVariant]):
    """The root serializes to the envelope itself, not a nested 'root' key."""
