"""Internal per-case evidence, not the v0.1 ValidationReport wire shape."""

from typing import Literal

from pydantic import Field, model_validator

from .base import ArtifactRef, Contract, Status
from .display import TargetDisplayProfile


class AdaptationCase(Contract):
    model_config = {**Contract.model_config, "frozen": True}
    case_id: str = Field(min_length=1, max_length=128)
    target: TargetDisplayProfile
    data_case_id: str = Field(min_length=1, max_length=128)
    source_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    input_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")


class PreviewObservation(Contract):
    """Manual/tool attestation; program checks identity, not screenshot truth."""

    case: AdaptationCase
    execution_kind: Literal["manual", "tool", "test"]
    renderer: str = Field(min_length=1, max_length=256)
    reviewer: str = Field(min_length=1, max_length=128)
    recorded_at: str = Field(min_length=1, max_length=128)
    render_status: Status
    visual_status: Status
    note: str = Field(min_length=1, max_length=4096)
    screenshot: ArtifactRef | None = None

    @model_validator(mode="after")
    def valid_review(self) -> "PreviewObservation":
        from datetime import datetime

        when = datetime.fromisoformat(self.recorded_at)
        if when.tzinfo is None:
            raise ValueError("Capture time requires timezone")
        if any(not s.strip() for s in (self.renderer, self.reviewer, self.note)):
            raise ValueError("Review metadata cannot be blank")
        if self.screenshot is not None and self.screenshot.kind != "screenshot":
            raise ValueError("Screenshot artifact kind required")
        if self.visual_status == "PASS" and self.render_status != "PASS":
            raise ValueError("Visual PASS requires rendered output")
        if self.render_status == "PASS" and self.screenshot is None:
            raise ValueError("Rendered PASS requires screenshot evidence")
        return self


class AdaptationSummary(Contract):
    status: Status
    planned: int
    rendered: int = Field(default=0, ge=0, le=32)
    passed: int
    failed: int
    blocked: int
    not_run: int
    planned_pass_rate: float | None
    execution_coverage: float | None
