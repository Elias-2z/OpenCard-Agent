"""Program-owned publication: immutable payload + result + atomic accept receipt.

These are publication audit envelopes, not a claim that every Agent invocation
already uses dispatch/result transport. Acceptance concerns the payload's local
validation, and never substitutes for a task's build/delivery verdict.
"""

import hashlib
from datetime import UTC, datetime
from pathlib import Path

from opencard.artifacts import FileArtifactStore, FileDecisionJournal, FileEventStore
from opencard.contracts import Message, parse_contract
from opencard.contracts.base import ArtifactKind, ArtifactRef, Stage
from opencard.contracts.internal import (
    ArtifactDraft,
    EventPage,
    NewEvent,
    PortError,
    RuntimeContext,
)
from opencard.contracts.messages import (
    DecisionMessage,
    DecisionPayload,
    ResultMessage,
    ResultPayload,
)

_SCHEMAS = {
    "card_spec": "card-spec",
    "layout_spec": "layout-spec",
    "capability_profile": "capability-profile",
    "source_manifest": "source-manifest",
    "feedback": "feedback",
}
_STAGES: dict[ArtifactKind, Stage] = {
    "user_input": "requirements",
    "capability_profile": "requirements",
    "card_spec": "requirements",
    "layout_spec": "layout",
    "source_manifest": "codegen",
    "source_archive": "codegen",
    "raw_log": "validation",
    "feedback": "validation",
    "hap": "delivery",
    "screenshot": "validation",
}


class RequestArtifacts:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.files = FileArtifactStore(root)
        self.events = FileEventStore(root)
        self.decisions = FileDecisionJournal(root)

    def context(self, task_id: str, request_id: str, revision: int = 1) -> RuntimeContext:
        return RuntimeContext(task_id, request_id, revision, self.root / task_id / request_id)

    def event_page(self, context: RuntimeContext, after: int = 0, limit: int = 100) -> EventPage:
        return self.events.read_events(context, after, limit)

    def _messages(self, context: RuntimeContext) -> list[Message]:
        messages: list[Message] = []
        cursor = 0
        while True:
            page = self.events.read_events(context, cursor, 1000)
            messages.extend(record.message for record in page.items)
            if not page.has_more:
                return messages
            cursor = page.next_cursor

    def list_refs(self, context: RuntimeContext) -> list[ArtifactRef]:
        if not context.task_root.exists():
            return []
        stored = self.files.list_accepted(context)
        messages = self._messages(context)
        committed = self.decisions.committed_message_ids(context)
        receipts = {
            (ref.artifact_id, ref.revision, ref.sha256)
            for message in messages
            if isinstance(message.root, DecisionMessage)
            and message.root.payload.decision == "accept"
            and message.root.message_id in committed
            for ref in message.root.payload.output_refs
        }
        for artifact in stored:
            if (
                artifact.ref.artifact_id,
                artifact.ref.revision,
                artifact.ref.sha256,
            ) not in receipts:
                raise PortError(
                    "ARTIFACT_ACCEPTANCE_MISSING", "Accepted artifact has no audit decision"
                )
        return [item.ref for item in stored]

    def publish(self, context: RuntimeContext, kind: ArtifactKind, content: bytes) -> ArtifactRef:
        if kind not in _STAGES:
            raise PortError("UNSUPPORTED_PUBLICATION", "Artifact kind not supported by this flow")
        if kind in _SCHEMAS:
            parse_contract(_SCHEMAS[kind], content)
        media = {
            "source_archive": "application/zip",
            "hap": "application/octet-stream",
            "screenshot": "image/png",
        }.get(kind, "application/json")
        stored = self.files.put_proposed(context, ArtifactDraft(kind, "0.1.0", content, media))
        if stored.state not in ("proposed", "accepted"):
            raise PortError("ARTIFACT_NOT_CURRENT", "Cannot republish a terminal artifact")
        ref = stored.ref
        identity = hashlib.sha256(f"{kind}:{ref.revision}:{ref.sha256}".encode()).hexdigest()[:32]
        message_id = "result_" + identity
        previous = next(
            (m.root for m in self._messages(context) if m.root.message_id == message_id), None
        )
        created = (
            previous.created_at
            if previous
            else datetime.now(UTC).isoformat().replace("+00:00", "Z")
        )
        common = dict(
            protocol_version="0.1.0",
            task_id=context.task_id,
            request_id=context.request_id,
            correlation_id="publish_" + identity,
            created_at=created,
            sender="orchestrator",
            recipient="orchestrator",
            stage=_STAGES[kind],
            attempt=1,
            input_revision=context.input_revision,
        )
        result = ResultMessage.model_validate(
            dict(
                **common,
                kind="result",
                message_id=message_id,
                idempotency_key=message_id,
                causation_id=None,
                payload=ResultPayload(outputs=[ref], summary="Program-validated artifact: " + kind),
            )
        )
        self.events.append_event(context, NewEvent(event_type="result", message=Message(result)))
        decision_id = "accept_" + identity
        decision = DecisionMessage.model_validate(
            dict(
                **common,
                kind="decision",
                message_id=decision_id,
                idempotency_key=decision_id,
                causation_id=message_id,
                payload=DecisionPayload(
                    decision="accept",
                    output_refs=[ref],
                    reason="Local artifact checks passed; this is not an overall delivery verdict",
                ),
            )
        )
        self.decisions.commit_decision(
            context, NewEvent(event_type="decision", message=Message(decision))
        )
        return ref

    def read(self, context: RuntimeContext, artifact_id: str, revision: int) -> bytes:
        if type(revision) is not int or revision < 1:
            raise PortError("ARTIFACT_NOT_FOUND", "Invalid artifact revision")
        ref = next(
            (
                ref
                for ref in self.list_refs(context)
                if (ref.artifact_id, ref.revision) == (artifact_id, revision)
            ),
            None,
        )
        if ref is None:
            raise PortError("ARTIFACT_NOT_FOUND", "Artifact is not accepted in this request")
        return self.files.read_verified(context, ref)
