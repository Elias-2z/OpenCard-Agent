"""First local task-service boundary; modification/resume are not implemented yet."""

from pathlib import Path
from typing import Literal, Protocol

from pydantic import Field, field_validator, model_validator

from .base import ArtifactRef, Contract, Size, Stage, Status
from .display import DisplayTargets
from .internal import EventPage
from .messages import Question
from .preview_link import PreviewSelection, TaskPreviewAttachment

TaskState = Literal[
    "RECEIVED",
    "SPECIFYING",
    "PLANNING",
    "GENERATING",
    "VALIDATING",
    "PREVIEWING",
    "WAITING_INPUT",
    "BLOCKED_ENVIRONMENT",
    "FAILED",
    "CANCELLED",
    "COMPLETED",
]


def _sizes() -> list[Size]:
    return ["2x2"]


class SubmitCommand(Contract):
    description: str = Field(min_length=1, max_length=8000)
    idempotency_key: str = Field(min_length=1, max_length=128)
    sizes: list[Size] = Field(default_factory=_sizes, min_length=1, max_length=3)
    display_targets: DisplayTargets | None = None
    delivery_level: Literal["source_build"] = "source_build"
    max_model_calls: int = Field(default=2, ge=1, le=12)
    max_active_seconds: int = Field(default=360, ge=1, le=900)

    @model_validator(mode="after")
    def matching_targets(self) -> "SubmitCommand":
        if len(set(self.sizes)) != len(self.sizes):
            raise ValueError("Duplicate submission sizes")
        if self.sizes != ["2x2"] and self.display_targets is None:
            raise ValueError("Non-default sizes require explicit display targets")
        if self.display_targets is not None and set(self.display_targets.sizes) != set(self.sizes):
            raise ValueError("Display targets must match submission sizes")
        return self

    @field_validator("description", "idempotency_key")
    @classmethod
    def nonblank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Value cannot be blank")
        return value


class TaskCheck(Contract):
    check_id: str
    status: Status
    summary: str


class TaskView(Contract):
    task_id: str
    request_id: str
    retry_of_request_id: str | None = None
    input_revision: int = 1
    state: TaskState
    stage: Stage | None = None
    latest_artifacts: list[ArtifactRef] = Field(default_factory=list)
    preview_reports: list[ArtifactRef] = Field(default_factory=list)
    checks: list[TaskCheck] = Field(default_factory=list)
    pending_questions: list[Question] = Field(default_factory=list)
    updated_at: str
    max_model_calls: int
    model_calls_reserved: int = 0
    cancel_requested: bool = False
    error_code: str | None = None


class TaskService(Protocol):
    def submit(self, command: SubmitCommand) -> TaskView: ...

    def retry_capacity(
        self, request_id: str, *, description: str, idempotency_key: str
    ) -> TaskView: ...

    def get(self, request_id: str) -> TaskView: ...

    def attach_preview(
        self, request_id: str, evidence_root: Path, selection: PreviewSelection
    ) -> ArtifactRef: ...

    def preview_reports(self, request_id: str) -> list[TaskPreviewAttachment]: ...

    async def advance(self, request_id: str) -> TaskView: ...

    def cancel(self, request_id: str, reason: str) -> TaskView: ...

    def events(self, request_id: str, after: int = 0, limit: int = 100) -> EventPage: ...

    def read_artifact(self, request_id: str, artifact_id: str, revision: int = 1) -> bytes: ...
