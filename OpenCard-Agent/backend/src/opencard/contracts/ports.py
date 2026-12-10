"""Dependency-free service boundaries; no storage implementation is implied."""

from typing import Protocol

from .base import ArtifactRef
from .internal import (
    ArtifactDraft,
    BuildObservation,
    Decision,
    EventPage,
    EventRecord,
    NewEvent,
    RunContext,
    RuntimeContext,
    StoredArtifact,
    ToolchainConfig,
    ToolchainProbe,
    WorkspaceSnapshot,
)
from .internal import (
    CancellationToken as CancellationToken,
)
from .model import ModelClient as ModelClient
from .tasks import TaskService as TaskService


class ArtifactStore(Protocol):
    def put_proposed(self, context: RuntimeContext, draft: ArtifactDraft) -> StoredArtifact: ...

    def read_verified(
        self, context: RuntimeContext, ref: ArtifactRef, *, max_bytes: int | None = None
    ) -> bytes: ...

    def list_accepted(self, context: RuntimeContext) -> list[StoredArtifact]: ...

    def set_decision(
        self, context: RuntimeContext, ref: ArtifactRef, decision: Decision
    ) -> StoredArtifact: ...


class EventStore(Protocol):
    def append_event(self, context: RuntimeContext, event: NewEvent) -> EventRecord: ...

    def read_events(
        self, context: RuntimeContext, after_sequence: int, limit: int
    ) -> EventPage: ...


class DecisionJournal(Protocol):
    def commit_decision(self, context: RuntimeContext, event: NewEvent) -> EventRecord: ...

    def committed_message_ids(self, context: RuntimeContext) -> set[str]: ...


class BuildRunner(Protocol):
    def probe(self, config: ToolchainConfig) -> ToolchainProbe: ...

    async def build(
        self, snapshot: WorkspaceSnapshot, config: ToolchainConfig, run: RunContext
    ) -> BuildObservation: ...
