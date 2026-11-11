"""Dependency-free service boundaries; no storage implementation is implied."""

from typing import Protocol

from .base import ArtifactRef
from .internal import (
    ArtifactDraft,
    Decision,
    EventPage,
    EventRecord,
    NewEvent,
    RuntimeContext,
    StoredArtifact,
)


class ArtifactStore(Protocol):
    def put_proposed(self, context: RuntimeContext, draft: ArtifactDraft) -> StoredArtifact: ...

    def read_verified(self, context: RuntimeContext, ref: ArtifactRef) -> bytes: ...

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
