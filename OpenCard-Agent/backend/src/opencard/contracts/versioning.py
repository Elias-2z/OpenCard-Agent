"""Version-chain and cross-version comparison DTOs for the local task service.

These are additive service outputs (CLI JSON) rather than new wire artifacts:
no CardSpec/LayoutSpec field changes, no new ArtifactKind, and the 0.1.0 JSON
Schema keeps its existing structure. Legacy stored TaskViews stay readable
because every new field has a default.
"""

from typing import Literal

from pydantic import Field

from .base import ArtifactKind, ArtifactRef, Contract
from .tasks import TaskState

VersionRelation = Literal["root", "modify", "retry"]
DifferenceStatus = Literal["same", "changed", "only_left", "only_right"]
MAX_VERSION_NODES = 100
MAX_DIFFERENCES = 200


class VersionNode(Contract):
    request_id: str
    task_id: str
    version: int = Field(ge=1)
    relation: VersionRelation
    state: TaskState
    updated_at: str
    modify_of_request_id: str | None = None
    retry_of_request_id: str | None = None
    artifacts: list[ArtifactRef] = Field(default_factory=list)


class VersionChain(Contract):
    schema_version: Literal["0.1.0"] = "0.1.0"
    request_id: str
    nodes: list[VersionNode] = Field(min_length=1, max_length=MAX_VERSION_NODES)


class ArtifactDifference(Contract):
    kind: ArtifactKind
    status: DifferenceStatus
    left: ArtifactRef | None = None
    right: ArtifactRef | None = None
    changes: list[str] = Field(default_factory=list, max_length=MAX_DIFFERENCES)


class VersionComparison(Contract):
    schema_version: Literal["0.1.0"] = "0.1.0"
    left_request_id: str
    right_request_id: str
    left_state: TaskState
    right_state: TaskState
    truncated: bool = False
    artifacts: list[ArtifactDifference] = Field(default_factory=list)
