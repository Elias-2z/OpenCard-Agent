"""Typed JSON shapes. Canonical JSON Schema remains the structural authority."""

from typing import Literal

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel

Size = Literal["2x2", "2x4", "4x4"]
Status = Literal["PASS", "FAIL", "BLOCKED", "NOT_RUN"]
Theme = Literal["warm_light", "cool_light", "neutral_light", "neutral_dark"]
Role = Literal[
    "orchestrator",
    "requirements_agent",
    "layout_agent",
    "code_agent",
    "repair_agent",
    "validator",
    "renderer",
    "user",
]
Stage = Literal["requirements", "layout", "codegen", "validation", "repair", "delivery"]
ArtifactKind = Literal[
    "card_spec",
    "layout_spec",
    "code_change_set",
    "repair_proposal",
    "validation_report",
    "capability_profile",
    "source_manifest",
    "raw_log",
    "screenshot",
    "hap",
    "source_archive",
    "user_input",
    "change_request",
    "feedback",
]


class Contract(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        strict=True,
        alias_generator=to_camel,
        populate_by_name=True,
        allow_inf_nan=False,
    )


class ArtifactRef(Contract):
    artifact_id: str
    kind: ArtifactKind
    revision: int
    path: str
    sha256: str
    schema_version: Literal["0.1.0"]


class CardArtifact(Contract):
    schema_version: Literal["0.1.0"]
    card_id: str
    revision: int


class Issue(Contract):
    issue_id: str
    code: str
    severity: Literal["error", "warning", "info"]
    owner: Literal["requirements_agent", "layout_agent", "code_agent", "orchestrator", "user"]
    message: str
    location: str
    evidence_refs: list[ArtifactRef]
    fingerprint: str
