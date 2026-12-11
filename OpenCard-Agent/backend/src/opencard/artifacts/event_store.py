"""Request-local durable events and a recoverable JSONL projection.

SQLite is authoritative. JSONL is refreshed only after commit. If refresh fails,
retrying the same message repairs the projection without duplicating the event.
"""

import hashlib
import json
import os
import sqlite3
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from opencard.contracts import parse_contract, serialize_contract
from opencard.contracts.internal import EventPage, EventRecord, NewEvent, PortError, RuntimeContext
from opencard.contracts.messages import Message

from .file_store import FileArtifactStore


class FileEventStore:
    def __init__(self, root: Path, *, max_log_bytes: int = 16 * 1024 * 1024) -> None:
        if max_log_bytes < 1:
            raise ValueError("max_log_bytes must be positive")
        self._files = FileArtifactStore(root)
        self.max_log_bytes = max_log_bytes

    @staticmethod
    def _table(db: sqlite3.Connection) -> None:
        db.execute("""CREATE TABLE IF NOT EXISTS events (
            sequence INTEGER PRIMARY KEY, message_id TEXT NOT NULL UNIQUE,
            idempotency_key TEXT NOT NULL UNIQUE, digest TEXT NOT NULL,
            record TEXT NOT NULL)""")

    @staticmethod
    def _record(raw: str) -> EventRecord:
        return EventRecord.model_validate_json(raw)

    def _sync_log(self, root: Path, db: sqlite3.Connection) -> None:
        rows = db.execute("SELECT record FROM events ORDER BY sequence").fetchall()
        expected = b"".join((row[0] + "\n").encode("utf-8") for row in rows)
        if len(expected) > self.max_log_bytes:
            raise PortError("EVENT_LOG_TOO_LARGE", "Event log exceeds configured limit")
        log = self._files._safe(root, "events.jsonl")
        existing = b""
        if log.exists():
            if log.stat().st_size > self.max_log_bytes:
                raise PortError("EVENT_LOG_TOO_LARGE", "Event log exceeds configured limit")
            existing = log.read_bytes()
        if existing == expected and log.exists():
            return
        completed = existing.rsplit(b"\n", 1)[0] + b"\n" if b"\n" in existing else b""
        prefix = existing if existing.endswith(b"\n") else completed
        if not expected.startswith(prefix):
            raise PortError("EVENT_LOG_CORRUPT", "JSONL is not a prefix of committed events")
        if existing and not existing.endswith(b"\n"):
            # Keep the complete interrupted projection, not just an error summary.
            backup = self._files._safe(root, f"events-recovery-{uuid4().hex}.bin")
            self._files._install(backup, existing)
        descriptor, name = tempfile.mkstemp(prefix=".events-", dir=root)
        pending = Path(name)
        try:
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(expected)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(pending, log)
        finally:
            pending.unlink(missing_ok=True)

    def _refresh(self, context: RuntimeContext) -> None:
        with self._files._transaction(context) as (root, db):
            self._table(db)
            self._sync_log(root, db)

    def _validate_event(self, context: RuntimeContext, event: NewEvent) -> NewEvent:
        validated = parse_contract("message", serialize_contract(event.message))
        assert isinstance(validated, Message)
        message = validated.root
        if event.event_type != message.kind:
            raise PortError("EVENT_TYPE_MISMATCH", "Event type differs from message kind")
        if (message.task_id, message.request_id, message.input_revision) != (
            context.task_id,
            context.request_id,
            context.input_revision,
        ):
            raise PortError("INVALID_CONTEXT", "Message does not match request context")
        return NewEvent(event_type=event.event_type, message=validated)

    def _append_in_transaction(
        self, db: sqlite3.Connection, event: NewEvent
    ) -> tuple[EventRecord, bool]:
        message = event.message.root
        validated = event.message
        canonical = serialize_contract(event)
        digest = hashlib.sha256(canonical).hexdigest()
        rows = db.execute(
            "SELECT digest, record FROM events WHERE message_id=? OR idempotency_key=?",
            (message.message_id, message.idempotency_key),
        ).fetchall()
        if rows:
            if len(rows) != 1 or rows[0][0] != digest:
                raise PortError("PROTOCOL_IDEMPOTENCY_CONFLICT", "Event identity conflict")
            record = self._record(rows[0][1])
        else:
            sequence = db.execute("SELECT COALESCE(MAX(sequence),0)+1 FROM events").fetchone()[0]
            record = EventRecord(
                event_type=event.event_type,
                message=validated,
                sequence=sequence,
                recorded_at=datetime.now(UTC).isoformat().replace("+00:00", "Z"),
            )
            encoded = json.dumps(
                record.model_dump(by_alias=True, exclude_unset=True),
                ensure_ascii=False,
                separators=(",", ":"),
            )
            used = db.execute(
                "SELECT COALESCE(SUM(length(CAST(record AS BLOB))+1),0) FROM events"
            ).fetchone()[0]
            if used + len(encoded.encode()) + 1 > self.max_log_bytes:
                raise PortError("EVENT_LOG_TOO_LARGE", "Event log exceeds configured limit")
            db.execute(
                "INSERT INTO events VALUES (?,?,?,?,?)",
                (sequence, message.message_id, message.idempotency_key, digest, encoded),
            )
        return record, not bool(rows)

    def append_event(self, context: RuntimeContext, event: NewEvent) -> EventRecord:
        event = self._validate_event(context, event)
        if event.event_type == "decision":
            raise PortError("ATOMIC_DECISION_REQUIRED", "Use DecisionJournal for decisions")
        with self._files._transaction(context) as (root, db):
            self._table(db)
            self._sync_log(root, db)
            record, _ = self._append_in_transaction(db, event)
        self._refresh(context)
        return record

    def read_events(self, context: RuntimeContext, after_sequence: int, limit: int) -> EventPage:
        if type(after_sequence) is not int or after_sequence < 0:
            raise PortError("INVALID_CURSOR", "Cursor must be a nonnegative integer")
        if type(limit) is not int or not 1 <= limit <= 1000:
            raise PortError("INVALID_PAGE_LIMIT", "Page limit must be between 1 and 1000")
        with self._files._transaction(context) as (root, db):
            self._table(db)
            self._sync_log(root, db)
            rows = db.execute(
                "SELECT record FROM events WHERE sequence>? ORDER BY sequence LIMIT ?",
                (after_sequence, limit + 1),
            ).fetchall()
            items = [self._record(row[0]) for row in rows[:limit]]
            return EventPage(
                items=items,
                next_cursor=items[-1].sequence if items else after_sequence,
                has_more=len(rows) > limit,
            )
