"""Deterministic static multi-size cards, column/text, string snapshots."""

import hashlib
import json
import re
import shutil
import tempfile
from collections.abc import Collection, Mapping
from pathlib import Path

from opencard.contracts import CardSpec, LayoutSpec, parse_contract
from opencard.contracts.artifacts import SourceFile, SourceManifest
from opencard.contracts.base import Size
from opencard.contracts.diagnostics import ContractDiagnostic
from opencard.contracts.display import DisplayTargets
from opencard.contracts.internal import PortError, WorkspaceSnapshot
from opencard.contracts.layout import Column, FieldText, LiteralText, Node, Row, Text
from opencard.validation import check_layout_coverage

from .comparison import StackedComparison, comparison, comparison_layout, emit_comparison
from .components import CHIP_X, CHIP_Y, ICON_GAP, ICON_SIZE, SYMBOLS, select_panel_face
from .entries import ENTRY_PADDING, entry_list, entry_list_density
from .entry_arkts import emit_entries
from .metric import (
    METRIC_DETAIL_GAP,
    METRIC_DETAIL_PADDING,
    METRIC_DETAIL_RULE_HEIGHT,
    METRIC_DETAIL_TIME_FP,
    METRIC_DETAIL_TIME_WIDTH,
    METRIC_DETAIL_TITLE_FP,
    METRIC_HEADER_FP,
    METRIC_LARGE_DETAIL_TIME_FP,
    METRIC_LAST_DETAIL_BOTTOM,
    METRIC_PADDING,
    METRIC_SECTION_SPACE,
    METRIC_WIDE_DEADLINE_GAP,
    METRIC_WIDE_HEADING_GAP,
    METRIC_WIDE_RULE_HEIGHT,
    METRIC_WIDE_WEIGHTS,
    displayed_metric_parts,
    metric_deadline,
    metric_fonts,
    metric_wide_columns,
    single_metric_focus,
)
from .reading_arkts import ReadingFields, activity_progress_face, emit_reading, reading_face
from .reading_progress import (
    PAIR_COLUMN_GAP,
    PAIR_CONTENT_GAP,
    PAIR_HEIGHT,
    PAIR_HORIZONTAL_MARGIN,
    PAIR_PADDING,
    PAIR_TOP_PADDING,
    PAIR_VALUE_FONTS,
    PANEL_COLORS,
    PANEL_PADDING,
    reading_sections,
)
from .temporal_arkts import emit_temporal, temporal_face
from .text_fallback import emit_text_fallback, text_fallback
from .timeline import (
    schedule_highlight,
    schedule_text,
    timeline_field,
    valid_schedule,
)
from .trend import chart_field, format_field, valid_series
from .two_zone import two_zone_columns
from .typography import EMPTY_GAP, empty_data, font_size, root_alignment
from .typography import GAPS as GAPS
from .typography import PADDING as PADDING

UI = "entry/src/main/ets/widget/pages/WidgetCard.ets"
COLORS = {
    "warm_light": ["#FFF8F0", "#2D241E", "#6D5E52"],
    "cool_light": ["#F3F7FF", "#18253B", "#52627A"],
    "neutral_light": ["#FFFFFF", "#172033", "#586174"],
    "neutral_dark": ["#18202C", "#F5F7FA", "#B2BDCC"],
}


def _json(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode()


def _safe(root: Path, name: str) -> Path:
    parts = name.split("/")
    if not name or any(p in ("", ".", "..") for p in parts) or "\\" in name or ":" in name:
        raise PortError("UNSAFE_PATH", "Unsafe source path")
    target = root.joinpath(*parts)
    for item in [target, *target.parents]:
        if item == root:
            break
        if item.is_symlink():
            raise PortError("UNSAFE_PATH", "Symlinked source path")
    if not target.resolve().is_relative_to(root):
        raise PortError("UNSAFE_PATH", "Source escapes root")
    return target


def verify_snapshot(snapshot: WorkspaceSnapshot) -> None:
    if snapshot.path.is_symlink():
        raise PortError("UNSAFE_PATH", "Symlinked snapshot root")
    root = snapshot.path.resolve()
    ignored: list[tuple[str, ...]] = [
        (name,) for name in ("build", ".hvigor", ".preview", ".idea", "oh_modules", "node_modules")
    ]
    ignored += [
        ("entry", name) for name in ("build", ".hvigor", ".preview", "oh_modules", "node_modules")
    ]
    # Prune SDK outputs before walking their mutable, deeply nested build caches.
    directories = [root]
    actual: set[str] = set()
    while directories:
        for path in directories.pop().iterdir():
            relative = path.relative_to(root)
            if relative.parts in ignored or relative.parts == ("local.properties",):
                continue
            if path.is_symlink() or path.resolve() != path:
                raise PortError("UNSAFE_PATH", "Linked path in source snapshot")
            if path.is_dir():
                directories.append(path)
            elif path.is_file():
                actual.add(relative.as_posix())
    expected = {f.path for f in snapshot.manifest.files}
    if len(expected) != len(snapshot.manifest.files):
        raise PortError("DUPLICATE_SOURCE_PATH", "Duplicate source manifest path")
    if actual != expected:
        raise PortError("SOURCE_SET_MISMATCH", "Snapshot file set changed")
    for file in snapshot.manifest.files:
        path = _safe(root, file.path)
        data = path.read_bytes()
        if len(data) != file.bytes or hashlib.sha256(data).hexdigest() != file.sha256:
            raise PortError("SOURCE_HASH_MISMATCH", "Snapshot source changed")


def validate_static_card(card: CardSpec) -> None:
    """Implemented emitter subset, not a full natural-language requirements validator."""
    if not card.sizes or len(set(card.sizes)) != len(card.sizes):
        raise PortError(
            "INVALID_LAYOUT",
            "Requested sizes must be nonempty and unique",
            diagnostics=(ContractDiagnostic("UNIQUE_SIZES", "/sizes"),),
        )
    if (
        card.actions
        or card.data.derived
        or card.data.assets
        or any(a.requires_confirmation for a in card.assumptions)
    ):
        raise PortError(
            "UNSUPPORTED_CAPABILITY",
            "Unsupported action/data or unresolved assumption",
            diagnostics=tuple(
                ContractDiagnostic("STATIC_CARD_ONLY", location)
                for location, present in (
                    ("/actions", bool(card.actions)),
                    ("/data/derived", bool(card.data.derived)),
                    ("/data/assets", bool(card.data.assets)),
                    *(
                        (f"/assumptions/{i}/requiresConfirmation", assumption.requires_confirmation)
                        for i, assumption in enumerate(card.assumptions)
                    ),
                )
                if present
            ),
        )
    if card.data.source.mode not in ("sample", "inline") or card.data.source.refresh != "none":
        raise PortError(
            "UNSUPPORTED_CAPABILITY",
            "Only static snapshot data is supported",
            diagnostics=(ContractDiagnostic("STATIC_SOURCE", "/data/source"),),
        )
    ids = [f.id for f in card.data.fields]
    if len(set(ids)) != len(ids) or set(ids) != set(card.data.sample):
        raise PortError(
            "DATA_TYPE_MISMATCH",
            "Fields and snapshot values must match exactly",
            diagnostics=(ContractDiagnostic("FIELD_SAMPLE_SET", "/data"),),
        )
    if any(
        not (
            (f.type == "string" and not f.nullable and isinstance(card.data.sample[f.id], str))
            or (
                f.type == "record_list"
                and (
                    valid_series(f, card.data.sample[f.id])
                    or valid_schedule(f, card.data.sample[f.id])
                )
            )
        )
        for f in card.data.fields
    ):
        raise PortError(
            "UNSUPPORTED_CAPABILITY",
            "Expected text, a numeric series, or ordered schedule events",
            diagnostics=(ContractDiagnostic("STATIC_VALUE_SHAPE", "/data"),),
        )
    for entries in (card.information, card.acceptance, card.actions):
        names = [x.id for x in entries]
        if len(names) != len(set(names)):
            raise PortError(
                "DUPLICATE_ID",
                "Duplicate specification ID",
                diagnostics=(ContractDiagnostic("UNIQUE_SPEC_IDS"),),
            )
    if any(i.kind != "text" or not set(i.required_in) <= set(card.sizes) for i in card.information):
        raise PortError(
            "UNSUPPORTED_CAPABILITY",
            "Only text information is supported",
            diagnostics=(ContractDiagnostic("TEXT_INFORMATION", "/information"),),
        )


def _validate(card: CardSpec, layout: LayoutSpec, *, two_zone: bool = False) -> None:
    validate_static_card(card)
    if card.card_id != layout.card_id or card.style.theme != layout.theme:
        raise PortError("SPEC_MISMATCH", "Card identity/theme differs from layout")
    if {v.size for v in layout.variants} != set(card.sizes):
        raise PortError("INVALID_LAYOUT", "Layout sizes must equal requested sizes")
    if check_layout_coverage(layout, card):
        raise PortError("INVALID_LAYOUT", "Layout does not satisfy information coverage")
    nodes: set[str] = set()
    covered: set[str] = set()
    variant_count = 0

    def visit(node: Node, depth: int) -> None:
        nonlocal variant_count
        if depth > 6 or variant_count >= 64 or node.id in nodes:
            raise PortError("INVALID_LAYOUT", "Node identity or layout limits violated")
        nodes.add(node.id)
        variant_count += 1
        if node.action_id:
            raise PortError("UNSUPPORTED_CAPABILITY", "Node actions are unsupported")
        if isinstance(node, Column):
            if node.style and (node.style.role or node.style.color):
                raise PortError("INVALID_LAYOUT", "Container cannot have text styling")
            for child in node.children:
                visit(child, depth + 1)
        elif isinstance(node, Row) and depth == 1:
            for child in node.children:
                visit(child, depth + 1)
        elif isinstance(node, Text):
            if node.information_id:
                covered.add(node.information_id)
            if isinstance(node.value, FieldText) and node.value.format != "plain":
                raise PortError(
                    "UNSUPPORTED_CAPABILITY", "Only plain string formatting is supported"
                )
        else:
            raise PortError("UNSUPPORTED_CAPABILITY", "Only column/text nodes are implemented")

    for variant in layout.variants:
        variant_count = 0
        if not isinstance(variant.root, Column) and not (
            two_zone
            and variant.size == "2x4"
            and isinstance(variant.root, Row)
            and two_zone_columns(variant.root) is not None
        ):
            raise PortError("UNSUPPORTED_CAPABILITY", "Unsupported root layout")
        visit(variant.root, 1)
    for rule in card.acceptance:
        if rule.required and not (
            (rule.check == "field_present" and rule.target_id in covered)
            or (rule.check == "size_covered" and rule.target_id in card.sizes)
        ):
            raise PortError("UNSUPPORTED_ACCEPTANCE", "Required acceptance rule cannot be verified")


def _emit(
    node: Node,
    card: CardSpec,
    size: Size,
    level: int,
    *,
    compact_focus: bool,
    weight: int | None = None,
    grouped_reading: bool = False,
    reading_panel: bool = False,
    paired_reading: bool = False,
    value_line: tuple[str, int, bool] | None = None,
    intrinsic_width: bool = False,
    keep_text_ending_together: bool = False,
    metric_field: str | None = None,
    metric_available: float | None = None,
    metric_heading: bool = False,
    metric_last_detail: bool = False,
    centered_metric: bool = False,
    schedule_tail: bool = False,
    schedule_summary: bool = False,
) -> list[str]:
    indent = "  " * level
    if isinstance(node, Row):
        wide = metric_wide_columns(node) if metric_field else None
        lines: list[str] = []
        children = node.children
        if wide:
            heading, left, right = wide
            children = [left, right]
            lines = [indent + f"Column({{ space: {METRIC_WIDE_HEADING_GAP} }}) {{"]
            lines += _emit(
                heading, card, size, level + 1, compact_focus=compact_focus, metric_heading=True
            )
        inner = indent + "  " if wide else indent
        lines.append(inner + f"Row({{ space: {GAPS[node.gap]} }}) {{")
        for index, child in enumerate(children):
            if wide and index == 1:
                lines.append(
                    inner
                    + f"  Divider().vertical(true).height({METRIC_WIDE_RULE_HEIGHT}).strokeWidth(1)"
                    ".color($r('app.color.card_metric_rule'))"
                )
            lines.extend(
                _emit(
                    child,
                    card,
                    size,
                    level + (2 if wide else 1),
                    compact_focus=compact_focus,
                    weight=METRIC_WIDE_WEIGHTS[index] if wide else 1,
                    metric_field=metric_field,
                    metric_available=metric_available,
                )
            )
        lines += [
            inner + "}",
            inner + ".width('100%')",
            inner + ".alignItems(VerticalAlign.Center)",
        ]
        if wide:
            lines += [
                inner + ".layoutWeight(1)",
                indent + "}",
                indent + ".width('100%').alignItems(HorizontalAlign.Start)",
            ]
        return lines
    if isinstance(node, Column):
        single = single_metric_focus(node, metric_field) if size == "4x4" and metric_field else None
        if single:
            heading, focus = single
            return [
                indent + "Column() {",
                *_emit(
                    heading,
                    card,
                    size,
                    level + 1,
                    compact_focus=compact_focus,
                    metric_field=metric_field,
                    metric_available=metric_available,
                    metric_heading=True,
                ),
                indent + "  Column() {",
                *_emit(
                    focus,
                    card,
                    size,
                    level + 2,
                    compact_focus=compact_focus,
                    metric_field=metric_field,
                    metric_available=metric_available,
                    centered_metric=True,
                ),
                indent + "  }",
                indent + "  .width('100%').layoutWeight(1).justifyContent(FlexAlign.Center)",
                indent + "}",
                indent + ".width('100%').alignItems(HorizontalAlign.Start)",
            ]
        lines = [indent + f"Column({{ space: {GAPS[node.gap]} }}) {{"]
        highlight = schedule_highlight(card, node, size)
        for index, child in enumerate(node.children):
            tail = bool(
                highlight
                and isinstance(child, Text)
                and isinstance(child.value, FieldText)
                and child.value.field == highlight[1]
            )
            panel = grouped_reading and index == 1
            lines.extend(
                _emit(
                    child,
                    card,
                    size,
                    level + 1,
                    compact_focus=compact_focus,
                    reading_panel=panel,
                    metric_field=metric_field,
                    metric_available=metric_available,
                    metric_heading=bool(metric_field and weight is None and index == 0),
                    metric_last_detail=index == len(node.children) - 1,
                    schedule_tail=tail,
                    schedule_summary=bool(highlight and child.id == highlight[0]),
                    keep_text_ending_together=(
                        weight is not None
                        or keep_text_ending_together
                        or (grouped_reading and index == 2)
                    ),
                )
            )
            if (
                metric_field
                and size == "4x4"
                and any(
                    isinstance(detail, Text) and isinstance(detail.value, FieldText)
                    for detail in node.children[index + 1 :]
                )
                and isinstance(child, Text)
                and isinstance(child.value, FieldText)
                and child.value.field == metric_field
            ):
                lines.append(
                    indent + "  Blank().layoutWeight(1)"
                    f".constraintSize({{ minHeight: {METRIC_SECTION_SPACE}, maxHeight: 72 }})"
                )
        align = (node.style.align if node.style and node.style.align else "start").title()
        lines += [
            indent + "}",
            indent + f".alignItems(HorizontalAlign.{align})",
            indent + (f".layoutWeight({weight})" if weight is not None else ".width('100%')"),
        ]
        if reading_panel:
            lines += [
                indent + f".padding({PANEL_PADDING})",
                indent + ".borderRadius(18)",
                indent + f".backgroundColor('{PANEL_COLORS[card.style.theme]}')",
            ]
        return lines
    assert isinstance(node, Text)
    value = (
        format_field(card, node.value.field, size)
        if isinstance(node.value, FieldText)
        else node.value.literal
    )
    if schedule_tail and isinstance(node.value, FieldText):
        field = next(f for f in card.data.fields if f.id == node.value.field)
        value = schedule_text(field, card.data.sample[field.id], skip_first=True)
    if (
        metric_field
        and isinstance(node.value, FieldText)
        and node.value.field == metric_field
        and (parts := displayed_metric_parts(value))
    ):
        numeral, unit = parts
        number_font, unit_font = metric_fonts(parts, size, metric_available)
        return [
            indent + "Text() {",
            indent + f"  Span({json.dumps(numeral, ensure_ascii=True)})",
            indent + f"    .fontSize({number_font})",
            indent + "    .fontWeight(600)",
            indent + "    .fontColor($r('app.color.card_accent'))",
            indent + f"  Span({json.dumps(unit, ensure_ascii=True)})",
            indent + f"    .fontSize({unit_font})",
            indent + "    .fontWeight(600)",
            indent + "    .fontColor($r('app.color.card_metric_text'))",
            indent + "}",
            indent + ".width('100%')",
            indent + ".maxLines(1)",
            *([indent + ".textAlign(TextAlign.Center)"] if centered_metric else []),
        ]
    if (
        metric_field
        and size == "2x4"
        and isinstance(node.value, FieldText)
        and (deadline := metric_deadline(value))
    ):
        name, when = (json.dumps(part, ensure_ascii=True) for part in deadline)
        return [
            indent + f"Column({{ space: {METRIC_WIDE_DEADLINE_GAP} }}) {{",
            indent + f"  Text({name}).fontSize({METRIC_DETAIL_TITLE_FP})",
            indent + "    .fontWeight(FontWeight.Bold).width('100%')",
            indent + f"    .maxLines({node.max_lines}).fontColor($r('app.color.card_metric_text'))",
            indent + f"  Text({when}).fontSize({METRIC_DETAIL_TIME_FP})",
            indent
            + "    .maxLines(1).width('100%').fontColor($r('app.color.card_metric_secondary'))",
            indent + "}",
            indent + ".width('100%').alignItems(HorizontalAlign.Start)",
        ]
    if (
        metric_field
        and size == "4x4"
        and isinstance(node.value, FieldText)
        and (deadline := metric_deadline(value))
    ):
        bottom = METRIC_LAST_DETAIL_BOTTOM if metric_last_detail else METRIC_DETAIL_PADDING
        name, when = (json.dumps(part, ensure_ascii=True) for part in deadline)
        return [
            indent + "Column() {",
            indent + f"  Blank().width('100%').height({METRIC_DETAIL_RULE_HEIGHT})",
            indent + "    .backgroundColor($r('app.color.card_metric_detail_rule'))",
            indent + f"  Row({{ space: {METRIC_DETAIL_GAP} }}) {{",
            indent + f"    Text({name}).fontSize({METRIC_DETAIL_TITLE_FP})",
            indent + "      .fontWeight(FontWeight.Bold).layoutWeight(1)",
            indent
            + f"      .maxLines({node.max_lines}).fontColor($r('app.color.card_metric_text'))",
            indent + f"    Text({when}).fontSize({METRIC_LARGE_DETAIL_TIME_FP})",
            indent + f"      .width({METRIC_DETAIL_TIME_WIDTH}).textAlign(TextAlign.End)",
            indent + "      .maxLines(1).fontColor($r('app.color.card_metric_secondary'))",
            indent + "  }",
            indent + "  .width('100%').alignItems(VerticalAlign.Center)",
            indent + f"  .padding({{ top: {METRIC_DETAIL_PADDING}, bottom: {bottom} }})",
            indent + "}",
            indent + ".width('100%')",
        ]
    role = node.style.role if node.style and node.style.role else "body"
    if schedule_summary:
        role = "title"
    font = font_size(size, role, compact_focus=compact_focus)
    if paired_reading:
        font = PAIR_VALUE_FONTS.get(role, font)
    if metric_heading:
        font = METRIC_HEADER_FP[size]
    bold = role in ("title", "hero")
    if value_line is not None:
        value, font, bold = value_line
    if (
        keep_text_ending_together
        and node.overflow == "wrap"
        and node.max_lines == 2
        and isinstance(value, str)
        and re.fullmatch(r"[\u4e00-\u9fff]{5,}", value)
    ):
        # The word joiner keeps the last two Han characters together without a forced newline.
        value = value[:-1] + "\u2060" + value[-1]
    color = node.style.color if node.style and node.style.color else "primary_text"
    resource = {
        "primary_text": "card_title",
        "secondary_text": "card_secondary",
        "accent": "card_accent",
    }[color]
    if metric_field and color != "accent":
        resource = "card_metric_text" if color == "primary_text" else "card_metric_secondary"
    align = (node.style.align if node.style and node.style.align else "start").title()
    lines = [
        indent + "Text(" + json.dumps(value, ensure_ascii=True) + ")",
        indent + f".fontSize({font})",
    ]
    lines += [
        indent + f".fontColor($r('app.color.{resource}'))",
        indent + f".textAlign(TextAlign.{align})",
        indent + f".maxLines({node.max_lines})",
        indent + (".constraintSize({ maxWidth: '100%' })" if intrinsic_width else ".width('100%')"),
    ]
    metric_caption = (
        metric_field and size == "4x4" and role == "caption" and isinstance(node.value, LiteralText)
    )
    if metric_caption and not metric_heading:
        lines.append(indent + ".fontWeight(FontWeight.Bold)")
    elif metric_heading:
        lines.append(indent + ".fontWeight(600)")
    elif bold:
        lines.append(indent + ".fontWeight(FontWeight.Bold)")
    if node.overflow == "ellipsis":
        lines.append(indent + ".textOverflow({ overflow: TextOverflow.Ellipsis })")
    return lines


def _emit_label_value_panel(
    section: Column,
    card: CardSpec,
    level: int,
    *,
    highlighted: bool,
) -> list[str]:
    label, value = section.children
    assert isinstance(label, Text) and isinstance(value, Text)
    face = select_panel_face(card, section)
    indent = "  " * level
    inner = indent + "  "
    gap = GAPS[PAIR_CONTENT_GAP]
    lines = [indent + f"Column({{ space: {gap} }}) {{"]
    if face.kind != "text":
        lines += [
            inner + f"Row({{ space: {ICON_GAP} }}) {{",
            inner + "  Shape() {",
            inner + f"    Path().commands('{SYMBOLS[face.kind]}')",
            inner + "      .fill(Color.Transparent)",
            inner + "      .stroke($r('app.color.card_secondary')).strokeWidth('1.8px')",
            inner + "  }",
            inner + f"  .width({ICON_SIZE}).height({ICON_SIZE})",
            inner + "  .viewPort({ x: 0, y: 0, width: '24px', height: '24px' })",
        ]
        lines += _emit(label, card, "4x4", level + 2, compact_focus=False)
        lines += [inner + "  .layoutWeight(1)", inner + "}", inner + ".width('100%')"]
    else:
        lines += _emit(label, card, "4x4", level + 1, compact_focus=False)
    lines += [inner + f"Column({{ space: {gap} }}) {{"]
    surface = PANEL_COLORS[card.style.theme]
    for line in face.lines or (None,):
        node = value.model_copy(update={"max_lines": 1}) if len(face.lines) > 1 else value
        lines += _emit(
            node,
            card,
            "4x4",
            level + 2,
            compact_focus=False,
            paired_reading=True,
            value_line=line,
            intrinsic_width=face.kind == "status",
            keep_text_ending_together=True,
        )
        if face.kind == "code":
            lines.append(inner + "  .fontFamily('monospace')")
        if face.kind == "status":
            fill = "$r('app.color.card_background')" if highlighted else f"'{surface}'"
            lines += [
                inner + f"  .padding({{ left: {CHIP_X}, right: {CHIP_X}, "
                f"top: {CHIP_Y}, bottom: {CHIP_Y} }})",
                inner + f"  .backgroundColor({fill}).borderRadius(9)",
            ]
    lines += [
        inner + "}",
        inner + ".alignItems(HorizontalAlign.Start)",
        inner + ".width('100%')",
        indent + "}",
        indent + ".alignItems(HorizontalAlign.Start)",
        indent + ".justifyContent(FlexAlign.SpaceEvenly)",
        indent + ".layoutWeight(1)",
        indent + ".height('100%')",
        indent + f".padding({{ top: {PAIR_TOP_PADDING}, bottom: {PAIR_PADDING}, "
        f"left: {PAIR_PADDING}, right: {PAIR_PADDING} }})",
        indent + ".borderRadius(18)",
        indent
        + (
            f".backgroundColor('{surface}')"
            if highlighted
            else f".border({{ width: 1, color: '{surface}' }})"
        ),
    ]
    return lines


def _emit_reading_pair(root: Column, card: CardSpec, level: int) -> list[str]:
    sections = reading_sections(root)
    assert sections is not None
    heading, progress, goal = sections
    indent = "  " * level
    inner = indent + "  "
    gap = GAPS[root.gap]
    lines = [indent + f"Column({{ space: {gap} }}) {{"]
    lines += _emit(heading, card, "4x4", level + 1, compact_focus=False)
    lines.append(inner + f"Row({{ space: {GAPS[PAIR_COLUMN_GAP]} }}) {{")
    lines += _emit_label_value_panel(progress, card, level + 2, highlighted=True)
    lines += _emit_label_value_panel(goal, card, level + 2, highlighted=False)
    lines += [
        inner + "}",
        inner + ".width('100%')",
        inner + f".height({PAIR_HEIGHT})",
        indent + "}",
        indent + ".width('100%')",
    ]
    return lines


def generate_project(
    card_path: Path,
    layout_path: Path,
    template: Path,
    template_manifest_path: Path,
    output: Path,
    *,
    compact_focus: bool = False,
    compact_focus_sizes: Collection[Size] = (),
    two_zone: bool = False,
    reading_design_fields: ReadingFields | None = None,
    reading_design_sizes: Collection[Size] = (),
    activity_progress_sizes: Collection[Size] = (),
    grouped_reading: bool = False,
    paired_reading: bool = False,
    trend_sizes: Collection[Size] = (),
    display_targets: DisplayTargets | None = None,
    text_fallback_sizes: Collection[Size] = (),
    timeline_sizes: Collection[Size] = (),
    schedule_list_sizes: Collection[Size] = (),
    metric_fields: Mapping[Size, str] | None = None,
    entry_sizes: Collection[Size] = (),
    comparison_sizes: Collection[Size] = (),
) -> WorkspaceSnapshot:
    raw_card = card_path.read_bytes()
    card = parse_contract("card-spec", raw_card)
    layout = parse_contract("layout-spec", layout_path.read_bytes())
    manifest = parse_contract("source-manifest", template_manifest_path.read_bytes())
    assert isinstance(card, CardSpec) and isinstance(layout, LayoutSpec)
    assert isinstance(manifest, SourceManifest)
    if (
        layout.card_spec_ref.kind != "card_spec"
        or layout.card_spec_ref.revision != card.revision
        or layout.card_spec_ref.sha256 != hashlib.sha256(raw_card).hexdigest()
    ):
        raise PortError("SPEC_REFERENCE_MISMATCH", "Layout references a different CardSpec")
    _validate(card, layout, two_zone=two_zone)
    template = template.resolve()
    output = output.absolute()
    if output.exists() or output.is_symlink():
        raise PortError("OUTPUT_EXISTS", "Output must be a new directory")
    output = output.resolve()
    if output.resolve().is_relative_to(template) or template.is_relative_to(output.resolve()):
        raise PortError("UNSAFE_PATH", "Output must be separate from template")
    files: dict[str, bytes] = {}
    for file in manifest.files:
        data = _safe(template, file.path).read_bytes()
        if (
            file.path in files
            or hashlib.sha256(data).hexdigest() != file.sha256
            or len(data) != file.bytes
        ):
            raise PortError("TEMPLATE_HASH_MISMATCH", "Template differs from trusted manifest")
        files[file.path] = data
    if UI not in files:
        raise PortError("INVALID_TEMPLATE", "Template has no service card UI")
    multi = len(layout.variants) > 1
    dimension = {"2x2": 2, "2x4": 3, "4x4": 4}
    lines = ["let storage = new LocalStorage();", "@Entry(storage)"] if multi else ["@Entry"]
    lines += ["@Component", "struct WidgetCard {"]
    if multi:
        default_dimension = dimension[card.sizes[0]]
        lines += [f"  @LocalStorageProp('dimension') dimension: number = {default_dimension};"]
    lines += ["  build() {"]
    temporal_colors: dict[str, str] = {}
    uses_reading_design = False
    for index, variant in enumerate(layout.variants):
        metric = metric_fields.get(variant.size) if metric_fields else None
        metric_available = None
        if metric and display_targets:
            widths = [p.width_vp for p in display_targets.profiles if p.size == variant.size]
            if widths:
                metric_available = min(widths) - 2 * METRIC_PADDING[variant.size][0]
                if isinstance(variant.root, Row) and metric_wide_columns(variant.root):
                    metric_available -= 2 * GAPS[variant.root.gap] + 1
                    metric_available *= METRIC_WIDE_WEIGHTS[0] / 100
        entries = entry_list(card, variant) if variant.size in entry_sizes else None
        compared = comparison(card, variant) if variant.size in comparison_sizes else None
        grouped = (
            grouped_reading
            and variant.size == "4x4"
            and isinstance(variant.root, Column)
            and reading_sections(variant.root) is not None
            and not empty_data(card.data.sample)
        )
        trend = chart_field(card, variant) if variant.size in trend_sizes else None
        schedule = timeline_field(card, variant) if variant.size in timeline_sizes else None
        temporal = (
            temporal_face(
                card,
                variant,
                display_targets,
                trend,
                schedule,
                compact=variant.size in compact_focus_sizes,
                wide_list=variant.size in schedule_list_sizes,
            )
            if display_targets and not (metric or entries or compared or grouped)
            else None
        )
        reading = (
            reading_face(card, variant.size, display_targets, reading_design_fields)
            if display_targets and reading_design_fields and variant.size in reading_design_sizes
            else None
        )
        activity_progress = (
            activity_progress_face(card, variant, display_targets)
            if display_targets and variant.size in activity_progress_sizes
            else None
        )
        if multi:
            if index == len(layout.variants) - 1:
                lines += ["    } else {"]
            else:
                prefix = "    if" if index == 0 else "    } else if"
                lines += [f"{prefix} (this.dimension === {dimension[variant.size]}) {{"]
        level = 3 if multi else 2
        indent = "  " * level
        if empty_data(card.data.sample):
            # A wholly empty string snapshot is a defined business empty state.
            lines += [indent + f"Column({{ space: {EMPTY_GAP} }}) {{"]
            for text, font in (
                (card.title, font_size(variant.size, "title")),
                (variant.empty_state, font_size(variant.size, "body")),
            ):
                lines += [
                    indent + "  Text(" + json.dumps(text, ensure_ascii=True) + ")",
                    indent + f"    .fontSize({font})",
                    indent + "    .fontColor($r('app.color.card_title'))",
                    indent + "    .width('100%')",
                ]
            lines += [indent + "}", indent + ".width('100%')"]
        elif (
            display_targets
            and variant.size in text_fallback_sizes
            and (fallback := text_fallback(card, variant, display_targets))
        ):
            lines += emit_text_fallback(fallback, variant.size, level)
            continue
        elif progress_face := reading or activity_progress:
            lines += emit_reading(progress_face, variant.size, level)
            uses_reading_design = True
            continue
        elif temporal:
            lines += emit_temporal(temporal, variant.size, level)
            inset = {"2x2": 13, "2x4": 16, "4x4": 20}[variant.size]
            lines += [
                indent + ".height('100%')",
                indent + f".padding({inset}).borderRadius(18).clip(true)",
                indent + f".backgroundColor($r('app.color.temporal_{temporal.kind}_surface'))",
            ]
            if card.style.theme == "neutral_light":
                palette = (
                    ("#F6FBF6", "#193E35", "#506B60", "#CDDED4", card.style.accent)
                    if temporal.kind == "trend"
                    else ("#F6F9FD", "#243C55", "#526A81", "#ADC3D8", "#355E86")
                )
            else:
                bg, ink, muted = COLORS[card.style.theme]
                palette = (bg, ink, muted, f"#55{muted[1:]}", card.style.accent)
            temporal_colors.update(
                zip(
                    (
                        f"temporal_{temporal.kind}_surface",
                        f"temporal_{temporal.kind}_ink",
                        f"temporal_{temporal.kind}_muted",
                        f"temporal_{temporal.kind}_rule",
                        f"temporal_{temporal.kind}_accent",
                    ),
                    palette,
                    strict=True,
                )
            )
            continue
        elif compared:
            style = (
                comparison_layout(compared, variant.size, display_targets)
                if display_targets
                else None
            )
            lines += emit_comparison(
                compared,
                variant.size,
                level,
                style if isinstance(style, StackedComparison) else None,
            )
        elif entries:
            compact_pickup = (
                entry_list_density(entries, variant.size, display_targets) == "compact_pickup"
                if display_targets
                else False
            )
            lines += emit_entries(entries, variant.size, level, compact_pickup=compact_pickup)
        elif grouped and paired_reading and isinstance(variant.root, Column):
            lines += _emit_reading_pair(variant.root, card, level)
        else:
            lines += _emit(
                variant.root,
                card,
                variant.size,
                level,
                compact_focus=compact_focus or variant.size in compact_focus_sizes,
                grouped_reading=grouped,
                metric_field=metric,
                metric_available=metric_available,
            )
        paired = grouped and paired_reading
        padding = PADDING[variant.padding]
        insets = (
            f"{{ top: {padding}, bottom: {padding}, left: {PAIR_HORIZONTAL_MARGIN}, "
            f"right: {PAIR_HORIZONTAL_MARGIN} }}"
            if paired
            else str(padding)
        )
        if metric or entries or compared:
            horizontal, vertical = (METRIC_PADDING if metric else ENTRY_PADDING)[variant.size]
            insets = (
                f"{{ top: {vertical}, bottom: {vertical}, "
                f"left: {horizontal}, right: {horizontal} }}"
            )
        alignment = "Center" if paired else root_alignment(variant.size)
        if metric and variant.size == "2x2" and isinstance(variant.root, Column):
            alignment = "SpaceBetween" if len(variant.root.children) == 3 else alignment
        if metric and variant.size == "4x4" and isinstance(variant.root, Column):
            has_detail = any(
                isinstance(node, Text)
                and isinstance(node.value, FieldText)
                and node.value.field != metric
                for node in variant.root.children
            )
            if not has_detail and single_metric_focus(variant.root, metric) is None:
                alignment = "Center"
        background_resource = "card_metric_background" if metric else "card_background"
        if entries or compared:
            background_resource = "card_entry_background"
        lines += [
            indent + ".height('100%')",
            indent + f".justifyContent(FlexAlign.{alignment})",
            indent + f".padding({insets})",
            indent + f".backgroundColor($r('app.color.{background_resource}'))",
        ]
        if metric or entries or compared:
            lines += [indent + ".borderRadius(18)", indent + ".clip(true)"]
    if multi:
        lines += ["    }"]
        ability = "entry/src/main/ets/entryformability/EntryFormAbility.ets"
        old = "return formBindingData.createFormBindingData('');"
        new = (
            "const dimension = _want.parameters?.[formInfo.FormParam.DIMENSION_KEY] as number;\n"
            f"    return formBindingData.createFormBindingData({{ dimension: dimension ?? "
            f"{dimension[card.sizes[0]]} }});"
        )
        if files[ability].decode().count(old) != 1:
            raise PortError("INVALID_TEMPLATE", "Missing dimension binding anchor")
        files[ability] = files[ability].decode().replace(old, new).encode()
    lines += ["  }", "}", ""]
    files[UI] = "\n".join(lines).encode()
    index_path = "entry/src/main/ets/pages/Index.ets"
    original_hint = "Text('请从桌面的服务卡片列表添加“今日任务”卡片。')"
    new_hint = (
        "Text("
        + json.dumps("请从桌面的服务卡片列表添加“" + card.title + "”卡片。", ensure_ascii=True)
        + ")"
    )
    files[index_path] = files[index_path].decode().replace(original_hint, new_hint).encode()

    background, primary, secondary = COLORS[card.style.theme]
    entry_background, entry_text, entry_secondary, entry_rule = {
        "warm_light": ("#FFF9EE", "#402F24", "#755C4D", "#E2D4C4"),
        "neutral_light": ("#F8FCF8", "#183B33", "#506961", "#D4E3DC"),
        "cool_light": ("#F7FAFF", "#243853", "#52667D", "#D6DFE9"),
    }.get(card.style.theme, (background, primary, secondary, f"#38{secondary[1:]}"))
    metric_bg, metric_text, metric_secondary, metric_rule = (
        ("#FFF7E9", "#482D25", "#795849", "#E1C9B8")
        if card.style.theme == "warm_light"
        else (background, primary, secondary, f"#38{secondary[1:]}")
    )
    reading_colors = (
        ("#FFF7EB", "#433128", "#775849", "#994D31", "#EDDDCA", "#E6CFBB")
        if card.style.theme == "warm_light"
        else (
            background,
            primary,
            secondary,
            card.style.accent,
            f"#33{secondary[1:]}",
            f"#44{secondary[1:]}",
        )
    )
    fallback_palette = (
        ("#FFF7EB", "#433128", "#775849", "#994D31", "#E6CFBB")
        if card.style.theme == "warm_light"
        else (background, primary, secondary, card.style.accent, f"#44{secondary[1:]}")
    )
    colors = {
        "color": [
            {"name": k, "value": v}
            for k, v in (
                ("start_window_background", background),
                ("card_background", background),
                ("card_title", primary),
                ("card_secondary", secondary),
                ("card_accent", card.style.accent),
                *(
                    zip(
                        (
                            "fallback_background",
                            "fallback_title",
                            "fallback_secondary",
                            "fallback_accent",
                            "fallback_rule",
                        ),
                        fallback_palette,
                        strict=True,
                    )
                    if text_fallback_sizes
                    else ()
                ),
                *temporal_colors.items(),
                *(
                    zip(
                        (
                            "reading_surface",
                            "reading_ink",
                            "reading_muted",
                            "reading_accent",
                            "reading_track",
                            "reading_rule",
                        ),
                        reading_colors,
                        strict=True,
                    )
                    if uses_reading_design
                    else ()
                ),
                *(
                    (
                        ("card_entry_rule", entry_rule),
                        ("card_entry_background", entry_background),
                        ("card_entry_text", entry_text),
                        ("card_entry_secondary", entry_secondary),
                    )
                    if entry_sizes or comparison_sizes
                    else ()
                ),
                *(
                    (
                        ("card_metric_rule", metric_rule),
                        (
                            "card_metric_detail_rule",
                            "#E4C9B8" if card.style.theme == "warm_light" else metric_rule,
                        ),
                        ("card_metric_background", metric_bg),
                        ("card_metric_text", metric_text),
                        ("card_metric_secondary", metric_secondary),
                    )
                    if metric_fields
                    else ()
                ),
            )
        ]
    }
    for mode in ("base", "dark"):
        files[f"entry/src/main/resources/{mode}/element/color.json"] = _json(colors)
    scope = json.loads(files["AppScope/app.json5"])
    scope["app"]["bundleName"] = "org.opencard.generated." + re.sub("[^a-z0-9]", "", card.card_id)
    files["AppScope/app.json5"] = _json(scope)
    app_strings = json.loads(files["AppScope/resources/base/element/string.json"])
    for entry in app_strings["string"]:
        if entry["name"] == "app_name":
            entry["value"] = card.title
    files["AppScope/resources/base/element/string.json"] = _json(app_strings)
    strings = json.loads(files["entry/src/main/resources/base/element/string.json"])
    for entry in strings["string"]:
        if entry["name"] == "card_name":
            entry["value"] = card.title
        if entry["name"] == "card_description":
            entry["value"] = card.intent
    files["entry/src/main/resources/base/element/string.json"] = _json(strings)
    form = json.loads(files["entry/src/main/resources/base/profile/form_config.json"])
    form["forms"][0]["name"] = card.card_id
    form["forms"][0]["supportDimensions"] = [size.replace("x", "*") for size in card.sizes]
    form["forms"][0]["defaultDimension"] = card.sizes[0].replace("x", "*")
    files["entry/src/main/resources/base/profile/form_config.json"] = _json(form)
    output.parent.mkdir(parents=True, exist_ok=True)
    pending = Path(tempfile.mkdtemp(prefix=".generate-", dir=output.parent))
    try:
        for name, content in files.items():
            target = _safe(pending, name)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
        source = SourceManifest(
            schema_version="0.1.0",
            manifest_id="generated_source",
            card_id=card.card_id,
            revision=card.revision,
            template_id=manifest.template_id,
            template_revision=manifest.template_revision,
            files=[
                SourceFile(
                    path=name,
                    sha256=hashlib.sha256(data).hexdigest(),
                    bytes=len(data),
                    owner="generator" if data != _safe(template, name).read_bytes() else "template",
                )
                for name, data in sorted(files.items())
            ],
        )
        snapshot = WorkspaceSnapshot(pending, source)
        verify_snapshot(snapshot)
        # Reserve output exclusively; never replace an existing user directory.
        output.mkdir()
        try:
            for child in pending.iterdir():
                shutil.move(str(child), output / child.name)
        except BaseException:
            shutil.rmtree(output)
            raise
        return WorkspaceSnapshot(output, source)
    finally:
        shutil.rmtree(pending)
