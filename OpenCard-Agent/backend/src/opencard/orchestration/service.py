"""Durable submit/claim/status/cancel, with no automatic replay of paid work.

SQLite task views are a projection; M03 owns accepted payloads and their atomic
decision receipts. A process-wide OS lock permits one worker per task root.
"""

import asyncio
import errno
import hashlib
import json
import re
import sqlite3
import sys
import time
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import cast
from uuid import uuid4

from pydantic import JsonValue

from opencard.contracts import LayoutSpec, parse_contract, serialize_contract
from opencard.contracts.artifacts import CapabilityProfile, SourceManifest
from opencard.contracts.base import ArtifactKind, ArtifactRef, Stage
from opencard.contracts.diagnostics import ContractDiagnostic
from opencard.contracts.display import DisplayTargets
from opencard.contracts.feedback import CardFeedback, FeedbackDraft
from opencard.contracts.internal import (
    BuildObservation,
    EventPage,
    PortError,
    RuntimeContext,
    ToolchainConfig,
    WorkspaceSnapshot,
)
from opencard.contracts.io import parse_json
from opencard.contracts.layout import Column, Grid, Node, Row
from opencard.contracts.model import ModelClient, ModelRequest, ModelResponse
from opencard.contracts.ports import CancellationToken
from opencard.contracts.preview_link import PreviewSelection, TaskPreviewAttachment
from opencard.contracts.tasks import ModifyCommand, SubmitCommand, TaskCheck, TaskState, TaskView
from opencard.contracts.versioning import (
    MAX_VERSION_NODES,
    ArtifactDifference,
    VersionChain,
    VersionComparison,
    VersionNode,
    VersionRelation,
)
from opencard.external_data import normalize_external, read_external
from opencard.generation import archive_source, verify_snapshot
from opencard.model_flow import FlowResult, run_model_flow
from opencard.validation.display_targets import require_model_scope, require_static_design_targets

from .preview_link import attach_preview, attachment_refs, read_attachment
from .publication import RequestArtifacts
from .versions import diff_json

if sys.platform == "win32":
    import msvcrt
else:
    import fcntl

_PHASES: dict[str, TaskState] = {
    "requirements": "SPECIFYING",
    "layout": "PLANNING",
    "codegen": "GENERATING",
    "validation": "VALIDATING",
}

# A version can only continue from a terminal request that still owns the three
# artifacts a downstream regeneration needs; in-progress work is never editable.
_EDITABLE_PARENT_STATES: tuple[TaskState, ...] = ("COMPLETED", "BLOCKED_ENVIRONMENT")
_VERSION_BASELINE_KINDS = frozenset({"card_spec", "layout_spec", "source_manifest"})
_COMPARABLE_JSON_KINDS = frozenset({"card_spec", "layout_spec"})


def _latest_by_kind(refs: list[ArtifactRef]) -> dict[ArtifactKind, ArtifactRef]:
    latest: dict[ArtifactKind, ArtifactRef] = {}
    for ref in refs:
        current = latest.get(ref.kind)
        if current is None or ref.revision > current.revision:
            latest[ref.kind] = ref
    return latest


def _contains_nodes(root: Node, node_ids: set[str]) -> bool:
    remaining = node_ids.copy()
    stack = [root]
    while stack and remaining:
        node = stack.pop()
        remaining.discard(node.id)
        if isinstance(node, (Column, Grid, Row)):
            stack.extend(node.children)
    return not remaining


def _now() -> str:
    return datetime.now(UTC).isoformat()


class _Cancellation:
    def __init__(self, service: "LocalTaskService", request_id: str) -> None:
        self.service, self.request_id = service, request_id

    def is_cancelled(self) -> bool:
        return self.service.get(self.request_id).cancel_requested


class _BudgetedClient:
    def __init__(self, service: "LocalTaskService", request_id: str, client: ModelClient) -> None:
        self.service, self.request_id, self.client = service, request_id, client

    async def generate(
        self, request: ModelRequest, cancellation: CancellationToken | None = None
    ) -> ModelResponse:
        # Reserve durably BEFORE external work. A timeout/crash never refunds it.
        if cancellation and cancellation.is_cancelled():
            raise PortError("CANCELLED", "Task cancellation requested")
        with self.service._db() as db:
            view = self.service._get(db, self.request_id)
            if view.model_calls_reserved >= view.max_model_calls:
                raise PortError("MODEL_BUDGET_EXHAUSTED", "Task model budget exhausted")
            view.model_calls_reserved += 1
            self.service._save(db, view)
            ordinal = view.model_calls_reserved
            db.execute(
                "INSERT INTO model_calls VALUES (?, ?, ?, ?)",
                (self.request_id, ordinal, "STARTED", None),
            )
        try:
            # First M07 slice has no supplier retries. This makes every durable
            # reservation bound exactly one allowed HTTP attempt for M06 clients.
            response = await self.client.generate(
                request.model_copy(update={"max_attempts": 1}), cancellation
            )
            if response.attempts != 1:
                raise PortError("MODEL_ATTEMPT_MISMATCH", "Client exceeded assigned attempt")
        except BaseException:
            with self.service._db() as db:
                db.execute(
                    "UPDATE model_calls SET state='INTERRUPTED_OR_FAILED' "
                    "WHERE request_id=? AND ordinal=?",
                    (self.request_id, ordinal),
                )
            raise
        # Raw content, prompts, provider errors and credentials never enter DB.
        usage = response.model_dump(exclude={"content"})
        with self.service._db() as db:
            db.execute(
                "UPDATE model_calls SET state='SUCCEEDED', summary=? "
                "WHERE request_id=? AND ordinal=?",
                (json.dumps(usage), self.request_id, ordinal),
            )
        return response


class LocalTaskService:
    def __init__(
        self,
        root: Path,
        *,
        profile: Path,
        template: Path,
        template_manifest: Path,
        client_factory: Callable[[], ModelClient],
        config: ToolchainConfig | None = None,
    ) -> None:
        if root.is_symlink():
            raise PortError("UNSAFE_PATH", "Task root cannot be symlinked")
        self.root = root.resolve()
        self.profile, self.template, self.template_manifest = profile, template, template_manifest
        self.client_factory, self.config = client_factory, config
        base = template.resolve()
        if self.root.is_relative_to(base) or base.is_relative_to(self.root):
            raise PortError("UNSAFE_PATH", "Task root must be separate from template")
        self.root.mkdir(parents=True, exist_ok=True)
        for name in (
            "tasks.sqlite3",
            "tasks.sqlite3-journal",
            "tasks.sqlite3-wal",
            "tasks.sqlite3-shm",
            ".worker.lock",
            "requests",
            "registry",
        ):
            if (self.root / name).is_symlink():
                raise PortError("UNSAFE_PATH", "Task control paths cannot be symlinked")
        (self.root / "requests").mkdir(exist_ok=True)
        self.publications = RequestArtifacts(self.root / "registry")
        with self._db() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS tasks (
                request_id TEXT PRIMARY KEY, idem TEXT NOT NULL UNIQUE,
                body TEXT NOT NULL, profile BLOB NOT NULL,
                view TEXT NOT NULL, claimed INTEGER NOT NULL DEFAULT 0)""")
            db.execute("""CREATE TABLE IF NOT EXISTS history (
                sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                request_id TEXT NOT NULL, view TEXT NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS model_calls (
                request_id TEXT NOT NULL, ordinal INTEGER NOT NULL,
                state TEXT NOT NULL, summary TEXT, PRIMARY KEY(request_id, ordinal))""")
            db.execute("""CREATE TABLE IF NOT EXISTS request_inputs (
                request_id TEXT PRIMARY KEY REFERENCES tasks(request_id),
                original_description TEXT NOT NULL, captured_at TEXT NOT NULL,
                capture_version INTEGER NOT NULL)""")

    @contextmanager
    def _db(self) -> Iterator[sqlite3.Connection]:
        with closing(sqlite3.connect(self.root / "tasks.sqlite3", timeout=5)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            yield db

    @contextmanager
    def _worker(self) -> Iterator[None]:
        with (self.root / ".worker.lock").open("a+b") as lock:
            try:
                if sys.platform == "win32":
                    # Lock byte zero even for an empty lock file created by an older version.
                    lock.seek(0)
                    msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as exc:
                if isinstance(exc, BlockingIOError) or (
                    sys.platform == "win32" and exc.errno == errno.EACCES
                ):
                    raise PortError("TASK_WORKER_BUSY", "Single task worker is occupied") from None
                raise
            try:
                yield
            finally:
                if sys.platform == "win32":
                    lock.seek(0)
                    msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    fcntl.flock(lock, fcntl.LOCK_UN)

    @contextmanager
    def _feedback_lock(self, request_id: str) -> Iterator[None]:
        """Serialize feedback writes per request without touching the worker lock.

        A build may hold the worker lock for minutes; feedback must stay cheap, so
        it uses its own lock file and waits briefly instead of failing a build.
        """
        directory = self.root / "requests" / request_id
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / ".feedback.lock"
        deadline = time.monotonic() + 10
        with path.open("a+b") as lock:
            while True:
                try:
                    if sys.platform == "win32":
                        lock.seek(0)
                        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                    else:
                        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except OSError as exc:
                    busy = isinstance(exc, BlockingIOError) or (
                        sys.platform == "win32" and exc.errno == errno.EACCES
                    )
                    if not busy or time.monotonic() >= deadline:
                        raise PortError(
                            "FEEDBACK_BUSY", "Feedback write is busy", retryable=True
                        ) from None
                    time.sleep(0.02)
            try:
                yield
            finally:
                if sys.platform == "win32":
                    lock.seek(0)
                    msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    fcntl.flock(lock, fcntl.LOCK_UN)

    @staticmethod
    def _get(db: sqlite3.Connection, request_id: str) -> TaskView:
        if not re.fullmatch(r"req_[0-9a-f]{32}", request_id):
            raise PortError("TASK_NOT_FOUND", "Request not found")
        row = db.execute("SELECT view FROM tasks WHERE request_id=?", (request_id,)).fetchone()
        if row is None:
            raise PortError("TASK_NOT_FOUND", "Request not found")
        return TaskView.model_validate_json(row[0])

    def _save(self, db: sqlite3.Connection, view: TaskView) -> None:
        self._project_artifacts(view)
        view.updated_at = _now()
        data = view.model_dump_json(by_alias=True)
        db.execute("UPDATE tasks SET view=? WHERE request_id=?", (data, view.request_id))
        db.execute("INSERT INTO history(request_id,view) VALUES (?,?)", (view.request_id, data))

    def submit(self, command: SubmitCommand) -> TaskView:
        with self._db() as db:
            return self._submit(db, command)

    def submit_external(
        self,
        payload: bytes | dict[str, JsonValue],
        *,
        idempotency_key: str,
        display_targets: DisplayTargets | None = None,
        max_model_calls: int = 2,
        max_active_seconds: int = 360,
    ) -> TaskView:
        """Register a static external snapshot. Advance the returned request separately."""
        raw = read_external(payload)
        if (
            (display_targets is None and raw.sizes != ["2x2"])
            or (display_targets is not None and set(raw.sizes) != set(display_targets.sizes))
        ):
            raise PortError(
                "INVALID_EXTERNAL_DATA",
                "Provide display targets matching the JSON sizes (required beyond 2x2)",
                diagnostics=(ContractDiagnostic("DISPLAY_TARGETS", "/sizes"),),
            )
        return self.submit(
            SubmitCommand(
                description=raw.description,
                sizes=raw.sizes,
                display_targets=display_targets,
                external_input=raw,
                idempotency_key=idempotency_key,
                max_model_calls=max_model_calls,
                max_active_seconds=max_active_seconds,
            )
        )

    def submit_with_status(
        self, command: SubmitCommand, *, original_description: str | None = None
    ) -> tuple[TaskView, bool]:
        """Atomically distinguish a new submission from an idempotent replay."""
        with self._db() as db:
            exists = db.execute(
                "SELECT 1 FROM tasks WHERE idem=?", (command.idempotency_key,)
            ).fetchone()
            if original_description is not None and (
                not isinstance(original_description, str)
                or not original_description.strip()
                or len(original_description) > 8000
            ):
                raise ValueError("Invalid original description")
            view = self._submit(db, command)
            if exists is None and original_description is not None:
                db.execute(
                    "INSERT INTO request_inputs VALUES (?,?,?,1)",
                    (
                        view.request_id,
                        original_description,
                        _now(),
                    ),
                )
            return view, exists is None

    def retry_capacity(
        self, request_id: str, *, description: str, idempotency_key: str
    ) -> TaskView:
        """Explicit new submission, never a resume or an automatic model attempt."""
        with self._db() as db:
            parent = self._get(db, request_id)
            if (
                parent.state != "WAITING_INPUT"
                or parent.error_code != "TEXT_LAYOUT_NEEDS_CLARIFICATION"
                or parent.cancel_requested
            ):
                raise PortError("CAPACITY_RETRY_NOT_ALLOWED", "Task is not awaiting concise input")
            row = db.execute(
                "SELECT body,profile FROM tasks WHERE request_id=?", (request_id,)
            ).fetchone()
            original = SubmitCommand.model_validate_json(row[0])
            if original.display_targets is None:
                raise PortError("CAPACITY_RETRY_NOT_ALLOWED", "Explicit display targets required")
            command = SubmitCommand.model_validate(
                original.model_dump()
                | {
                    "description": description,
                    "idempotency_key": idempotency_key,
                }
            )
            if command.description.strip() == original.description.strip():
                raise PortError("CAPACITY_INPUT_UNCHANGED", "Provide revised concise wording")
            return self._submit(db, command, retry_of=request_id, profile=bytes(row[1]))

    def modify(
        self,
        parent_request_id: str,
        command: ModifyCommand,
        *,
        original_description: str | None = None,
    ) -> TaskView:
        """Create the next version as a separate, durable request.

        The parent directory, registry and accepted payloads are never written:
        continuing a work means a new request that carries its own artifacts.
        Sizes, display targets and delivery level come from the parent command,
        so a revision can re-word the need but not silently change scope.
        """
        parent = self.get(parent_request_id)
        if parent.cancel_requested or parent.state not in _EDITABLE_PARENT_STATES:
            raise PortError(
                "MODIFY_PARENT_NOT_EDITABLE", "Only a terminal, uncancelled work is editable"
            )
        kinds = {ref.kind for ref in parent.latest_artifacts}
        missing = sorted(_VERSION_BASELINE_KINDS - kinds)
        if missing:
            raise PortError("MODIFY_BASELINE_MISSING", "Parent work has no editable baseline")
        with self._db() as db:
            row = db.execute(
                "SELECT body,profile FROM tasks WHERE request_id=?", (parent_request_id,)
            ).fetchone()
            if row is None:
                raise PortError("TASK_NOT_FOUND", "Request not found")
            inherited = SubmitCommand.model_validate_json(row[0])
            effective = SubmitCommand.model_validate(
                inherited.model_dump()
                | {
                    "description": command.description,
                    "idempotency_key": command.idempotency_key,
                    "max_model_calls": command.max_model_calls,
                    "max_active_seconds": command.max_active_seconds,
                }
            )
            view = self._submit(
                db,
                effective,
                modify_of=parent_request_id,
                profile=bytes(row[1]),
                version=parent.version + 1,
            )
            if original_description is not None:
                if not original_description.strip() or len(original_description) > 8000:
                    raise ValueError("Invalid original description")
                db.execute(
                    "INSERT INTO request_inputs VALUES (?,?,?,1) "
                    "ON CONFLICT(request_id) DO NOTHING",
                    (view.request_id, original_description, _now()),
                )
            return view

    def _submit(
        self,
        db: sqlite3.Connection,
        command: SubmitCommand,
        *,
        retry_of: str | None = None,
        modify_of: str | None = None,
        profile: bytes | None = None,
        version: int = 1,
    ) -> TaskView:
        # One transaction covers eligibility, idempotency and the new identity.
        if command.display_targets is not None:
            try:
                require_static_design_targets(command.display_targets)
            except ValueError as exc:
                raise PortError(
                    "UNSUPPORTED_DISPLAY_TARGET", "Display target is not supported"
                ) from exc
        if command.external_input is not None:
            if command.external_input.sizes != command.sizes:
                raise PortError("INVALID_EXTERNAL_DATA", "Snapshot and task sizes must match")
            normalize_external(command.external_input)
        # Excluding optional fields preserves legacy idempotency bytes.
        body = command.model_dump_json(by_alias=True, exclude_none=True)
        previous = db.execute(
            "SELECT request_id,body FROM tasks WHERE idem=?", (command.idempotency_key,)
        ).fetchone()
        if previous:
            view = self._get(db, previous[0])
            if (
                previous[1] != body
                or view.retry_of_request_id != retry_of
                or view.modify_of_request_id != modify_of
            ):
                raise PortError("IDEMPOTENCY_CONFLICT", "Key already used for different input")
            return self._project_artifacts(view)
        if profile is None:
            profile = self.profile.read_bytes()
        capability = parse_contract("capability-profile", profile)
        assert isinstance(capability, CapabilityProfile)
        if command.sizes != ["2x2"]:
            require_model_scope(tuple(command.sizes), command.display_targets, capability)
        if command.max_active_seconds > capability.limits.max_task_seconds:
            raise PortError("TASK_BUDGET_INVALID", "Task deadline exceeds capability limit")
        profile = serialize_contract(capability)
        view = TaskView(
            task_id="task_" + uuid4().hex,
            request_id="req_" + uuid4().hex,
            retry_of_request_id=retry_of,
            modify_of_request_id=modify_of,
            version=version,
            state="RECEIVED",
            updated_at=_now(),
            max_model_calls=command.max_model_calls,
            checks=[
                TaskCheck(check_id=name, status="NOT_RUN", summary="Not executed")
                for name in ("build", "preview", "device_runtime")
            ],
        )
        db.execute(
            "INSERT INTO tasks(request_id,idem,body,profile,view) VALUES (?,?,?,?,?)",
            (view.request_id, command.idempotency_key, body, profile, view.model_dump_json()),
        )
        self._save(db, view)
        return view

    def get(self, request_id: str) -> TaskView:
        with self._db() as db:
            view = self._get(db, request_id)
        return self._project_artifacts(view)

    def find_submission(self, idempotency_key: str) -> str | None:
        """Trusted gateway lookup inside this service's already isolated root."""
        with self._db() as db:
            row = db.execute(
                "SELECT request_id FROM tasks WHERE idem=?", (idempotency_key,)
            ).fetchone()
        return str(row[0]) if row else None

    def is_claimed(self, request_id: str) -> bool:
        with self._db() as db:
            self._get(db, request_id)
            row = db.execute(
                "SELECT claimed FROM tasks WHERE request_id=?", (request_id,)
            ).fetchone()
        return bool(row[0])

    def recent(
        self, limit: int = 20, before: int | None = None
    ) -> tuple[list[TaskView], int | None]:
        if not 1 <= limit <= 50 or (before is not None and before < 1):
            raise ValueError("Invalid task page")
        with self._db() as db:
            rows = db.execute(
                "SELECT rowid,view FROM tasks WHERE rowid < ? ORDER BY rowid DESC LIMIT ?",
                (before if before is not None else 9223372036854775807, limit + 1),
            ).fetchall()
        page = rows[:limit]
        return (
            [TaskView.model_validate_json(row[1]) for row in page],
            int(page[-1][0]) if len(rows) > limit else None,
        )

    def list_work_requests(self) -> list[tuple[TaskView, SubmitCommand]]:
        """Read persisted version identities and their original input for the local workspace."""
        with self._db() as db:
            return [
                (TaskView.model_validate_json(view), SubmitCommand.model_validate_json(body))
                for view, body in db.execute("SELECT view,body FROM tasks ORDER BY rowid")
            ]

    def _context(self, view: TaskView) -> RuntimeContext:
        return self.publications.context(view.task_id, view.request_id, view.input_revision)

    def _project_artifacts(self, view: TaskView) -> TaskView:
        # M03 is authoritative even if a process died before saving its TaskView.
        view.latest_artifacts = self.publications.list_refs(self._context(view))
        view.preview_reports = attachment_refs(self.publications, self._context(view))
        return view

    def attach_preview(
        self, request_id: str, evidence_root: Path, selection: PreviewSelection
    ) -> ArtifactRef:
        with self._worker():
            view = self.get(request_id)
            if view.state not in {"COMPLETED", "BLOCKED_ENVIRONMENT"} or view.cancel_requested:
                raise PortError(
                    "PREVIEW_LINK_NOT_ALLOWED",
                    "A completed or environment-blocked task is required",
                )
            # Refuse nonexistent or symlinked evidence contexts instead of creating them.
            context_path = (
                evidence_root / selection.evidence_task_id / selection.evidence_request_id
            )
            if (
                any(p.is_symlink() for p in (evidence_root, context_path.parent, context_path))
                or not context_path.is_dir()
            ):
                raise PortError("PREVIEW_EVIDENCE_INVALID", "Existing evidence context required")
            with self._db() as db:
                row = db.execute(
                    "SELECT body FROM tasks WHERE request_id=?", (request_id,)
                ).fetchone()
                command = SubmitCommand.model_validate_json(row[0])
            if command.display_targets is None:
                raise PortError("PREVIEW_LINK_NOT_ALLOWED", "Task has no explicit display targets")
            ctx = self._context(view)
            source_ref = min(
                (r for r in view.latest_artifacts if r.kind == "source_manifest"),
                key=lambda r: r.revision,
                default=None,
            )
            card_ref = min(
                (r for r in view.latest_artifacts if r.kind == "card_spec"),
                key=lambda r: r.revision,
                default=None,
            )
            if source_ref is None or card_ref is None:
                raise PortError("PREVIEW_LINK_NOT_ALLOWED", "Original source and input required")
            raw_manifest = self.publications.files.read_verified(ctx, source_ref)
            manifest = SourceManifest.model_validate_json(raw_manifest)
            source = RequestArtifacts(evidence_root)
            try:
                return attach_preview(
                    self.publications,
                    ctx,
                    source,
                    source.context(selection.evidence_task_id, selection.evidence_request_id),
                    selection,
                    WorkspaceSnapshot(
                        self.root / "requests" / request_id / "flow/source", manifest
                    ),
                    self.publications.files.read_verified(ctx, card_ref),
                    source_ref,
                    card_ref,
                    command.display_targets,
                )
            except ValueError as exc:
                raise PortError(
                    "PREVIEW_EVIDENCE_INVALID", "Preview evidence does not match task"
                ) from exc

    def preview_reports(self, request_id: str) -> list[TaskPreviewAttachment]:
        view = self.get(request_id)
        try:
            return [
                read_attachment(self.publications, self._context(view), ref)
                for ref in view.preview_reports
            ]
        except ValueError as exc:
            raise PortError(
                "PREVIEW_EVIDENCE_INVALID", "Preview evidence failed verification"
            ) from exc

    def events(self, request_id: str, after: int = 0, limit: int = 100) -> EventPage:
        view = self.get(request_id)
        return self.publications.event_page(self._context(view), after, limit)

    def read_artifact(self, request_id: str, artifact_id: str, revision: int = 1) -> bytes:
        view = self.get(request_id)
        if artifact_id == "hap" and view.state != "COMPLETED":
            raise PortError("ARTIFACT_NOT_DELIVERABLE", "HAP requires completed delivery")
        return self.publications.read(self._context(view), artifact_id, revision)

    def add_feedback(self, request_id: str, draft: FeedbackDraft) -> ArtifactRef:
        """Publish immutable feedback; it never changes task state or verdicts.

        A per-request feedback lock keeps the "same draft = same record" rule
        true under concurrent writers; the artifact store alone cannot dedupe
        because each record carries its own creation time.
        """
        # Refuse a baseless request before creating any lock directory, so a
        # rejected attempt cannot block a later first advance with OUTPUT_EXISTS.
        if not self.get(request_id).latest_artifacts:
            raise PortError(
                "FEEDBACK_WITHOUT_BASELINE",
                "Feedback requires at least one accepted artifact of this request",
            )
        with self._feedback_lock(request_id):
            view = self.get(request_id)
            if not view.latest_artifacts:
                raise PortError(
                    "FEEDBACK_WITHOUT_BASELINE",
                    "Feedback requires at least one accepted artifact of this request",
                )
            for ref in draft.artifact_refs:
                if ref not in view.latest_artifacts:
                    raise PortError(
                        "FEEDBACK_UNKNOWN_ANCHOR",
                        "Feedback anchor is not an accepted artifact of this request",
                    )
            if draft.size is not None or draft.node_ids:
                draft = self._bind_feedback_layout(view, draft)
            identity = hashlib.sha256(
                json.dumps(
                    {
                        "taskId": view.task_id,
                        "requestId": view.request_id,
                        "draft": draft.model_dump(mode="json", by_alias=True),
                    },
                    ensure_ascii=False,
                    sort_keys=True,
                ).encode()
            ).hexdigest()[:24]
            feedback = CardFeedback(
                feedback_id="fb_" + identity,
                task_id=view.task_id,
                request_id=view.request_id,
                created_at=_now().replace("+00:00", "Z"),
                **draft.model_dump(),
            )
            for ref in view.latest_artifacts:
                if ref.kind != "feedback":
                    continue
                existing = CardFeedback.model_validate_json(self._payload(view, ref))
                if existing.feedback_id == feedback.feedback_id:
                    return ref
            content = (
                json.dumps(
                    feedback.model_dump(mode="json", by_alias=True, exclude_none=True),
                    ensure_ascii=False,
                    sort_keys=True,
                    indent=2,
                )
                + "\n"
            ).encode("utf-8")
            return self.publications.publish(self._context(view), "feedback", content)

    def _bind_feedback_layout(self, view: TaskView, draft: FeedbackDraft) -> FeedbackDraft:
        explicit = [ref for ref in draft.artifact_refs if ref.kind == "layout_spec"]
        if explicit and any(ref != explicit[0] for ref in explicit[1:]):
            raise PortError(
                "FEEDBACK_AMBIGUOUS_LAYOUT", "Feedback can target only one layout revision"
            )
        layout_ref = (
            explicit[0] if explicit else _latest_by_kind(view.latest_artifacts).get("layout_spec")
        )
        if layout_ref is None:
            raise PortError("FEEDBACK_LAYOUT_MISSING", "This version has no accepted layout")

        layout = LayoutSpec.model_validate_json(self._payload(view, layout_ref))
        variants = [v for v in layout.variants if draft.size is None or v.size == draft.size]
        if not variants:
            raise PortError(
                "FEEDBACK_SIZE_NOT_IN_LAYOUT", "The accepted layout does not contain this size"
            )
        node_ids = set(draft.node_ids)
        variant = next((v for v in variants if _contains_nodes(v.root, node_ids)), None)
        if variant is None:
            raise PortError(
                "FEEDBACK_NODE_NOT_IN_LAYOUT",
                "All feedback node IDs must belong to the same targeted layout size",
            )

        refs = draft.artifact_refs
        if not explicit:
            refs = [*refs, layout_ref]
        return FeedbackDraft.model_validate(
            draft.model_dump() | {"size": variant.size, "artifact_refs": refs}
        )

    def feedback(self, request_id: str) -> list[CardFeedback]:
        view = self.get(request_id)
        refs = sorted(
            (ref for ref in view.latest_artifacts if ref.kind == "feedback"),
            key=lambda ref: ref.revision,
        )
        return [CardFeedback.model_validate_json(self._payload(view, ref)) for ref in refs]

    def _publish(
        self,
        view: TaskView,
        flow: Path,
        kind: ArtifactKind,
        content: bytes,
    ) -> ArtifactRef:
        if self.get(view.request_id).cancel_requested:
            raise PortError("CANCELLED", "Task cancellation requested")
        context = self._context(view)
        ref = self.publications.publish(context, kind, content)
        if kind == "source_manifest":
            manifest = parse_contract("source-manifest", content)
            assert isinstance(manifest, SourceManifest)
            archive = archive_source(WorkspaceSnapshot(flow / "source", manifest))
            self.publications.publish(context, "source_archive", archive)
        return ref

    def history(self, request_id: str) -> list[TaskView]:
        with self._db() as db:
            self._get(db, request_id)
            return [
                TaskView.model_validate_json(row[0])
                for row in db.execute(
                    "SELECT view FROM history WHERE request_id=? ORDER BY sequence", (request_id,)
                )
            ]

    def lineage(self, request_id: str) -> VersionChain:
        """Walk modify/retry parents from the requested version back to its root."""
        nodes: list[VersionNode] = []
        seen: set[str] = set()
        current = request_id
        while True:
            try:
                view = self.get(current)
            except PortError as exc:
                raise PortError(
                    "VERSION_CHAIN_BROKEN", "A parent version is missing from this task root"
                ) from exc
            if view.modify_of_request_id is not None:
                parent: str | None = view.modify_of_request_id
                relation: VersionRelation = "modify"
            elif view.retry_of_request_id is not None:
                parent = view.retry_of_request_id
                relation = "retry"
            else:
                parent, relation = None, "root"
            nodes.append(
                VersionNode(
                    request_id=view.request_id,
                    task_id=view.task_id,
                    version=view.version,
                    relation=relation,
                    state=view.state,
                    updated_at=view.updated_at,
                    modify_of_request_id=view.modify_of_request_id,
                    retry_of_request_id=view.retry_of_request_id,
                    artifacts=view.latest_artifacts,
                )
            )
            if parent is None:
                break
            if parent in seen:
                raise PortError("VERSION_CHAIN_CYCLE", "Version chain is cyclic")
            if len(nodes) >= MAX_VERSION_NODES:
                raise PortError("VERSION_CHAIN_TOO_DEEP", "Version chain is too deep")
            seen.add(current)
            current = parent
        nodes.reverse()
        return VersionChain(request_id=request_id, nodes=nodes)

    def compare_versions(self, left_request_id: str, right_request_id: str) -> VersionComparison:
        """Compare accepted payloads of two versions; never re-runs a workflow."""
        left, right = self.get(left_request_id), self.get(right_request_id)
        left_refs, right_refs = (
            _latest_by_kind(left.latest_artifacts),
            _latest_by_kind(right.latest_artifacts),
        )
        differences: list[ArtifactDifference] = []
        truncated = False
        for kind in sorted(set(left_refs) | set(right_refs)):
            before, after = left_refs.get(kind), right_refs.get(kind)
            if before is None:
                assert after is not None
                differences.append(ArtifactDifference(kind=kind, status="only_right", right=after))
                continue
            if after is None:
                differences.append(ArtifactDifference(kind=kind, status="only_left", left=before))
                continue
            if before.sha256 == after.sha256:
                differences.append(
                    ArtifactDifference(kind=kind, status="same", left=before, right=after)
                )
                continue
            changes: list[str] = []
            if kind in _COMPARABLE_JSON_KINDS:
                try:
                    changes, local_truncated = diff_json(
                        parse_json(self._payload(left, before)),
                        parse_json(self._payload(right, after)),
                    )
                except (PortError, ValueError):
                    # Hash changed but payloads are unreadable: report the change only.
                    changes = []
                else:
                    truncated = truncated or local_truncated
            differences.append(
                ArtifactDifference(
                    kind=kind, status="changed", left=before, right=after, changes=changes
                )
            )
        return VersionComparison(
            left_request_id=left.request_id,
            right_request_id=right.request_id,
            left_state=left.state,
            right_state=right.state,
            truncated=truncated,
            artifacts=differences,
        )

    def _payload(self, view: TaskView, ref: ArtifactRef) -> bytes:
        # Compare reads accepted payloads directly so `hap` keeps its own delivery gate.
        return self.publications.files.read_verified(self._context(view), ref)

    def cancel(self, request_id: str, reason: str) -> TaskView:
        if not reason.strip() or len(reason) > 4096:
            raise PortError("INVALID_CANCEL_REASON", "Cancellation reason must be nonblank")
        with self._db() as db:
            view = self._get(db, request_id)
            if view.state in ("COMPLETED", "FAILED", "CANCELLED"):
                return self._project_artifacts(view)
            view.cancel_requested = True
            # A running request is terminal only after its cleanup has finished.
            if view.state in ("RECEIVED", "WAITING_INPUT", "BLOCKED_ENVIRONMENT"):
                view.state, view.error_code = "CANCELLED", "CANCELLED"
            self._save(db, view)
            return view

    def recover_interrupted(self, request_id: str) -> TaskView:
        """Explicitly mark an abandoned claim; never automatically repeat work."""
        with self._worker(), self._db() as db:
            view = self._get(db, request_id)
            if view.state in _PHASES.values():
                view.state, view.error_code = "BLOCKED_ENVIRONMENT", "INTERRUPTED_REVIEW_REQUIRED"
                self._save(db, view)
            return self._project_artifacts(view)

    def _phase(self, request_id: str, phase: str) -> None:
        with self._db() as db:
            view = self._get(db, request_id)
            if view.cancel_requested:
                raise PortError("CANCELLED", "Task cancellation requested")
            expected = {
                "requirements": "SPECIFYING",
                "layout": "SPECIFYING",
                "codegen": "PLANNING",
                "validation": "GENERATING",
            }
            if view.state != expected.get(phase):
                raise PortError("INVALID_TASK_TRANSITION", "Unexpected task phase")
            view.state, view.stage = _PHASES[phase], cast(Stage, phase)
            self._save(db, view)

    async def advance(self, request_id: str) -> TaskView:
        # A committed claim survives process death. Calling advance twice is a
        # read, never a second paid execution, even for blocked/clarifying tasks.
        with self._worker():
            with self._db() as db:
                view = self._get(db, request_id)
                row = db.execute(
                    "SELECT body,profile,claimed FROM tasks WHERE request_id=?", (request_id,)
                ).fetchone()
                if row[2] or view.state != "RECEIVED":
                    return self._project_artifacts(view)
                db.execute("UPDATE tasks SET claimed=1 WHERE request_id=?", (request_id,))
                view.state, view.stage = "SPECIFYING", "requirements"
                self._save(db, view)
                command = SubmitCommand.model_validate_json(row[0])
                profile = bytes(row[1])
            try:
                run = self.root / "requests" / request_id
                if run.exists() or run.is_symlink():
                    raise PortError("OUTPUT_EXISTS", "Task output already exists")
                run.mkdir()
                profile_path = run / "input-profile.json"
                profile_path.write_bytes(profile)
                deadline = asyncio.get_running_loop().time() + command.max_active_seconds
                async with asyncio.timeout_at(deadline):
                    client = _BudgetedClient(self, request_id, self.client_factory())
                    result = await run_model_flow(
                        command.description,
                        profile_path,
                        self.template,
                        self.template_manifest,
                        run / "flow",
                        client,
                        self.config,
                        display_targets=command.display_targets,
                        requested_sizes=tuple(command.sizes),
                        retry_invalid_output=command.max_model_calls >= 3,
                        cancellation=_Cancellation(self, request_id),
                        on_stage=lambda phase: self._phase(request_id, phase),
                        on_artifact=lambda kind, data: self._publish(
                            view, run / "flow", kind, data
                        ),
                        external_data=(
                            normalize_external(command.external_input)
                            if command.external_input is not None
                            else None
                        ),
                    )
                if asyncio.get_running_loop().time() >= deadline:
                    raise TimeoutError
                return self._finish(request_id, result, run / "flow")
            except asyncio.CancelledError:
                self._stop(request_id, "CANCELLED", "WORKER_CANCELLED")
                raise
            except TimeoutError:
                return self._stop(request_id, "BLOCKED_ENVIRONMENT", "TASK_DEADLINE_EXCEEDED")
            except PortError as exc:
                return self._stop(request_id, "BLOCKED_ENVIRONMENT", exc.code)
            except Exception:
                # Retain the claim and hide possible credentials from arbitrary
                # adapter exception strings. Inspection is required before retry.
                return self._stop(request_id, "FAILED", "TASK_INTERNAL_ERROR")

    def _stop(self, request_id: str, state: TaskState, code: str) -> TaskView:
        with self._db() as db:
            view = self._get(db, request_id)
            view.state = "CANCELLED" if view.cancel_requested else state
            view.error_code = "CANCELLED" if view.cancel_requested else code
            self._save(db, view)
            return view

    def _finish(self, request_id: str, result: FlowResult, flow: Path) -> TaskView:
        if result.status == "PASS":
            # Only the trusted real runner can satisfy source_build delivery.
            report = BuildObservation.model_validate_json(
                (flow / "build/build-report.json").read_bytes()
            )
            manifest_bytes = (flow / "source-manifest.json").read_bytes()
            manifest = parse_contract("source-manifest", manifest_bytes)
            assert isinstance(manifest, SourceManifest)
            verify_snapshot(WorkspaceSnapshot(flow / "source", manifest))
            if (
                report.execution_kind != "tool"
                or not report.compiler_executed
                or report.exit_code != 0
                or report.status != "PASS"
                or result.build_status != "PASS"
                or report.source_manifest_sha256 != hashlib.sha256(manifest_bytes).hexdigest()
                or report.workspace != flow / "build/workspace"
                or report.log_path != flow / "build/build.log"
                or report.log_sha256 != hashlib.sha256(report.log_path.read_bytes()).hexdigest()
                or report.hap_path is None
                or report.hap_sha256 is None
                or not report.hap_path.is_relative_to(report.workspace)
                or hashlib.sha256(report.hap_path.read_bytes()).hexdigest() != report.hap_sha256
            ):
                raise PortError("BUILD_EVIDENCE_INVALID", "Real build evidence required")
            self._publish(self.get(request_id), flow, "hap", report.hap_path.read_bytes())
        evidence: dict[str, object] = {
            "schemaVersion": "0.1.0",
            "kind": "execution_evidence",
            "flow": result.model_dump(mode="json", by_alias=True),
        }
        if (flow / "build/build-report.json").is_file():
            evidence["buildObservation"] = json.loads(
                (flow / "build/build-report.json").read_bytes()
            )
            evidence["buildLog"] = (flow / "build/build.log").read_text(errors="replace")
        if not self.get(request_id).cancel_requested:
            self._publish(
                self.get(request_id),
                flow,
                "raw_log",
                (json.dumps(evidence, ensure_ascii=False, indent=2) + "\n").encode(),
            )
        with self._db() as db:
            view = self._get(db, request_id)
            if view.cancel_requested:
                view.state, view.error_code = "CANCELLED", "CANCELLED"
            elif result.status == "PASS":
                view.state, view.stage = "PREVIEWING", "delivery"
                self._save(db, view)
                view.state = "COMPLETED"
            else:
                states: dict[str, TaskState] = {
                    "GENERATED": "BLOCKED_ENVIRONMENT",
                    "BLOCKED": "BLOCKED_ENVIRONMENT",
                    "WAITING_INPUT": "WAITING_INPUT",
                    "FAIL": "FAILED",
                }
                view.state = states[result.status]
                view.error_code = (
                    "TOOLCHAIN_NOT_CONFIGURED"
                    if result.status == "GENERATED"
                    else result.error_code
                )
            view.pending_questions = result.questions
            view.checks[0] = TaskCheck(
                check_id="build",
                status=result.build_status,
                summary="Real build passed"
                if result.build_status == "PASS"
                else result.build_status,
            )
            self._save(db, view)
            return view
