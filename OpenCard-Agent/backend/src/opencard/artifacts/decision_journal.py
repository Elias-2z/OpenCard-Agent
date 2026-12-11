"""Atomic artifact decisions and their event, using the same request-local DB."""

from pathlib import Path

from opencard.contracts.internal import EventRecord, NewEvent, PortError, RuntimeContext
from opencard.contracts.messages import DecisionMessage

from .event_store import FileEventStore


class FileDecisionJournal:
    def __init__(self, root: Path, *, max_log_bytes: int = 16 * 1024 * 1024) -> None:
        self._events = FileEventStore(root, max_log_bytes=max_log_bytes)

    def committed_message_ids(self, context: RuntimeContext) -> set[str]:
        """Only decisions with an atomic commit marker, excluding legacy events."""
        with self._events._files._transaction(context) as (_, db):
            exists = db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='decision_commits'"
            ).fetchone()
            if not exists:
                return set()
            return {row[0] for row in db.execute("SELECT message_id FROM decision_commits")}

    def commit_decision(self, context: RuntimeContext, event: NewEvent) -> EventRecord:
        event = self._events._validate_event(context, event)
        message = event.message.root
        if not isinstance(message, DecisionMessage) or message.sender != "orchestrator":
            raise PortError("INVALID_DECISION_EVENT", "Expected an orchestrator decision")
        refs = message.payload.output_refs
        if not refs or len({(r.artifact_id, r.revision) for r in refs}) != len(refs):
            raise PortError("INVALID_DECISION_TARGETS", "Targets must be nonempty and unique")
        files = self._events._files
        with files._transaction(context) as (root, db):
            self._events._table(db)
            db.execute("CREATE TABLE IF NOT EXISTS decision_commits (message_id TEXT PRIMARY KEY)")
            self._events._sync_log(root, db)
            record, inserted = self._events._append_in_transaction(db, event)
            if (
                not inserted
                and db.execute(
                    "SELECT 1 FROM decision_commits WHERE message_id=?", (message.message_id,)
                ).fetchone()
                is None
            ):
                raise PortError(
                    "UNCOUPLED_DECISION_EVENT", "Historical event has no atomic receipt"
                )
            for ref in refs:
                if inserted:
                    files._decide_in_transaction(context, root, db, ref, message.payload.decision)
                else:
                    # Replay returns the historical receipt, never reapplies an old state.
                    row = files._lookup(db, ref)
                    files._read(root, ref)
                    if row[8] != context.input_revision:
                        raise PortError("STALE_RESULT", "Obsolete decision input revision")
            if inserted:
                db.execute("INSERT INTO decision_commits VALUES (?)", (message.message_id,))
        self._events._refresh(context)
        return record
