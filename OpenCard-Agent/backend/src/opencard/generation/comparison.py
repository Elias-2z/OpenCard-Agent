"""Compare two explicitly bound measurements with matching units."""

import json
import math
import re
from dataclasses import dataclass

from opencard.contracts import CardSpec
from opencard.contracts.base import Size
from opencard.contracts.display import DisplayTargets
from opencard.contracts.layout import Column, FieldText, LiteralText, Text, Variant

from .entries import ENTRY_PADDING, HEADER_FP, _width
from .metric import PERIOD_LABEL, metric_parts

DURATION = re.compile(r"([0-9]+)( ?小时) ?([0-5]?[0-9])( ?分)")
COMPARISON = re.compile(r"对照|对比|比较")
PERIOD = re.compile(r"周|月|年|日|天")


@dataclass(frozen=True)
class Measure:
    label: str
    raw: str
    parts: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class Comparison:
    title: str
    main: Measure
    reference: Measure
    details: tuple[Measure, ...]
    emphasize_main: bool


def parse_measure(label: str, raw: str) -> Measure | None:
    if not label or label != label.strip() or any(ord(c) < 32 for c in label + raw):
        return None
    if duration := DURATION.fullmatch(raw):
        hour, hour_unit, minute, minute_unit = duration.groups()
        return Measure(label, raw, ((hour, hour_unit), (minute, minute_unit)))
    if parts := metric_parts(raw):
        return Measure(label, raw, (parts,))
    return None


def _units(value: Measure) -> tuple[str, ...]:
    return tuple(unit.strip() for _, unit in value.parts)


def _period_from_label(title: str, label: str) -> str | None:
    if match := PERIOD_LABEL.match(label):
        topic = label[match.end() :].strip()
        if topic in {"", "数值", "金额", "总额"} or (len(topic) >= 2 and title.endswith(topic)):
            return match[0]
    return None


def comparison_focus_field(card: CardSpec, variant: Variant, plan: Comparison) -> str | None:
    if variant.size != "2x2" or not isinstance(variant.root, Column):
        return None
    bindings = [
        node.value.field
        for node in variant.root.children
        if isinstance(node, Text) and isinstance(node.value, FieldText)
    ]
    if len(bindings) != 1:
        return None
    field_id = bindings[0]
    label = next(field.label for field in card.data.fields if field.id == field_id)
    value = card.data.sample[field_id]
    if not isinstance(value, str):
        return None
    period = _period_from_label(card.title, label)
    if label == "对照数值":
        period, separator, value = value.partition(" · ")
        if not separator:
            return None
    if period == plan.main.label and "".join(value.split()) == "".join(plan.main.raw.split()):
        return field_id
    return None


def comparison(card: CardSpec, variant: Variant) -> Comparison | None:
    if not COMPARISON.search(card.intent) or not isinstance(variant.root, Column):
        return None
    labels = {field.id: field.label for field in card.data.fields}
    information = {info.id: info for info in card.information}
    values: dict[str, tuple[Measure, bool]] = {}
    details = []
    section_captions: list[str] = []
    detail_periods = set(re.findall(rf"({PERIOD_LABEL.pattern})(?:明细|分项)", card.intent))
    nodes = [
        node
        for child in variant.root.children
        for node in (
            child.children
            if isinstance(child, Column)
            and child.style is None
            and child.information_id is None
            and child.action_id is None
            else [child]
        )
    ]
    for index, node in enumerate(nodes):
        if not isinstance(node, Text) or node.action_id:
            return None
        if isinstance(node.value, LiteralText):
            literal = node.value.literal
            if (
                not node.information_id
                and variant.size == "4x4"
                and (match := PERIOD_LABEL.match(literal))
                and literal[match.end() :].strip() in {"明细", "分项"}
            ):
                section_captions.append(match[0])
                continue
            if node.information_id or (
                literal != card.title
                and not any(
                    isinstance(other, Text)
                    and isinstance(other.value, FieldText)
                    and (
                        literal == labels[other.value.field]
                        or labels[other.value.field].startswith(literal)
                        and PERIOD_LABEL.fullmatch(literal)
                        or (label_match := PERIOD_LABEL.match(labels[other.value.field]))
                        and literal == labels[other.value.field][label_match.end() :].strip()
                    )
                    for other in nodes[max(0, index - 1) : index + 2]
                )
            ):
                return None
            continue
        if not isinstance(node.value, FieldText):
            return None
        info = information.get(node.information_id or "")
        if info is None or info.field_ids != [node.value.field]:
            return None
        field = node.value.field
        raw = card.data.sample.get(field)
        if not isinstance(raw, str):
            return None
        parts = raw.split(" · ")
        label = labels.get(field, "")
        period_label = _period_from_label(card.title, label) if len(parts) == 1 else None
        if (label == "对照数值" and len(parts) == 2) or period_label:
            measure = parse_measure(*(parts if period_label is None else (period_label, raw)))
            if measure is None:
                return None
            if previous := values.get(measure.label):
                if "".join(previous[0].raw.split()) != "".join(measure.raw.split()):
                    return None
                values[measure.label] = (previous[0], previous[1] or info.priority == "primary")
            else:
                values[measure.label] = (measure, info.priority == "primary")
        elif variant.size == "4x4":
            if label == "对照明细" and len(parts) == 3:
                period, name, amount = parts
            elif (
                len(parts) == 2
                and (match := PERIOD_LABEL.match(label))
                and label[match.end() :].strip() in {"明细", "分项"}
            ):
                period = match[0]
                name, amount = parts
            elif info.label == "对照明细" and len(parts) == 1:
                period, name, amount = "", label, raw
            elif len(parts) == 1:
                prefix, separator, name = label.partition("·")
                prefix = prefix.strip()
                period = prefix.removesuffix("分项").removesuffix("明细")
                if separator and prefix != period and PERIOD_LABEL.fullmatch(period):
                    name = name.strip()
                elif (
                    not separator
                    and (match := PERIOD_LABEL.match(label))
                    and (name := label[match.end() :].strip())
                    and re.search(r"明细|分项", card.intent)
                    and (
                        name in card.intent
                        or info.label in {f"{match[0]}明细{name}", f"{match[0]}分项{name}"}
                    )
                ):
                    period = match[0]
                elif (
                    not separator
                    and len(detail_periods) == 1
                    and info.required_in == ["4x4"]
                    and not PERIOD_LABEL.match(label)
                ):
                    (period,) = detail_periods
                    if info.label not in {
                        label,
                        f"{label}明细",
                        f"{period}{label}",
                        f"{period}明细{label}",
                        f"{period}分项{label}",
                    }:
                        return None
                    name = label
                else:
                    return None
                amount = raw
            else:
                return None
            detail = parse_measure(name, amount)
            if detail is None:
                return None
            details.append((period, detail))
        else:
            return None
    if len(values) != 2:
        return None
    (main, main_primary), (reference, ref_primary) = values.values()
    if ref_primary and not main_primary:
        main, reference = reference, main
        main_primary, ref_primary = ref_primary, main_primary
    if main.label == reference.label or _units(main) != _units(reference):
        return None
    if section_captions and (not details or set(section_captions) != {main.label}):
        return None
    kinds = [PERIOD.search(value.label) for value in (main, reference)]
    if kinds[0] and kinds[1] and kinds[0][0].replace("天", "日") != kinds[1][0].replace("天", "日"):
        return None
    unscoped = [row.label for period, row in details if not period]
    if unscoped and not any(
        ("明细" in clause or "分项" in clause)
        and main.label in clause
        and reference.label not in clause
        and all(name in clause.split(main.label, 1)[1] for name in unscoped)
        for clause in re.split(r"[，。；;]", card.intent)
    ):
        return None
    if any(
        (period and period != main.label) or _units(detail) != _units(main)
        for period, detail in details
    ):
        return None
    return Comparison(
        card.title,
        main,
        reference,
        tuple(row for _, row in details),
        main_primary and not ref_primary,
    )


def fonts(plan: Comparison, size: Size) -> tuple[int, int]:
    emphasized = plan.emphasize_main
    long_unit = any(len(unit) >= 3 for unit in _units(plan.main))
    if emphasized and long_unit and size in ("2x2", "2x4"):
        return (21, 12) if size == "2x2" else (28, 20)
    if not emphasized:
        even = {"2x2": 19, "2x4": 25, "4x4": 32}[size]
        return even, even
    return {"2x2": (27, 13), "2x4": (32, 22), "4x4": (41, 25)}[size]


def measure_width(value: Measure, font: int) -> float:
    return sum(
        sum(0.36 if char == "." else 0.64 for char in number) * font + _width(unit, 11)
        for number, unit in value.parts
    )


def compact_reference(value: Measure) -> str:
    amount = "".join(number + unit.strip() for number, unit in value.parts)
    gap = "" if any(len(unit) >= 3 for unit in _units(value)) else " "
    return f"{value.label}{gap}{amount}"


def _standard_fits(plan: Comparison, size: Size, width: float, height: float) -> bool:
    main_fp, ref_fp = fonts(plan, size)
    main = max(measure_width(plan.main, main_fp), _width(plan.main.label, 12))
    reference = max(measure_width(plan.reference, ref_fp), _width(plan.reference.label, 12))
    used = HEADER_FP[size] * 1.3 + 6
    if size == "2x4":
        used += 18 + max(main_fp, ref_fp) * 1.3
        required = main + reference + 29
    elif size == "2x2" and plan.emphasize_main:
        used += 18 + main_fp * 1.3 + 18
        required = max(main, _width(compact_reference(plan.reference), 12))
    else:
        used += 36 + 1.3 * (main_fp + ref_fp)
        required = max(main, reference)
        if size == "4x4":
            required = max(
                main, measure_width(plan.reference, ref_fp) + _width(plan.reference.label, 12) + 12
            )
    if plan.details:
        used += 24 + 23 * len(plan.details)
        required = max(
            required, *(_width(row.label, 14) + _width(row.raw, 14) + 10 for row in plan.details)
        )
        required = max(required, _width(plan.main.label + "明细", 12))
    return max(required, _width(plan.title, HEADER_FP[size])) <= width and used <= height


@dataclass(frozen=True)
class StackedComparison:
    main_fp: int
    reference_fp: int


def comparison_layout(
    plan: Comparison, size: Size, targets: DisplayTargets
) -> bool | StackedComparison:
    profiles = [target for target in targets.profiles if target.size == size]
    if not profiles:
        return False
    x, y = ENTRY_PADDING[size]
    width = min(profile.width_vp for profile in profiles) - 2 * x
    height = min(profile.height_vp for profile in profiles) - 2 * y
    if _standard_fits(plan, size, width, height):
        return True
    if len(plan.main.parts) != 1 or len(plan.reference.parts) != 1:
        return False

    # Each reading gets a full-width row. On the compact card, its period and
    # unit sit immediately above it so the exact number can occupy the full line.
    used = HEADER_FP[size] * 1.3 + 6
    remaining_width = width
    compact = size == "2x2"
    caption_fp = 11 if compact else 12
    if _width(plan.title, HEADER_FP[size]) > width:
        return False
    captions = [stacked_caption(row) for row in (plan.main, plan.reference)]
    caption_width = max(_width(caption, caption_fp) for caption in captions)
    if compact:
        if caption_width > width:
            return False
        used += 2 * (14 + 2) + 5
    else:
        remaining_width -= caption_width + 12
        used += 6
    main_font, ref_font = {"2x2": (17, 15), "2x4": (23, 19), "4x4": (36, 26)}[size]
    if not plan.emphasize_main:
        main_font = ref_font
    fitted: list[int] = []
    minimum = {"2x2": 13, "2x4": 16, "4x4": 21}[size]
    for entry, preferred in ((plan.main, main_font), (plan.reference, ref_font)):
        number = entry.parts[0][0]
        advance = sum(0.36 if char == "." else 0.64 for char in number)
        fp = min(preferred, math.floor((remaining_width - 2) / advance))
        if fp < minimum:
            return False
        fitted.append(fp)
    if not plan.emphasize_main:
        fitted = [min(fitted)] * 2
    used += sum(max(font * 1.3, caption_fp * 1.3) for font in fitted)
    if plan.details:
        used += 24 + 23 * len(plan.details)
        if any(_width(row.label, 14) + _width(row.raw, 14) + 10 > width for row in plan.details):
            return False
        if _width(plan.main.label + "明细", 12) > width:
            return False
    return StackedComparison(fitted[0], fitted[1]) if used <= height else False


def stacked_caption(entry: Measure) -> str:
    return f"{entry.label} · {entry.parts[0][1].strip()}"


def comparison_fits(plan: Comparison, size: Size, targets: DisplayTargets) -> bool:
    return bool(comparison_layout(plan, size, targets))


def emit_comparison(
    plan: Comparison, size: Size, level: int, stacked: StackedComparison | None = None
) -> list[str]:
    lines: list[str] = []

    def emit(depth: int, line: str) -> None:
        lines.append("  " * (level + depth) + line)

    def text(depth: int, value: str, font: int, color: str, style: str = "") -> None:
        emit(depth, f"Text({json.dumps(value, ensure_ascii=True)}).fontSize({font})")
        emit(depth + 1, f".fontColor($r('app.color.{color}')).maxLines(1){style}")

    def group(depth: int, entry: Measure, font: int, main: bool) -> None:
        inline = size == "4x4" and not main
        emit(depth, "Row({space: 12}) {" if inline else "Column({space: 2}) {")
        text(depth + 1, entry.label, 12, "card_entry_secondary")
        emit(depth + 1, "Text() {")
        for number, unit in entry.parts:
            emit(depth + 2, f"Span({json.dumps(number, ensure_ascii=True)}).fontSize({font})")
            emit(depth + 3, ".fontWeight(600)")
            emit(depth + 2, f"Span({json.dumps(unit, ensure_ascii=True)}).fontSize(11)")
        color = "card_accent" if main or not plan.emphasize_main else "card_entry_text"
        emit(depth + 1, f"}}.maxLines(1).fontColor($r('app.color.{color}'))")
        alignment = "VerticalAlign.Bottom" if inline else "HorizontalAlign.Start"
        emit(depth, f"}}.alignItems({alignment})")

    main_fp, ref_fp = fonts(plan, size)
    emit(0, "Column() {")
    text(1, plan.title, HEADER_FP[size], "card_entry_secondary", ".fontWeight(FontWeight.Bold)")
    if stacked:
        compact = size == "2x2"
        emit(1, "Column({ space: 5 }) {")
        for entry, fp, main in (
            (plan.main, stacked.main_fp, True),
            (plan.reference, stacked.reference_fp, False),
        ):
            if compact:
                emit(2, "Column({ space: 2 }) {")
            else:
                emit(2, "Row({ space: 12 }) {")
            text(3, stacked_caption(entry), 11 if compact else 12, "card_entry_secondary")
            color = "card_accent" if main or not plan.emphasize_main else "card_entry_text"
            text(3, entry.parts[0][0], fp, color, ".fontWeight(600)")
            if compact:
                emit(2, "}.width('100%').alignItems(HorizontalAlign.Start)")
            else:
                emit(2, "}.width('100%').justifyContent(FlexAlign.SpaceBetween)")
    else:
        row = size == "2x4"
        emit(1, "Column({space: 8}) {")
        if row:
            emit(2, "Row({space: 14}) {")
        depth = 3 if row else 2
        group(depth, plan.main, main_fp, True)
        if row:
            emit(
                depth, "Divider().vertical(true).height(42).color($r('app.color.card_entry_rule'))"
            )
        if size == "2x2" and plan.emphasize_main:
            text(2, compact_reference(plan.reference), 12, "card_entry_secondary")
        else:
            group(depth, plan.reference, ref_fp, False)
        if row:
            emit(2, "}.width('100%').alignItems(VerticalAlign.Bottom)")
    emit(1, "}.width('100%').layoutWeight(1)")
    emit(1, ".alignItems(HorizontalAlign.Start).justifyContent(FlexAlign.Center)")
    if plan.details:
        emit(1, "Divider().color($r('app.color.card_entry_rule'))")
        emit(1, "Column({space: 7}) {")
        text(2, plan.main.label + "明细", 12, "card_entry_secondary")
        for detail in plan.details:
            emit(2, "Row({space: 8}) {")
            text(3, detail.label, 14, "card_entry_text", ".layoutWeight(1)")
            text(3, detail.raw, 14, "card_entry_text", ".fontWeight(600)")
            emit(2, "}.width('100%')")
        emit(1, "}.padding({top: 8}).width('100%').alignItems(HorizontalAlign.Start)")
    emit(0, "}.width('100%').alignItems(HorizontalAlign.Start)")
    return lines
