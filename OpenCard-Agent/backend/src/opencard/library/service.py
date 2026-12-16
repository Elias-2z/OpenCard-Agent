"""Recoverable, user-local indexes. No model calls, builds or archive copies."""

import base64
import hashlib
import re
import sqlite3
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any, Literal
from uuid import uuid4

from pydantic import Field

from opencard.auth.storage import transaction
from opencard.contracts.base import Contract
from opencard.contracts.display import DisplayTargets
from opencard.contracts.internal import PortError, RuntimeContext
from opencard.contracts.io import parse_json
from opencard.contracts.tasks import SubmitCommand, TaskView
from opencard.mobile_preview import READING_HINT
from opencard.orchestration.service import LocalTaskService

from .evidence import read_ref, validate_delivery
from .types import ZIP_LIMIT, LibraryError, Work


class Cursor(Contract):
    version: Literal[1] = 1
    owner: str
    query_hash: str
    anchor: int = Field(ge=0)
    before_time: str
    before_id: str


class LibraryService:
    def __init__(self, tasks: LocalTaskService, owner: str, clock: Callable[[], float] = time.time):
        self.tasks, self.owner, self.clock = tasks, owner, clock
        self.path = tasks.root / "tasks.sqlite3"
        with self._db() as db:
            db.execute("CREATE TABLE IF NOT EXISTS library_meta (version INTEGER NOT NULL)")
            row = db.execute("SELECT version FROM library_meta").fetchone()
            if row and row[0] != 1:
                raise LibraryError("LIBRARY_UNAVAILABLE", 503)
            if not row:
                db.execute("INSERT INTO library_meta VALUES (1)")
            db.execute("""CREATE TABLE IF NOT EXISTS library_works (
                seq INTEGER PRIMARY KEY AUTOINCREMENT, work_id TEXT NOT NULL UNIQUE,
                request_id TEXT NOT NULL UNIQUE REFERENCES tasks(request_id),
                title_search TEXT NOT NULL, description_search TEXT NOT NULL,
                completed_at TEXT NOT NULL, data TEXT NOT NULL)""")
            db.execute(
                "CREATE INDEX IF NOT EXISTS library_sort ON library_works(completed_at,work_id)"
            )
            db.execute("""CREATE TABLE IF NOT EXISTS library_index_issues (
                request_id TEXT PRIMARY KEY REFERENCES tasks(request_id), code TEXT NOT NULL,
                retry_at REAL NOT NULL, attempts INTEGER NOT NULL, checked_at REAL NOT NULL)""")

    @contextmanager
    def _db(self) -> Iterator[sqlite3.Connection]:
        try:
            with transaction(self.path) as db:
                yield db
        except (sqlite3.Error, OSError):
            raise LibraryError("LIBRARY_UNAVAILABLE", 503) from None

    def context(self, work: Work) -> RuntimeContext:
        view = self.tasks.get(work.request_id)
        return self.tasks.publications.context(view.task_id, view.request_id, view.input_revision)

    def preview_targets(self, work: Work) -> DisplayTargets | None:
        """Read the original frozen targets; never infer them from grid names."""
        with self._db() as db:
            row = db.execute(
                "SELECT body FROM tasks WHERE request_id=?", (work.request_id,)
            ).fetchone()
        if row is None:
            return None
        return SubmitCommand.model_validate_json(row[0]).display_targets

    @staticmethod
    def _decode(raw: str) -> Work:
        try:
            return Work.model_validate_json(raw)
        except ValueError:
            raise LibraryError("LIBRARY_UNAVAILABLE", 503) from None

    def get(self, work_id: str) -> Work:
        if not re.fullmatch(r"wrk_[0-9a-f]{32}", work_id):
            raise LibraryError("WORK_NOT_FOUND", 404)
        with self._db() as db:
            row = db.execute(
                "SELECT data FROM library_works WHERE work_id=?", (work_id,)
            ).fetchone()
        if row is None:
            raise LibraryError("WORK_NOT_FOUND", 404)
        return self._decode(row[0])

    def index(self, request_id: str) -> Work | None:
        with self._db() as db:
            old = db.execute(
                "SELECT data FROM library_works WHERE request_id=?", (request_id,)
            ).fetchone()
        if old:
            return self._decode(old[0])
        view = self.tasks.get(request_id)
        if view.state != "COMPLETED":
            return None
        if not any(c.check_id == "build" and c.status == "PASS" for c in view.checks):
            raise LibraryError("BUILD_EVIDENCE_INVALID")
        ctx = self.tasks.publications.context(view.task_id, request_id, view.input_revision)
        card, refs = validate_delivery(self.tasks.publications, ctx)
        with self._db() as db:
            original = db.execute(
                "SELECT original_description FROM request_inputs WHERE request_id=?", (request_id,)
            ).fetchone()
            body = db.execute("SELECT body FROM tasks WHERE request_id=?", (request_id,)).fetchone()
            history = db.execute(
                "SELECT view FROM history WHERE request_id=? ORDER BY sequence", (request_id,)
            ).fetchall()
            versions = (TaskView.model_validate_json(r[0]) for r in history)
            completed = next(
                (v.updated_at for v in versions if v.state == "COMPLETED"), view.updated_at
            )
            stamp = datetime.fromisoformat(completed)
            if stamp.tzinfo is None:
                raise LibraryError("BUILD_EVIDENCE_INVALID")
            description: str | None = None
            source: Literal["CAPTURED", "LEGACY_NORMALIZED", "UNAVAILABLE"] = "UNAVAILABLE"
            if original:
                description, source = original[0], "CAPTURED"
            else:
                command = SubmitCommand.model_validate_json(body[0])
                if command.description.endswith(READING_HINT):
                    description = command.description[: -len(READING_HINT)]
                    source = "LEGACY_NORMALIZED"
            work = Work(
                work_id="wrk_" + uuid4().hex,
                request_id=request_id,
                title=card.title.strip() or "未命名作品",
                description=description,
                description_source=source,
                created_at=stamp.astimezone(UTC).isoformat(timespec="microseconds"),
                sizes=card.sizes,
                refs=refs,
            )
            db.execute(
                "INSERT INTO library_works(work_id,request_id,title_search,description_search,"
                "completed_at,data) VALUES (?,?,?,?,?,?) ON CONFLICT(request_id) DO NOTHING",
                (
                    work.work_id,
                    request_id,
                    work.title.casefold(),
                    (description or "").casefold(),
                    work.created_at,
                    work.model_dump_json(by_alias=True),
                ),
            )
            db.execute("DELETE FROM library_index_issues WHERE request_id=?", (request_id,))
            saved = db.execute(
                "SELECT data FROM library_works WHERE request_id=?", (request_id,)
            ).fetchone()
        return self._decode(saved[0])

    def try_index(self, request_id: str) -> None:
        with self._db() as db:
            issue = db.execute(
                "SELECT retry_at FROM library_index_issues WHERE request_id=?", (request_id,)
            ).fetchone()
        if issue and issue[0] > self.clock():
            return
        try:
            self.index(request_id)
        except (LibraryError, PortError, ValueError, OSError) as exc:
            code = (
                exc.code if isinstance(exc, (LibraryError, PortError)) else "BUILD_EVIDENCE_INVALID"
            )
            with self._db() as db:
                previous = db.execute(
                    "SELECT attempts FROM library_index_issues WHERE request_id=?", (request_id,)
                ).fetchone()
                attempts = int(previous[0]) + 1 if previous else 1
                now = self.clock()
                delay = min(3600, 30 * 2 ** min(attempts - 1, 7))
                db.execute(
                    "INSERT INTO library_index_issues VALUES (?,?,?,?,?) ON CONFLICT(request_id) "
                    "DO UPDATE SET code=excluded.code,retry_at=excluded.retry_at,"
                    "attempts=excluded.attempts,checked_at=excluded.checked_at",
                    (request_id, code, now + delay, attempts, now),
                )

    def reconcile(self) -> dict[str, object]:
        with self._db() as db:
            candidates = db.execute(
                "SELECT t.request_id FROM tasks t LEFT JOIN library_works w "
                "ON w.request_id=t.request_id LEFT JOIN library_index_issues e "
                "ON e.request_id=t.request_id WHERE json_extract(t.view,'$.state')='COMPLETED' "
                "AND w.request_id IS NULL AND (e.retry_at IS NULL OR e.retry_at<=?) "
                "ORDER BY t.rowid DESC LIMIT 100",
                (self.clock(),),
            ).fetchall()
        for row in candidates:
            self.try_index(row[0])
        with self._db() as db:
            pending, errors = db.execute(
                "SELECT COUNT(*),COUNT(e.request_id) FROM tasks t LEFT JOIN library_works w "
                "ON w.request_id=t.request_id LEFT JOIN library_index_issues e "
                "ON e.request_id=t.request_id WHERE json_extract(t.view,'$.state')='COMPLETED' "
                "AND w.request_id IS NULL"
            ).fetchone()
        return {
            "state": "ERROR" if errors else ("SYNCING" if pending else "READY"),
            "pending": pending,
            "errors": errors,
        }

    def page(
        self, query: str = "", limit: int = 20, cursor: str | None = None
    ) -> dict[str, object]:
        query = query.strip()
        if len(query) > 100 or not 1 <= limit <= 50:
            raise LibraryError("INVALID_INPUT", 422)
        digest = hashlib.sha256(query.casefold().encode()).hexdigest()
        decoded: Cursor | None = None
        if cursor is not None:
            try:
                if len(cursor) > 2048:
                    raise ValueError
                raw = base64.b64decode(
                    cursor + "=" * (-len(cursor) % 4), altchars=b"-_", validate=True
                )
                parse_json(raw)
                decoded = Cursor.model_validate_json(raw)
                if decoded.owner != self.owner or decoded.query_hash != digest:
                    raise ValueError
            except (ValueError, UnicodeError):
                raise LibraryError("INVALID_INPUT", 422) from None
        sync = self.reconcile()
        with self._db() as db:
            maximum = int(
                db.execute("SELECT COALESCE(MAX(seq),0) FROM library_works").fetchone()[0]
            )
            anchor = decoded.anchor if decoded else maximum
            if anchor > maximum:
                raise LibraryError("INVALID_INPUT", 422)
            sql = "SELECT data FROM library_works WHERE seq<=? AND "
            sql += "(instr(title_search,?)>0 OR instr(description_search,?)>0)"
            args: list[Any] = [anchor, query.casefold(), query.casefold()]
            if decoded:
                sql += " AND (completed_at<? OR (completed_at=? AND work_id<?))"
                args.extend([decoded.before_time, decoded.before_time, decoded.before_id])
            sql += " ORDER BY completed_at DESC,work_id DESC LIMIT ?"
            rows = db.execute(sql, [*args, limit + 1]).fetchall()
        works = [self._decode(r[0]) for r in rows[:limit]]
        following: str | None = None
        if len(rows) > limit:
            last = works[-1]
            value = Cursor(
                owner=self.owner,
                query_hash=digest,
                anchor=anchor,
                before_time=last.created_at,
                before_id=last.work_id,
            )
            following = (
                base64.urlsafe_b64encode(value.model_dump_json().encode()).decode().rstrip("=")
            )
        items = []
        for work in works:
            data = work.public()
            data.pop("description")
            data["title"] = work.title[:80]
            data["descriptionSummary"] = (work.description or "")[:100]
            data["previewKind"] = "UNKNOWN"
            items.append(data)
        return {
            "items": items,
            "nextCursor": following,
            "syncStatus": sync,
            "hasNewWorks": maximum > anchor,
        }

    def source(self, work: Work, kind: str = "source_archive") -> bytes:
        if kind not in {"source_archive", "hap"}:
            raise ValueError("Unsupported download kind")
        try:
            return read_ref(self.tasks.publications, self.context(work), work.refs[kind], ZIP_LIMIT)
        except PortError as exc:
            raise LibraryError(
                "RESOURCE_TOO_LARGE"
                if exc.code == "ARTIFACT_TOO_LARGE"
                else "WORK_RESOURCE_UNAVAILABLE",
                413 if exc.code == "ARTIFACT_TOO_LARGE" else 409,
            ) from None
        except (OSError, KeyError, ValueError):
            raise LibraryError("WORK_RESOURCE_UNAVAILABLE") from None

    def detail(self, work: Work) -> dict[str, object]:
        data = work.public()
        try:
            raw = self.source(work)
            bundle: dict[str, object] = {
                "status": "AVAILABLE",
                "bytes": len(raw),
                "sha256": work.refs["source_archive"].sha256,
            }
        except LibraryError as exc:
            bundle = {"status": "UNAVAILABLE", "code": exc.code}
        data["sourceBundle"] = bundle
        try:
            hap = self.source(work, "hap")
            data["hapBundle"] = {
                "status": "AVAILABLE",
                "bytes": len(hap),
                "sha256": work.refs["hap"].sha256,
            }
        except LibraryError as exc:
            data["hapBundle"] = {"status": "UNAVAILABLE", "code": exc.code}
        return data
