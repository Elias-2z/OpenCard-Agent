"""Dependency-free service boundaries; no storage implementation is implied."""

from typing import Protocol

from .base import ArtifactRef
from .internal import ArtifactDraft, Decision, RuntimeContext, StoredArtifact


class ArtifactStore(Protocol):
    def put_proposed(self, context: RuntimeContext, draft: ArtifactDraft) -> StoredArtifact: ...

    def read_verified(self, context: RuntimeContext, ref: ArtifactRef) -> bytes: ...

    def set_decision(
        self, context: RuntimeContext, ref: ArtifactRef, decision: Decision
    ) -> StoredArtifact: ...
