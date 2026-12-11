"""Internal task-local attachment; no ValidationReport or delivery upgrade."""

from typing import Literal

from pydantic import Field

from .adaptation import AdaptationCase, AdaptationSummary
from .base import ArtifactRef, Contract


class PreviewSelection(Contract):
    evidence_task_id: str = Field(pattern=r"^[a-z][a-z0-9_-]{0,63}$")
    evidence_request_id: str = Field(pattern=r"^[a-z][a-z0-9_-]{0,63}$")
    criteria_ref: ArtifactRef
    observations: list[ArtifactRef] = Field(min_length=1, max_length=32)


class TaskPreviewAttachment(Contract):
    kind: Literal["task_preview_attachment"]
    link_version: Literal[1]
    request_id: str
    production_source: ArtifactRef
    production_card: ArtifactRef
    review_criteria: ArtifactRef
    source_evidence: PreviewSelection
    cases: list[AdaptationCase] = Field(min_length=1, max_length=32)
    observations: list[ArtifactRef] = Field(min_length=1, max_length=32)
    summary: AdaptationSummary
