"""User feedback anchored to an accepted card artifact of one request.

Feedback is evidence about a delivered card, never a delivery verdict: adding it
must not change a task state, its checks or any build/preview PASS. The stored
form is a validated JSON artifact in the same immutable registry as other
outputs, so a feedback record can be exported and audited like any other ref.
"""

import re
from typing import Literal

from pydantic import Field, field_validator

from .artifacts import Viewport
from .base import ArtifactRef, Contract, Size

FeedbackCategory = Literal[
    "text_truncated",
    "wrong_component",
    "missing_required",
    "layout_density",
    "other",
]
FeedbackSeverity = Literal["blocking", "major", "minor"]
FeedbackReporter = Literal["user", "reviewer", "assistant"]

FEEDBACK_ID_PATTERN = r"^fb_[0-9a-f]{24}$"
_INFORMATION_ID = r"^[A-Za-z][A-Za-z0-9_]{0,63}$"
_NODE_ID = r"^[a-z][a-z0-9_-]{0,63}$"


class FeedbackDraft(Contract):
    """What a user (or the future web layer) may submit, without server-owned ids."""

    category: FeedbackCategory
    description: str = Field(min_length=1, max_length=2000)
    severity: FeedbackSeverity = "major"
    expected: str = Field(default="", max_length=2000)
    actual: str = Field(default="", max_length=2000)
    reporter: FeedbackReporter = "user"
    size: Size | None = None
    viewport: Viewport | None = None
    information_ids: list[str] = Field(default_factory=list, max_length=32)
    node_ids: list[str] = Field(default_factory=list, max_length=32)
    artifact_refs: list[ArtifactRef] = Field(default_factory=list, max_length=32)

    @field_validator("description")
    @classmethod
    def nonblank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Value cannot be blank")
        return value

    @field_validator("information_ids")
    @classmethod
    def valid_information_ids(cls, value: list[str]) -> list[str]:
        if any(not re.fullmatch(_INFORMATION_ID, item) for item in value):
            raise ValueError("Invalid information id")
        return value

    @field_validator("node_ids")
    @classmethod
    def valid_node_ids(cls, value: list[str]) -> list[str]:
        if any(not re.fullmatch(_NODE_ID, item) for item in value):
            raise ValueError("Invalid node id")
        return value


class CardFeedback(Contract):
    schema_version: Literal["0.1.0"] = "0.1.0"
    feedback_id: str = Field(pattern=FEEDBACK_ID_PATTERN)
    task_id: str
    request_id: str
    created_at: str
    category: FeedbackCategory
    severity: FeedbackSeverity
    description: str
    expected: str
    actual: str
    reporter: FeedbackReporter
    size: Size | None = None
    viewport: Viewport | None = None
    information_ids: list[str] = Field(default_factory=list, max_length=32)
    node_ids: list[str] = Field(default_factory=list, max_length=32)
    artifact_refs: list[ArtifactRef] = Field(default_factory=list, max_length=32)
