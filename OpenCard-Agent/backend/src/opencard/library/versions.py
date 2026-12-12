"""Account-scoped history and feedback for indexed deliveries."""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from opencard.contracts import LayoutSpec
from opencard.contracts.base import Size
from opencard.contracts.feedback import FeedbackCategory, FeedbackDraft
from opencard.contracts.tasks import TaskView

from .evidence import read_ref
from .service import LibraryService
from .types import METADATA_LIMIT, LibraryError, Work


class Report(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    size: Size
    category: FeedbackCategory
    description: str = Field(min_length=1, max_length=2000)


def history(library: LibraryService, work_id: str, before: int | None) -> dict[str, Any]:
    work = library.get(work_id)
    root = library.tasks.lineage(work.request_id).nodes[0].request_id
    # Include sibling branches and pending attempts. Never infer identity from
    # the version number: two edits of the same parent have the same number.
    with library._db() as db:
        rows = db.execute(
            """
            WITH RECURSIVE family(id) AS (
                SELECT ?
                UNION
                SELECT t.request_id FROM tasks t JOIN family f
                ON coalesce(json_extract(t.view,'$.modifyOfRequestId'),
                            json_extract(t.view,'$.retryOfRequestId'))=f.id
            )
            SELECT t.rowid,t.view,w.work_id,i.original_description
            FROM family f JOIN tasks t ON t.request_id=f.id
            LEFT JOIN library_works w ON w.request_id=f.id
            LEFT JOIN request_inputs i ON i.request_id=f.id
            WHERE (? IS NULL OR t.rowid < ?) ORDER BY t.rowid DESC LIMIT 21
        """,
            (root, before, before),
        ).fetchall()
    items = []
    for _, raw, indexed, description in rows[:20]:
        view = TaskView.model_validate_json(raw)
        items.append(
            {
                "workId": indexed,
                "requestId": view.request_id,
                "version": view.version,
                "parent": view.modify_of_request_id or view.retry_of_request_id,
                "state": view.state,
                "updatedAt": view.updated_at,
                "description": (description or "")[:160],
            }
        )
    return {
        "items": items,
        "current": work.request_id,
        "next": rows[19][0] if len(rows) > 20 else None,
    }


def _layouts(library: LibraryService, work: Work) -> dict[str, Any]:
    raw = read_ref(
        library.tasks.publications, library.context(work), work.refs["layout_spec"], METADATA_LIMIT
    )
    return {v.size: v.root for v in LayoutSpec.model_validate_json(raw).variants}


def compare(library: LibraryService, work_id: str, other_id: str) -> dict[str, Any]:
    a, b = library.get(work_id), library.get(other_id)
    if (
        library.tasks.lineage(a.request_id).nodes[0].request_id
        != library.tasks.lineage(b.request_id).nodes[0].request_id
    ):
        raise LibraryError("WORK_NOT_FOUND", 404)
    left, right = _layouts(library, a), _layouts(library, b)
    return {
        "before": a.description,
        "after": b.description,
        "layoutChanges": sorted(
            k for k in left.keys() | right.keys() if left.get(k) != right.get(k)
        ),
        "sourceChanged": a.refs["source_archive"].sha256 != b.refs["source_archive"].sha256,
    }


def report(library: LibraryService, work_id: str, data: Report) -> dict[str, Any]:
    work = library.get(work_id)
    draft = FeedbackDraft(
        category=data.category,
        size=data.size,
        description=data.description.strip(),
        artifact_refs=[work.refs["layout_spec"]],
    )
    ref = library.tasks.add_feedback(work.request_id, draft)
    return {"requestId": work.request_id, "revision": ref.revision, "size": data.size}


def reports(library: LibraryService, work_id: str) -> dict[str, Any]:
    work = library.get(work_id)
    records = library.tasks.feedback(work.request_id)
    return {
        "items": [
            {"description": r.description, "size": r.size, "category": r.category}
            for r in reversed(records[-10:])
        ],
        "total": len(records),
    }
