from typing import Annotated, Literal

from pydantic import Field, JsonValue

from .base import ArtifactRef, CardArtifact, Contract, Issue, Size, Status


class Capability(Contract):
    id: str
    status: Literal["verified", "candidate", "unsupported"]
    evidence_paths: list[str]
    note: str


class SizeCapability(Contract):
    size: Size
    status: Literal["verified", "candidate", "unsupported"]
    evidence_paths: list[str]


class Limits(Contract):
    max_nodes: int
    max_depth: int
    max_source_files: int
    max_source_bytes: int
    max_repair_rounds: int
    max_build_seconds: int
    max_task_seconds: int


class CapabilityProfile(Contract):
    schema_version: Literal["0.1.0"]
    profile_id: str
    revision: int
    runtime_os: Literal["OpenHarmony"] = Field(alias="runtimeOS")
    api_version: int
    sdk_version: str
    ide_version: str
    hvigor_version: str
    card_mode: Literal["static"]
    components: list[Capability]
    sizes: list[SizeCapability]
    data_modes: list[Literal["sample", "inline"]]
    actions: list[JsonValue]
    limits: Limits
    notes: list[str]


class Budget(Contract):
    max_model_calls: int
    max_repair_rounds: int
    max_active_seconds: int


class TaskRequest(Contract):
    schema_version: Literal["0.1.0"]
    task_id: str
    request_id: str
    card_id: str
    input_revision: int
    created_at: str
    mode: Literal["generate", "modify"]
    user_input_ref: ArtifactRef
    base_card_spec_ref: ArtifactRef | None = None
    capability_profile_ref: ArtifactRef
    delivery_level: Literal["source_build", "preview_verified", "runtime_verified"]
    capability_mode: Literal["verified_only", "development"]
    budget: Budget


class SourceFile(Contract):
    path: str
    sha256: str
    bytes: int
    owner: Literal["template", "generator", "code_agent"]


class SourceManifest(CardArtifact):
    manifest_id: str
    template_id: str
    template_revision: int
    files: list[SourceFile]


class FileChange(Contract):
    operation: Literal["create", "update"]
    path: str
    base_sha256: str | None
    content: str
    reason: str


class RequirementCoverage(Contract):
    requirement_id: str
    paths: list[str]


class CodeChangeSet(CardArtifact):
    card_spec_ref: ArtifactRef
    layout_spec_ref: ArtifactRef
    base_source_manifest_ref: ArtifactRef
    changes: list[FileChange]
    requirement_coverage: list[RequirementCoverage]
    notes: list[str]


class Check(Contract):
    check_id: str
    status: Status
    executor: Literal["program", "tool", "human", "model"]
    summary: str
    evidence_refs: list[ArtifactRef]
    issue_ids: list[str]


class BuildRun(Contract):
    run_id: str
    status: Status
    exit_code: int | None
    command_id: Literal["assemble_hap"]
    output_refs: list[ArtifactRef]
    started_at: str | None = None
    finished_at: str | None = None
    duration_ms: int | None = None
    raw_log_ref: ArtifactRef | None = None


class Viewport(Contract):
    width: int
    height: int
    unit: Literal["vp"]


class PreviewCase(Contract):
    size: Size
    viewport: Viewport
    status: Status
    issues: list[str]
    screenshot_ref: ArtifactRef | None = None


class Preview(Contract):
    status: Status
    mode: Literal["ide_manual", "automated", "none"]
    renderer: Literal["openharmony_previewer", "harmonyos_emulator", "none"]
    cases: list[PreviewCase]


class ValidationReport(CardArtifact):
    source_manifest_ref: ArtifactRef
    card_spec_ref: ArtifactRef
    layout_spec_ref: ArtifactRef
    capability_profile_ref: ArtifactRef
    overall_status: Status
    checks: list[Check]
    build: BuildRun
    preview: Preview
    device_runtime_status: Status
    issues: list[Issue]
    recommendation: Literal["deliver", "repair", "clarify", "wait_environment", "stop"]


class Diagnosis(Contract):
    issue_id: str
    hypothesis: str
    evidence_refs: list[ArtifactRef]


class RepairStep(Contract):
    owner: Literal["requirements_agent", "layout_agent", "code_agent", "orchestrator"]
    artifact_kind: Literal["card_spec", "layout_spec", "code_change_set"]
    paths: list[str]
    instruction: str
    issue_ids: list[str]


class RepairProposal(CardArtifact):
    validation_report_ref: ArtifactRef
    base_source_manifest_ref: ArtifactRef
    repair_round: int
    diagnoses: list[Diagnosis]
    disposition: Literal["repair", "clarify", "environment_blocked", "stop"]
    steps: list[RepairStep]
    preserve_requirement_ids: list[str]


class SetOperation(Contract):
    op: Literal["add", "replace"]
    path: str
    value: JsonValue


class RemoveOperation(Contract):
    op: Literal["remove"]
    path: str


class ChangeRequest(Contract):
    schema_version: Literal["0.1.0"]
    change_id: str
    card_id: str
    base_artifact_ref: ArtifactRef
    target: Literal["card_spec", "layout_spec"]
    user_instruction_ref: ArtifactRef
    operations: list[Annotated[SetOperation | RemoveOperation, Field(discriminator="op")]]
    preserve_ids: list[str]
    reason: str
