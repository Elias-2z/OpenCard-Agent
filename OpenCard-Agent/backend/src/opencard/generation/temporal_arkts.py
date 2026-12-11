"""Capacity-checked layouts for trend and schedule cards."""

import json
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass

from opencard.contracts.base import Size
from opencard.contracts.card import CardSpec
from opencard.contracts.display import DisplayTargets
from opencard.contracts.layout import Column, FieldText, LiteralText, Text, Variant

from .timeline import FIRST_EVENT_LABELS, TIME, events, schedule_highlight, timeline_field
from .trend import chart_path, dated_trend_cells, trend_cells
from .typography import estimated_lines

WIDE_LIST_TIME_WIDTH = 56
WIDE_LIST_GAP = 10
PLOT_VIEWPORT = {"2x4": 60, "4x4": 72}
WIDE_FULL_PLOT_VIEWPORT = 42
WIDE_TREND_GAP = 12
TREND_VALUE_FP = {"2x2": 40, "2x4": 34, "4x4": 46}


@dataclass(frozen=True)
class TemporalFace:
    title: str
    kind: str
    summary: tuple[str, str] | None = None
    rows: tuple[tuple[str, str], ...] = ()
    path: str = ""
    detail: str = ""
    row_lines: tuple[int, ...] = ()
    row_weights: tuple[int, ...] = ()
    full_width_chart: bool = False
    chart_value_fp: int = 11
    source_caption: str = ""


def _fits(text: str, fp: int, width: float) -> bool:
    return _text_width(text, fp) <= width


def _text_width(text: str, fp: int) -> float:
    return sum(fp if unicodedata.east_asian_width(c) in "WF" else fp * 0.65 for c in text)


def _large_event_rows(
    rows: tuple[tuple[str, str], ...],
    width: float,
    height: float,
    has_detail: bool,
) -> tuple[tuple[int, ...], tuple[int, ...]] | None:
    dense = len(rows) >= 4
    line_counts: list[int] = []
    weights: list[int] = []
    for index, (_, name) in enumerate(rows):
        name_fp, time_fp = (24, 26) if index == 0 and not dense else (16, 17)
        name_width = width - 22 - 6 - (WIDE_LIST_TIME_WIDTH + 8 if dense else 0)
        count = estimated_lines(name, name_fp, name_width)
        if count is None or count > 2:
            return None
        line_counts.append(count)
        # Leave room for the line metrics, the label gap, and the node.
        text_height = max(time_fp, name_fp * count) if dense else time_fp + name_fp * count
        weights.append(text_height * 13 // 10 + 8)
    if not dense and not any(count == 2 for count in line_counts):
        return (), ()
    available = height - 40 - 20 - 12 - (16 if has_detail else 0)
    if sum(weights) > available:
        return None
    return tuple(line_counts), tuple(weights)


def temporal_face(
    card: CardSpec,
    variant: Variant,
    targets: DisplayTargets,
    trend: str | None,
    schedule: str | None,
    *,
    compact: bool,
    wide_list: bool = False,
) -> TemporalFace | None:
    size = variant.size
    if wide_list:
        schedule = timeline_field(card, variant, wide_list=True)
        if not schedule:
            return None
    profiles = [p for p in targets.profiles if p.size == size]
    if not profiles or not isinstance(variant.root, Column):
        return None
    nodes = variant.root.children
    fields = {field.id: field for field in card.data.fields}
    sample_note = False
    source_caption = ""
    if trend is not None:
        unit = fields[trend].unit
        units = ("°C", "℃", "摄氏度") if unit in ("°C", "℃", "摄氏度") else (unit,)
        _, points = trend_cells(card.data.sample[trend], max_value_length=None)
        period_caption = f"{points[0][0]}至{points[-1][0]}" if points else ""
        unit_captions = {f"单位:{name}" for name in units if name}
        range_captions = {
            period_caption,
            *(f"{period_caption}（{name}）" for name in units if name),
        }
        data_captions = unit_captions | range_captions if period_caption else unit_captions
        point_values = {}
        missing_notes: set[str] = set()
        for day, amount in points:
            if amount == "—":
                missing_notes.update(
                    (
                        f"{day}未记录",
                        f"{day}未记录，折线断开",
                        f"{day}未记录，折线在此处断线",
                    )
                )
            values = (
                {"未记录", "—"}
                if amount == "—"
                else {(amount + name).replace("℃", "°C") for name in units if name}
            )
            point_values[f"{day}读数"] = values
            point_values[f"{day}记录"] = values
        data_captions.update(missing_notes)
        retained = nodes[:1]
        series_seen = False
        for note in nodes[1:]:
            if isinstance(note, Text) and isinstance(note.value, FieldText):
                field_id = note.value.field
                if series_seen and not note.action_id:
                    if field_id == trend:
                        # One chart presents the same readings for every bound information item.
                        continue
                    label = fields[field_id].label
                    value = card.data.sample[field_id]
                    if isinstance(value, str):
                        normalized = "".join(value.split()).replace("℃", "°C")
                        if normalized in point_values.get(label, ()) or (
                            label in {"记录说明", "缺测说明"} and normalized in missing_notes
                        ):
                            continue
                series_seen = series_seen or field_id == trend
            elif (
                isinstance(note, Text)
                and isinstance(note.value, LiteralText)
                and note.information_id is None
                and note.action_id is None
            ):
                parts = note.value.literal.replace("：", ":").split()
                caption = "".join(parts)
                if caption in data_captions or (
                    parts and all(part in data_captions for part in parts)
                ):
                    continue
                if size != "2x2" and note.value.literal == card.data.source.freshness_label:
                    source_caption = note.value.literal
                    continue
                if (
                    card.data.source.mode == "sample"
                    and caption.endswith("（示例数据）")
                    and caption.removesuffix("（示例数据）") in unit_captions
                ):
                    sample_note = True
                    continue
            retained.append(note)
        nodes = retained
    if not all(isinstance(node, Text) for node in nodes) or len(nodes) not in (2, 3):
        return None
    heading = nodes[0]
    if not isinstance(heading, Text) or not isinstance(heading.value, LiteralText):
        return None
    if heading.information_id is not None:
        return None
    title = heading.value.literal
    width, height = min(p.width_vp for p in profiles), min(p.height_vp for p in profiles)
    inset = {"2x2": 13, "2x4": 16, "4x4": 20}[size]
    inner = width - 2 * inset
    minimum_width, minimum_height = {"2x2": (132, 132), "2x4": (285, 132), "4x4": (285, 293)}[size]
    if width < minimum_width or height < minimum_height or not _fits(title, 14, inner):
        return None
    if source_caption and not _fits(source_caption, 12, inner):
        return None
    bindings = [
        node.value.field
        for node in nodes[1:]
        if isinstance(node, Text) and isinstance(node.value, FieldText)
    ]
    if len(bindings) != len(nodes) - 1:
        return None
    if schedule and bindings[-1] == schedule:
        if len(bindings) == 2 and schedule_highlight(
            card, variant.root, size, wide_list=wide_list
        ) != (
            nodes[1].id,
            schedule,
        ):
            return None
        rows = tuple((time or "", name) for time, name in events(card.data.sample[schedule]))
        detail = fields[schedule].label
        if detail in title:
            detail = ""
        row_lines: tuple[int, ...] = ()
        row_weights: tuple[int, ...] = ()
        if size == "2x4":
            name_width = (
                inner - WIDE_LIST_TIME_WIDTH - WIDE_LIST_GAP if wide_list else (inner - 12) / 2
            )
            if any(not _fits(name, 14, name_width) for _, name in rows):
                return None
        else:
            large_rows = _large_event_rows(rows, inner, height, bool(detail))
            if large_rows is None:
                return None
            row_lines, row_weights = large_rows
        if size == "4x4" and not _fits(title, 14, inner - 60):
            return None
        if detail and not _fits(detail, 12, inner):
            return None
        return TemporalFace(
            title,
            "schedule",
            rows=rows,
            detail=detail,
            row_lines=row_lines,
            row_weights=row_weights,
        )

    if not (trend and bindings[-1] == trend or size == "2x2" and compact and len(bindings) == 1):
        return None
    series_only = trend is not None and bindings == [trend]
    when = amount = ""
    if not series_only:
        value = card.data.sample[bindings[0]]
        if not isinstance(value, str):
            return None
        when, _, amount = value.partition(" ")
        amount = amount.removeprefix("· ").strip()
        if fields[bindings[0]].label in FIRST_EVENT_LABELS and TIME.fullmatch(when):
            if amount and _fits(amount, 18, inner):
                return TemporalFace(title, "schedule", (when, amount))
            return None
    candidates = (
        [fields[trend]]
        if trend
        else [field for field in card.data.fields if field.type == "record_list" and field.unit]
    )
    if len(candidates) != 1:
        return None
    field = candidates[0]
    assert field.unit is not None
    unit = "°C" if field.unit in ("℃", "摄氏度") else field.unit
    data = card.data.sample[field.id]
    month, cells = trend_cells(data, max_value_length=None)
    chart_year = ""
    if month or not cells:
        chart_year, period, cells = dated_trend_cells(data)
        if not cells:
            return None
    else:
        period = cells[-1][0]
    last = cells[-1][1]
    if not series_only and when != period and fields[bindings[0]].label.startswith(period):
        when, amount = period, str(card.data.sample[bindings[0]])
    if last == "—" or (
        not series_only
        and (
            when != period
            or amount.replace(" ", "").replace("−", "-").replace("℃", "°C")
            not in (last + field.unit, last + unit)
        )
    ):
        return None
    summary = (last, unit)
    summary_width = _text_width(last, TREND_VALUE_FP[size]) + _text_width(" " + unit, 14) + 2
    if not _fits(period, 12, inner):
        return None
    if size == "2x2":
        return (
            TemporalFace(title, "trend", summary, detail=period) if summary_width <= inner else None
        )
    if not series_only and len(bindings) != 2:
        return None
    if chart_year:
        title = f"{title} · {chart_year}"
    if sample_note:
        title = f"{title} · 示例数据"
    if not _fits(title, 14, inner):
        return None
    label_fp = 11 if size == "4x4" else 10
    longest_value = max(_text_width(value, 1) for _, value in cells)
    if size == "4x4" and (longest_value * label_fp + 2) * len(cells) > inner:
        label_fp = 10
    label_width = max(
        _text_width(label if size == "4x4" else label.removeprefix("周"), 10) for label, _ in cells
    )
    cell_width = max(longest_value * label_fp, label_width) + 2
    full_width_chart = size == "2x4" and (
        max(summary_width, _text_width(period, 12)) + WIDE_TREND_GAP + len(cells) * cell_width
        > inner
    )
    if len(cells) * cell_width > inner or (not full_width_chart and summary_width > inner):
        return None
    if full_width_chart:
        badge = f"{period}  {last} {unit}"
        if source_caption or (
            _text_width(title, 14) + WIDE_TREND_GAP + _text_width(badge, 13) + 4 > inner
        ):
            return None
    path = chart_path(
        data,
        plot_height=WIDE_FULL_PLOT_VIEWPORT if full_width_chart else PLOT_VIEWPORT[size],
        cell_centers=True,
        show_markers=True,
    )
    if not path:
        return None
    return TemporalFace(
        title,
        "trend",
        summary,
        tuple(cells),
        path,
        period,
        full_width_chart=full_width_chart,
        chart_value_fp=label_fp,
        source_caption=source_caption,
    )


def emit_temporal(face: TemporalFace, size: Size, level: int) -> list[str]:
    lines: list[str] = []

    def emit(depth: int, line: str) -> None:
        prefix = f"app.color.temporal_{face.kind}_"
        lines.append("  " * (level + depth) + line.replace("app.color.temporal_", prefix))

    def text(
        depth: int, value: str, fp: int, color: str, suffix: str = "", max_lines: int = 1
    ) -> None:
        emit(depth, f"Text({json.dumps(value)}).fontSize({fp})")
        emit(
            depth + 1, f".fontColor($r('app.color.temporal_{color}')).maxLines({max_lines}){suffix}"
        )

    def total(depth: int) -> None:
        assert face.summary
        value, unit = face.summary
        fp = TREND_VALUE_FP[size]
        emit(depth, "Text() {")
        emit(depth + 1, f"Span({json.dumps(value)}).fontSize({fp}).fontWeight(600)")
        emit(depth + 2, ".fontColor($r('app.color.temporal_accent'))")
        emit(depth + 1, f"Span({json.dumps(' ' + unit)}).fontSize(14).fontWeight(600)")
        emit(depth + 2, ".fontColor($r('app.color.temporal_ink'))")
        emit(depth, "}.maxLines(1)")
        text(depth, face.detail, 12, "muted")

    def chart(depth: int) -> None:
        large = size == "4x4"
        missing = [label for label, value in face.rows if value == "—"] if not large else []
        emit(depth, "Column({ space: 3 }) {")
        emit(depth + 1, "Stack() {")
        emit(depth + 2, "Column() {")
        if not large:
            emit(depth + 3, "Blank().layoutWeight(1)")
        for _ in range(3 if large else 1):
            emit(depth + 3, "Divider().strokeWidth(1).color($r('app.color.temporal_rule'))")
        emit(depth + 2, "}.width('100%').height('100%').justifyContent(FlexAlign.SpaceBetween)")
        emit(depth + 2, "Shape() {")
        emit(depth + 3, f"Path().commands('{face.path}')")
        emit(depth + 4, ".fill(Color.Transparent).stroke($r('app.color.temporal_accent'))")
        emit(depth + 4, ".strokeWidth('2.2px').strokeLineCap(LineCapStyle.Round)")
        emit(depth + 2, "}.width('100%').height('100%')")
        viewport = WIDE_FULL_PLOT_VIEWPORT if face.full_width_chart else PLOT_VIEWPORT[size]
        emit(depth + 2, f".viewPort({{ width: '240px', height: '{viewport}px' }})")
        emit(depth + 1, f"}}.width('100%').height({104 if large else 43 if missing else 49})")
        emit(depth + 1, "Row() {")
        for label, value in face.rows:
            emit(depth + 2, "Column({ space: 2 }) {")
            text(depth + 3, label if large else label.removeprefix("周"), 10, "muted")
            text(depth + 3, value, face.chart_value_fp, "ink", ".fontWeight(600)")
            emit(depth + 2, "}.layoutWeight(1)")
        emit(depth + 1, "}.width('100%')")
        if missing:
            legend = f"— {missing[0]}未记录" if len(missing) == 1 else "— 未记录"
            text(depth + 1, legend, 11, "muted")
        emit(depth, "}")
        emit(depth, ".width('100%')" if large or face.full_width_chart else ".layoutWeight(1)")

    emit(0, "Column() {")
    show_count = size == "4x4" and face.kind == "schedule" and face.rows
    if show_count:
        emit(1, "Row() {")
        text(2, face.title, 14, "muted", ".fontWeight(600).layoutWeight(1)")
        text(2, f"共 {len(face.rows)} 项", 12, "muted")
        emit(1, "}.width('100%')")
    elif face.full_width_chart:
        assert face.summary
        value, unit = face.summary
        emit(1, f"Row({{ space: {WIDE_TREND_GAP} }}) {{")
        text(2, face.title, 14, "muted", ".fontWeight(600).layoutWeight(1)")
        text(2, f"{face.detail}  {value} {unit}", 13, "accent", ".fontWeight(600)")
        emit(1, "}.width('100%')")
    else:
        text(1, face.title, 14, "muted", ".fontWeight(600)")
    if face.kind == "trend":
        if face.full_width_chart:
            chart(1)
        elif size == "2x4":
            emit(1, f"Row({{ space: {WIDE_TREND_GAP} }}) {{")
            emit(2, "Column({ space: 3 }) {")
            total(3)
            emit(2, "}.alignItems(HorizontalAlign.Start)")
            chart(2)
            emit(1, "}.layoutWeight(1).width('100%')")
        else:
            emit(1, "Column({ space: 4 }) {")
            total(2)
            emit(1, "}.alignItems(HorizontalAlign.Start)")
            if face.path:
                chart(1)
                missing = "、".join(label for label, value in face.rows if value == "—")
                label, peak = max(
                    ((label, value) for label, value in face.rows if value != "—"),
                    key=lambda item: float(item[1]),
                )
                assert face.summary
                footer = f"最高 {label} · {peak} {face.summary[1]}"
                if missing and _fits(missing + "未记录    " + footer, 12, 245):
                    footer = missing + "未记录    " + footer
                emit(1, "Column({ space: 7 }) {")
                emit(2, "Divider().strokeWidth(1).color($r('app.color.temporal_rule'))")
                text(2, footer, 12, "muted")
                emit(1, "}.width('100%').alignItems(HorizontalAlign.Start)")
        if face.source_caption:
            text(1, face.source_caption, 12, "muted")
    elif face.summary:
        time, name = face.summary
        emit(1, "Column({ space: 4 }) {")
        text(2, time, 29, "accent", ".fontWeight(600)")
        text(2, name, 18, "ink", ".fontWeight(600)")
        emit(1, "}.alignItems(HorizontalAlign.Start)")
    else:
        if face.detail:
            text(1, face.detail, 12, "muted")
        if size == "2x4" and len(face.rows) == 3:
            emit(1, "Column() {")
            for index, (time, name) in enumerate(face.rows):
                if index:
                    emit(2, "Divider().strokeWidth(1).color($r('app.color.temporal_rule'))")
                emit(2, f"Row({{ space: {WIDE_LIST_GAP} }}) {{")
                text(3, time, 14, "accent", f".width({WIDE_LIST_TIME_WIDTH}).fontWeight(600)", 1)
                text(3, name, 14, "ink", ".layoutWeight(1).fontWeight(600)")
                emit(2, "}.height(22).width('100%')")
            emit(1, "}.width('100%').layoutWeight(1).justifyContent(FlexAlign.Center)")
        else:
            _emit_schedule(emit, text, face, size)
    emit(0, "}.width('100%').alignItems(HorizontalAlign.Start)")
    if size == "2x2" or face.full_width_chart or (face.kind == "trend" and size == "4x4"):
        emit(0, ".justifyContent(FlexAlign.SpaceBetween)")
    return lines


def _emit_schedule(
    emit: Callable[[int, str], None],
    text: Callable[[int, str, int, str, str, int], None],
    face: TemporalFace,
    size: Size,
) -> None:
    rows = face.rows
    wide = size == "2x4"
    dense = len(rows) >= 4
    emit(1, ("Row" if wide else "Column") + "() {")
    for index, (time, name) in enumerate(rows):
        first = index == 0
        last = index == len(rows) - 1
        emit(2, ("Column" if wide else "Row") + "({ space: 8 }) {")
        align = "Alignment.Start" if wide else "Alignment.Top"
        emit(3, f"Stack({{ alignContent: {align} }}) {{")
        if not last:
            emit(4, "Rect().height(1).width('100%')" if wide else "Rect().height('100%').width(1)")
            emit(5, ".fill($r('app.color.temporal_rule'))")
        emit(4, "Circle().width(8).height(8)")
        color = "accent" if first else "surface"
        emit(5, f".fill($r('app.color.temporal_{color}')).stroke($r('app.color.temporal_accent'))")
        emit(5, ".strokeWidth(1.5)")
        if wide:
            emit(3, "}.width('100%').height(8)")
        else:
            emit(3, "}.width(14).height('100%')")
        lines = face.row_lines[index] if face.row_lines else 1
        if dense:
            emit(3, "Row({ space: 8 }) {")
            text(4, time, 17, "accent", f".width({WIDE_LIST_TIME_WIDTH}).fontWeight(600)", 1)
            text(4, name, 16, "ink", ".layoutWeight(1).fontWeight(600)", lines)
            emit(3, "}.alignItems(VerticalAlign.Top)")
        else:
            emit(3, "Column({ space: 3 }) {")
            text(4, time, 19 if wide else 26 if first else 17, "accent", ".fontWeight(600)", 1)
            text(4, name, 14 if wide else 24 if first else 16, "ink", ".fontWeight(600)", lines)
            emit(3, "}.alignItems(HorizontalAlign.Start)")
        if face.row_lines:
            emit(3, ".layoutWeight(1)")
        if wide:
            emit(2, "}.layoutWeight(1).alignItems(HorizontalAlign.Start)")
        else:
            weight = face.row_weights[index] if face.row_weights else 1.25 if first else 1
            emit(2, f"}}.layoutWeight({weight}).width('100%')")
            emit(2, ".alignItems(VerticalAlign.Top)")
    emit(1, "}.layoutWeight(1).width('100%')")
    if wide:
        emit(1, ".alignItems(VerticalAlign.Center)")
    else:
        emit(1, ".padding({ top: 12 })")
