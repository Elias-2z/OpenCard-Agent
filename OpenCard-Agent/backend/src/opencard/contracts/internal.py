"""First frozen internal types, scoped to offline validation and artifact storage."""

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import Literal, Protocol

from .artifacts import SourceManifest
from .base import ArtifactKind, ArtifactRef, Contract, Issue, Status
from .diagnostics import ContractDiagnostic
from .messages import Message

Decision = Literal["accept", "reject", "supersede"]
ArtifactState = Literal["proposed", "accepted", "rejected", "superseded"]


class CheckResult(Contract):
    status: Status
    issues: list[Issue]
    summary: str


@dataclass(frozen=True)
class RuntimeContext:
    task_id: str
    request_id: str
    input_revision: int
    task_root: Path


@dataclass(frozen=True)
class ArtifactDraft:
    kind: ArtifactKind
    schema_version: str
    content: bytes
    media_type: str


@dataclass(frozen=True)
class StoredArtifact:
    ref: ArtifactRef
    media_type: str
    state: ArtifactState


class PortError(RuntimeError):
    def __init__(
        self,
        code: str,
        message: str,
        *,
        retryable: bool = False,
        diagnostics: tuple[ContractDiagnostic, ...] = (),
    ) -> None:
        super().__init__(message)
        self.code = code
        self.retryable = retryable
        self.diagnostics = diagnostics


def make_issue(
    code: str,
    location: str,
    message: str,
    owner: Literal[
        "requirements_agent", "layout_agent", "code_agent", "orchestrator", "user"
    ] = "layout_agent",
) -> Issue:
    """Stable identity independent of process, timestamps and random UUIDs."""
    fingerprint = sha256(f"{code}\0{location}\0{message}".encode()).hexdigest()
    return Issue(
        issue_id="issue_" + fingerprint[:24],
        code=code,
        severity="error",
        owner=owner,
        message=message,
        location=location,
        evidence_refs=[],
        fingerprint=fingerprint,
    )


# Event payloads retain the existing message envelope; storage owns sequence/time.

EventType = Literal["dispatch", "result", "clarification", "error", "decision", "cancel"]


class NewEvent(Contract):
    event_type: EventType
    message: Message


class EventRecord(NewEvent):
    sequence: int
    recorded_at: str


class EventPage(Contract):
    items: list[EventRecord]
    next_cursor: int
    has_more: bool


@dataclass(frozen=True)
class WorkspaceSnapshot:
    path: Path
    manifest: SourceManifest


@dataclass(frozen=True)
class ToolchainConfig:
    deveco_contents: Path
    sdk_root: Path
    timeout_seconds: float = 180


class ToolchainProbe(Contract):
    available: bool
    versions: dict[str, str]
    issues: list[Issue]


class BuildObservation(Contract):
    run_id: str
    status: Status
    compiler_executed: bool
    toolchain_versions: dict[str, str]
    execution_kind: Literal["tool", "test"]
    exit_code: int | None
    source_manifest_sha256: str
    started_at: str
    finished_at: str
    duration_ms: int
    command: list[str]
    log_path: Path
    log_sha256: str
    workspace: Path
    hap_path: Path | None
    hap_sha256: str | None
    issues: list[Issue]


class CancellationToken(Protocol):
    def is_cancelled(self) -> bool: ...


@dataclass(frozen=True)
class RunContext:
    run_id: str
    output_dir: Path
    cancellation: CancellationToken | None = None
    deadline_monotonic: float | None = None
