"""Bounded App data projections of hash-bound generation presentation decisions.

These are not SDK screenshots or a dynamic ArkTS runtime. No model is called and
no presentation is selected a second time from the natural-language input.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from opencard.contracts import CardSpec, LayoutSpec
from opencard.contracts.base import Size
from opencard.contracts.display import DisplayTargets
from opencard.contracts.internal import PortError
from opencard.contracts.io import parse_json
from opencard.contracts.layout import Column, LiteralText, Node, Row, Text, Variant
from opencard.generation.entries import entry_list, entry_list_fits
from opencard.generation.metric import displayed_metric_parts
from opencard.generation.reading_arkts import activity_progress_face

from .evidence import read_ref
from .service import LibraryService
from .types import METADATA_LIMIT, Work


class MobileRow(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: str = Field(max_length=80)
    value: str = Field(max_length=160)
    detail: str = Field(default="", max_length=160)


class MobileFace(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: Literal[1] = 1
    size: Size
    kind: Literal["metric", "entries", "progress"]
    title: str = Field(min_length=1, max_length=80)
    headline: str = Field(default="", max_length=160)
    unit: str = Field(default="", max_length=16)
    subtitle: str = Field(default="", max_length=160)
    rows: list[MobileRow] = Field(default_factory=list, max_length=6)
    progress: int | None = None
    total: int | None = None
    feature: bool = False


def _texts(root: Node) -> list[Text] | None:
    # The final layout, rather than all sample fields, defines each size's content.
    pending, result, count = [root], [], 0
    while pending:
        node = pending.pop()
        count += 1
        if count > 100 or node.action_id:
            return None
        if isinstance(node, Text):
            result.append(node)
        elif isinstance(node, (Row, Column)):
            pending.extend(reversed(node.children))
        else:
            return None
    return result


def _metric(card: CardSpec, variant: Variant, field: str) -> MobileFace | None:
    raw = card.data.sample.get(field)
    parts = displayed_metric_parts(raw) if isinstance(raw, str) else None
    texts = _texts(variant.root)
    if parts is None or texts is None:
        return None
    titles = [node.value.literal for node in texts if isinstance(node.value, LiteralText)]
    title = titles[0] if titles else card.title
    rows = []
    fields = {item.id: item for item in card.data.fields}
    found = False
    skipped_title = False
    for node in texts:
        if isinstance(node.value, LiteralText):
            if not skipped_title and node.value.literal == title:
                skipped_title = True
            elif node.value.literal:
                rows.append(MobileRow(label="", value=node.value.literal))
        else:
            if node.value.format != "plain" or node.value.field not in fields:
                return None
            if node.value.field == field:
                found = True
                continue
            value = card.data.sample.get(node.value.field)
            if not isinstance(value, str):
                return None
            rows.append(MobileRow(label=fields[node.value.field].label, value=value))
    # Never truncate extra required rows to make a projection fit.
    if not found or len(rows) > {"2x2": 1, "2x4": 3, "4x4": 6}[variant.size]:
        return None
    return MobileFace(
        size=variant.size, kind="metric", title=title, headline=parts[0], unit=parts[1], rows=rows
    )


def project(
    card: CardSpec,
    layout: LayoutSpec,
    targets: DisplayTargets,
    size: Size,
    mode: str,
    metric_field: str = "",
) -> MobileFace | None:
    if card.actions:
        return None
    variant = next((item for item in layout.variants if item.size == size), None)
    if variant is None or size not in targets.sizes:
        return None
    if mode == "metric":
        return _metric(card, variant, metric_field)
    if mode == "entry_list":
        plan = entry_list(card, variant)
        if plan is None or not entry_list_fits(plan, size, targets) or len(plan.rows) > 6:
            return None
        return MobileFace(
            size=size,
            kind="entries",
            title=plan.title,
            subtitle=plan.summary,
            feature=size == "2x2" and len(plan.rows) == 1 or size == "4x4" and plan.feature_first,
            rows=[
                MobileRow(label=row.name, value=row.value, detail=row.detail) for row in plan.rows
            ],
        )
    if mode == "native_activity_progress":
        face = activity_progress_face(card, variant, targets)
        if face is None:
            return None
        return MobileFace(
            size=size,
            kind="progress",
            title=face.heading,
            subtitle=face.book,
            headline=f"{face.current}/{face.total}",
            unit=face.unit,
            rows=[MobileRow(label="", value=face.goal)] if face.goal else [],
            progress=face.ratio[0],
            total=face.ratio[1],
        )
    return None


def presentation(
    library: LibraryService, work: Work, card: CardSpec, size: Size
) -> dict[str, object] | None:
    pub, ctx = library.tasks.publications, library.context(work)
    layout = LayoutSpec.model_validate_json(
        read_ref(pub, ctx, work.refs["layout_spec"], METADATA_LIMIT)
    )
    if layout.card_spec_ref != work.refs["card_spec"]:
        return None
    targets = library.preview_targets(work)
    if targets is None:
        return None
    # Accepted logs only, newest first, fixed count and per-artifact read bound.
    logs = sorted(
        (ref for ref in pub.list_refs(ctx) if ref.kind == "raw_log"),
        key=lambda ref: ref.revision,
        reverse=True,
    )[:32]
    for ref in logs:
        try:
            raw = parse_json(read_ref(pub, ctx, ref, 256 * 1024))
        except (ValueError, OSError, PortError):
            continue
        if not isinstance(raw, dict) or raw.get("kind") != "text_capacity_estimate":
            continue
        if raw.get("proposedLayoutSha256") != work.refs["layout_spec"].sha256:
            continue
        modes, metrics = raw.get("presentation"), raw.get("metricFields", {})
        if not isinstance(modes, dict) or not isinstance(metrics, dict):
            return None
        mode, field = modes.get(size), metrics.get(size, "")
        if not isinstance(mode, str) or not isinstance(field, str):
            return None
        face = project(card, layout, targets, size, mode, field)
        return face.model_dump() if face is not None else None
    return None
