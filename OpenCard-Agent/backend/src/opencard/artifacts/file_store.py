"""Immutable file payloads with a transactional, request-local SQLite registry.

SQLite is Python's built-in local index, not an external service. A crash between
file installation and index commit may leave an unregistered file; never evidence.
The private store directory must not be concurrently modified by untrusted code.
"""

import hashlib
import os
import re
import sqlite3
import tempfile
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path
from typing import cast, get_args

from opencard.contracts.base import ArtifactKind, ArtifactRef
from opencard.contracts.internal import (
    ArtifactDraft,
    ArtifactState,
    Decision,
    PortError,
    RuntimeContext,
    StoredArtifact,
)

_ID = re.compile(r"^[a-z][a-z0-9_-]{0,63}$")


class FileArtifactStore:
    def __init__(self, root: Path, *, max_bytes: int = 64 * 1024 * 1024) -> None:
        if root.is_symlink():
            raise PortError("UNSAFE_PATH", "Store root cannot be a symlink")
        self.root = root.resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.max_bytes = max_bytes

    def _request_root(self, context: RuntimeContext) -> Path:
        if not all(_ID.fullmatch(x) for x in (context.task_id, context.request_id)):
            raise PortError("INVALID_CONTEXT", "Invalid task/request identity")
        if type(context.input_revision) is not int or context.input_revision < 1:
            raise PortError("INVALID_CONTEXT", "Invalid input revision")
        expected = self.root / context.task_id / context.request_id
        if context.task_root.absolute() != expected:
            raise PortError("INVALID_CONTEXT", "Task root does not match request identity")
        for directory in (expected.parent, expected):
            if directory.is_symlink():
                raise PortError("UNSAFE_PATH", "Symlinked request directory")
            directory.mkdir(exist_ok=True)
        return expected

    def _safe(self, root: Path, relative: str) -> Path:
        parts = relative.split("/")
        if not relative or any(p in ("", ".", "..") for p in parts) or "\\" in relative:
            raise PortError("UNSAFE_PATH", "Unsafe relative artifact path")
        if relative.startswith("/") or ":" in relative:
            raise PortError("UNSAFE_PATH", "Absolute artifact path is forbidden")
        target = root.joinpath(*parts)
        for item in [target, *target.parents]:
            if item == root:
                break
            if item.is_symlink():
                raise PortError("UNSAFE_PATH", "Symlinked artifact path")
        if not target.resolve().is_relative_to(root):
            raise PortError("UNSAFE_PATH", "Artifact escapes task directory")
        return target

    @contextmanager
    def _transaction(self, context: RuntimeContext) -> Iterator[tuple[Path, sqlite3.Connection]]:
        root = self._request_root(context)
        for name in (
            "registry.sqlite3",
            "registry.sqlite3-journal",
            "registry.sqlite3-wal",
            "registry.sqlite3-shm",
        ):
            self._safe(root, name)
        try:
            with closing(sqlite3.connect(root / "registry.sqlite3", timeout=5)) as db, db:
                db.execute("BEGIN IMMEDIATE")
                db.execute("""CREATE TABLE IF NOT EXISTS artifacts (
                    artifact_id TEXT NOT NULL, revision INTEGER NOT NULL,
                    kind TEXT NOT NULL, path TEXT NOT NULL UNIQUE, sha256 TEXT NOT NULL,
                    schema_version TEXT NOT NULL, media_type TEXT NOT NULL,
                    state TEXT NOT NULL, input_revision INTEGER NOT NULL,
                    PRIMARY KEY(artifact_id, revision))""")
                yield root, db
        except (sqlite3.Error, OSError) as exc:
            raise PortError(
                "STORAGE_IO_ERROR", "Artifact storage I/O failed", retryable=True
            ) from exc

    @staticmethod
    def _stored(row: tuple[object, ...]) -> StoredArtifact:
        return StoredArtifact(
            ref=ArtifactRef.model_validate(
                dict(
                    zip(
                        ("artifactId", "revision", "kind", "path", "sha256", "schemaVersion"),
                        row[:6],
                        strict=True,
                    )
                )
            ),
            media_type=str(row[6]),
            state=cast(ArtifactState, row[7]),
        )

    def _lookup(self, db: sqlite3.Connection, ref: ArtifactRef) -> tuple[object, ...]:
        row = db.execute(
            "SELECT * FROM artifacts WHERE artifact_id=? AND revision=?",
            (ref.artifact_id, ref.revision),
        ).fetchone()
        if row is None:
            raise PortError("ARTIFACT_NOT_FOUND", "Artifact is not registered in this request")
        record = self._stored(row)
        if record.ref != ref:
            raise PortError(
                "ARTIFACT_REFERENCE_MISMATCH", "Artifact reference differs from registry"
            )
        return cast(tuple[object, ...], row)

    def _read(self, root: Path, ref: ArtifactRef, max_bytes: int | None = None) -> bytes:
        if max_bytes is not None and (type(max_bytes) is not int or max_bytes < 0):
            raise ValueError("Invalid read limit")
        limit = self.max_bytes if max_bytes is None else min(self.max_bytes, max_bytes)
        target = self._safe(root, ref.path)
        if target.stat().st_size > limit:
            raise PortError("ARTIFACT_TOO_LARGE", "Stored payload exceeds configured limit")
        with target.open("rb") as stream:
            content = stream.read(limit + 1)
        if len(content) > limit:
            raise PortError("ARTIFACT_TOO_LARGE", "Stored payload exceeds configured limit")
        if hashlib.sha256(content).hexdigest() != ref.sha256:
            raise PortError(
                "ARTIFACT_HASH_MISMATCH", "Artifact payload does not match recorded hash"
            )
        return content

    @staticmethod
    def _install(target: Path, content: bytes) -> None:
        target.parent.mkdir(parents=True, exist_ok=True)
        descriptor, name = tempfile.mkstemp(prefix=".pending-", dir=target.parent)
        pending = Path(name)
        try:
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(content)
                stream.flush()
                os.fsync(stream.fileno())
            # Hard-link installation never overwrites an existing payload.
            try:
                os.link(pending, target)
            except FileExistsError as exc:
                if target.read_bytes() != content:
                    raise PortError(
                        "ARTIFACT_CONFLICT", "Unregistered file has conflicting content"
                    ) from exc
        finally:
            pending.unlink(missing_ok=True)

    def put_proposed(self, context: RuntimeContext, draft: ArtifactDraft) -> StoredArtifact:
        if draft.schema_version != "0.1.0":
            raise PortError("UNSUPPORTED_PROTOCOL_VERSION", "Unsupported artifact schema version")
        if len(draft.content) > self.max_bytes:
            raise PortError("ARTIFACT_TOO_LARGE", "Payload exceeds configured limit")
        if not draft.media_type or any(c in draft.media_type for c in "\r\n"):
            raise PortError("INVALID_MEDIA_TYPE", "Invalid artifact media type")
        if draft.kind not in get_args(ArtifactKind):
            raise PortError("INVALID_ARTIFACT_KIND", "Invalid artifact kind")
        digest = hashlib.sha256(draft.content).hexdigest()
        with self._transaction(context) as (root, db):
            rows = db.execute(
                "SELECT * FROM artifacts WHERE artifact_id=? ORDER BY revision DESC", (draft.kind,)
            ).fetchall()
            for row in rows:
                if (row[4], row[5], row[6], row[8]) == (
                    digest,
                    draft.schema_version,
                    draft.media_type,
                    context.input_revision,
                ):
                    stored = self._stored(row)
                    self._read(root, stored.ref)
                    return stored
            revision = int(rows[0][1]) + 1 if rows else 1
            relative = f"artifacts/{draft.kind}/r{revision:04d}.data"
            target = self._safe(root, relative)
            self._install(target, draft.content)
            db.execute(
                "INSERT INTO artifacts VALUES (?,?,?,?,?,?,?,?,?)",
                (
                    draft.kind,
                    revision,
                    draft.kind,
                    relative,
                    digest,
                    draft.schema_version,
                    draft.media_type,
                    "proposed",
                    context.input_revision,
                ),
            )
            row = db.execute(
                "SELECT * FROM artifacts WHERE artifact_id=? AND revision=?", (draft.kind, revision)
            ).fetchone()
            return self._stored(row)

    def read_verified(
        self, context: RuntimeContext, ref: ArtifactRef, *, max_bytes: int | None = None
    ) -> bytes:
        # Validate even forged paths before looking at the registry.
        with self._transaction(context) as (root, db):
            self._safe(root, ref.path)
            self._lookup(db, ref)
            return self._read(root, ref, max_bytes)

    def list_accepted(self, context: RuntimeContext) -> list[StoredArtifact]:
        """List metadata for this input revision; read_verified checks payload bytes."""
        with self._transaction(context) as (_, db):
            rows = db.execute(
                "SELECT * FROM artifacts WHERE state='accepted' AND input_revision=? "
                "ORDER BY kind, revision",
                (context.input_revision,),
            ).fetchall()
            return [self._stored(row) for row in rows]

    def _decide_in_transaction(
        self,
        context: RuntimeContext,
        root: Path,
        db: sqlite3.Connection,
        ref: ArtifactRef,
        decision: Decision,
    ) -> StoredArtifact:
        if decision not in ("accept", "reject", "supersede"):
            raise PortError("INVALID_DECISION", "Unknown artifact decision")
        target_state = {"accept": "accepted", "reject": "rejected", "supersede": "superseded"}[
            decision
        ]
        row = self._lookup(db, ref)
        self._read(root, ref)
        if row[8] != context.input_revision:
            raise PortError("STALE_RESULT", "Cannot decide an obsolete input revision")
        previous = str(row[7])
        if previous != target_state and (previous, target_state) not in {
            ("proposed", "accepted"),
            ("proposed", "rejected"),
            ("accepted", "superseded"),
        }:
            raise PortError("INVALID_STATE_TRANSITION", "Artifact decision conflicts with state")
        db.execute(
            "UPDATE artifacts SET state=? WHERE artifact_id=? AND revision=?",
            (target_state, ref.artifact_id, ref.revision),
        )
        return StoredArtifact(ref, str(row[6]), cast(ArtifactState, target_state))

    def set_decision(
        self, context: RuntimeContext, ref: ArtifactRef, decision: Decision
    ) -> StoredArtifact:
        """Low-level state operation; workflow decisions must use DecisionJournal."""
        with self._transaction(context) as (root, db):
            return self._decide_in_transaction(context, root, db, ref, decision)
