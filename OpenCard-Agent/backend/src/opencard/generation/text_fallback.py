"""Capacity-checked emphasis for small sets of static text fields."""

import json
import re
from collections import Counter
from dataclasses import dataclass

from opencard.contracts.base import Size
from opencard.contracts.card import CardSpec
from opencard.contracts.display import DisplayTargets
from opencard.contracts.layout import Column, FieldText, LiteralText, Text, Variant

from .entries import LABELS as ENTRY_LABELS
from .typography import estimated_lines

INSETS: dict[Size, int] = {"2x2": 12, "2x4": 16, "4x4": 20}
TITLE_FP: dict[Size, int] = {"2x2": 13, "2x4": 14, "4x4": 14}
DENSE_FONTS: dict[Size, tuple[int, int]] = {"2x2": (13, 12), "2x4": (15, 12), "4x4": (21, 15)}
DENSE_WIDE_VERTICAL = 12
QUOTED_BOOK = re.compile(r"《[\u3400-\u9fff]{2,30}》")
CLOCK = re.compile(r"(\D*)((?:[01][0-9]|2[0-3]):[0-5][0-9])(\D*)")

NEEDS_LABEL = re.compile(
    r"(?:[0-2]?\d:[0-5]\d|(?:周|星期)[一二三四五六日天]|"
    r"(?:必须|请|需|应)佩戴|由.+提供)[。！]?"
)


@dataclass(frozen=True)
class TextField:
    label: str
    value: str
    explicit_label: bool = False

    @property
    def needs_label(self) -> bool:
        return self.explicit_label or NEEDS_LABEL.fullmatch(self.value) is not None

    @property
    def contextual_value(self) -> str:
        if self.needs_label:
            return f"{self.label}  {self.value}"
        return self.value


@dataclass(frozen=True)
class TextFallback:
    title: str
    focus: TextField
    extra: tuple[TextField, ...]
    split: bool
    clock: tuple[str, str, str] | None
    width: float
    tied_focus: TextField | None = None
    dense_lines: tuple[int, ...] = ()
    dense_fonts: tuple[int, int] | None = None


def text_fallback(card: CardSpec, variant: Variant, targets: DisplayTargets) -> TextFallback | None:
    if card.actions or not isinstance(variant.root, Column) or variant.root.style:
        return None
    size = variant.size
    profiles = [profile for profile in targets.profiles if profile.size == size]
    if not profiles:
        return None
    width = min(p.width_vp for p in profiles) - 2 * INSETS[size]
    height = min(p.height_vp for p in profiles) - 2 * INSETS[size]
    if estimated_lines(card.title, TITLE_FP[size], width) != 1:
        return None
    information = {item.id: item for item in card.information}
    labels = {field.id: field.label for field in card.data.fields}
    primary: list[TextField] = []
    extras: list[TextField] = []
    seen: set[str] = set()
    headings = 0
    first_is_primary = False
    nodes = variant.root.children
    explicit_labels = set()
    for index, node in enumerate(nodes):
        if not isinstance(node, Text) or node.action_id:
            return None
        if isinstance(node.value, LiteralText):
            if node.information_id:
                return None
            if node.value.literal == card.title:
                if headings:
                    return None
                headings += 1
            else:
                adjacent = [
                    other.value.field
                    for other in nodes[max(0, index - 1) : index + 2]
                    if isinstance(other, Text)
                    and isinstance(other.value, FieldText)
                    and labels[other.value.field] == node.value.literal
                ]
                if len(adjacent) != 1 or adjacent[0] in explicit_labels:
                    return None
                explicit_labels.add(adjacent[0])
            continue
        assert isinstance(node.value, FieldText)
        field_id = node.value.field
        item = information.get(node.information_id or "")
        value = card.data.sample[field_id]
        if (
            item is None
            or item.field_ids != [field_id]
            or field_id in seen
            or not isinstance(value, str)
            or not value.strip()
        ):
            return None
        if not seen:
            first_is_primary = item.priority == "primary"
        seen.add(field_id)
        row = TextField(labels[field_id], value)
        (primary if item.priority == "primary" else extras).append(row)

    explicit_names = {labels[field] for field in explicit_labels}
    value_counts = Counter(row.value for row in (*primary, *extras))
    shared_values = {value for value, count in value_counts.items() if count > 1}

    def with_context(row: TextField) -> TextField:
        return TextField(
            row.label, row.value, row.label in explicit_names or row.value in shared_values
        )

    primary = [with_context(row) for row in primary]
    extras = [with_context(row) for row in extras]
    # The fallback always displays card.title, so an unlabeled copy adds no information.
    extras = [row for row in extras if row.value != card.title or row.needs_label]
    entry_card = any(labels[identity] in ENTRY_LABELS for identity in seen)
    # Entry cards keep sequence, including when the final renderer is text-only.
    if entry_card and (not first_is_primary or len(primary) != 1):
        return None
    normal = _plan_text(card.title, size, width, height, primary, extras)
    if normal or not (entry_card or shared_values):
        return normal
    if len(primary) != 1 or len(extras) > 3:
        return None
    focus = primary[0]
    if size == "2x4":
        height += 2 * (INSETS[size] - DENSE_WIDE_VERTICAL)
    fp = (12, 12) if shared_values and size == "2x2" else DENSE_FONTS[size]
    counts: list[int] = []
    used_height = TITLE_FP[size] * 1.3 + 10
    for index, row in enumerate((focus, *extras)):
        font = fp[int(index > 0)]
        count = estimated_lines(row.contextual_value, font, width - 4)
        if count is None or count > 4:
            return None
        counts.append(count)
        used_height += 1.3 * font * count + (3 if size != "4x4" else 8)
    if used_height > height:
        return None
    return TextFallback(
        card.title,
        focus,
        tuple(extras),
        False,
        None,
        width,
        dense_lines=tuple(counts),
        dense_fonts=fp,
    )


def _plan_text(
    title: str,
    size: Size,
    width: float,
    height: float,
    primary: list[TextField],
    extras: list[TextField],
) -> TextFallback | None:
    def fits(text: str, fp: int, max_lines: int, available: float = width) -> bool:
        return (estimated_lines(text, fp, available) or max_lines + 1) <= max_lines

    if len(primary) == 2 and len(extras) <= 1:
        minimum_height = {"2x2": 108, "2x4": 100, "4x4": 253}[size]
        if height < minimum_height or any(not fits(row.contextual_value, 12, 1) for row in extras):
            return None
        split = size == "2x4" and all(
            fits(row.value, 17, 2, (width - 22) / 2)
            and (not row.needs_label or fits(row.label, 11, 1, (width - 22) / 2))
            for row in primary
        )
        fp = {"2x2": 15, "2x4": 15, "4x4": 24}[size]
        if not split:
            for row in primary:
                labeled = row.needs_label
                limit = 1 if size == "2x4" or (size == "2x2" and labeled) else 2
                if not fits(row.value, fp, limit) or (labeled and not fits(row.label, 11, 1)):
                    return None
        return TextFallback(title, primary[0], tuple(extras), split, None, width, primary[1])

    if len(primary) != 1 or not 1 <= len(extras) <= 3:
        return None
    focus = primary[0]
    match = CLOCK.fullmatch(focus.value)
    clock = (match[1], match[2], match[3]) if match else None
    needs_label = focus.needs_label
    if needs_label and not fits(focus.label, 12, 1):
        return None
    split = False
    if size == "2x2":
        if (
            height < 108
            or not fits(focus.value, 15, 1 if needs_label or len(extras) == 3 else 2)
            or any(not fits(row.contextual_value, 12, 1) for row in extras)
        ):
            return None
    elif size == "2x4":
        if height < 100:
            return None
        left = width * (0.54 if clock else 0.56) - 12
        right = width * (0.46 if clock else 0.44) - 12
        if clock:
            split = (
                fits(extras[0].contextual_value, 19, 2, left)
                and fits(focus.label, 12, 1, right)
                and fits(focus.value, 14, 1, right)
                and all(fits(row.contextual_value, 13, 1, right) for row in extras[1:])
            )
        else:
            split = (
                fits(focus.label, 12, 1, left)
                and fits(focus.value, 20, 2, left)
                and all(fits(row.contextual_value, 13, 1, right) for row in extras)
            )
        if not split and (
            not fits(focus.value, 17, 1)
            or any(not fits(row.contextual_value, 13, 1) for row in extras)
        ):
            return None
    else:
        if (
            height < 253
            or not fits(focus.label, 13, 1)
            or any(
                not fits(row.label, 13, 1, width * 0.28)
                or not fits(row.value, 15, 2, width * 0.72 - 8)
                for row in extras
            )
        ):
            return None
        if clock and not fits(extras[0].value, 24, 2):
            clock = None
        if clock and not fits(focus.value, 47, 1):
            # The clock is large while its prefixes/suffixes remain body-sized.
            prefix, value, suffix = clock
            if not fits(value, 47, 1, width * 0.62) or not fits(
                prefix + suffix, 14, 1, width * 0.38
            ):
                clock = None
        if not clock and not fits(focus.value, 27, 2):
            return None
    return TextFallback(title, focus, tuple(extras), split, clock, width)


def _book_display(field: TextField, fp: int, width: float) -> str:
    value = field.value
    if (
        field.label != "书名"
        or not QUOTED_BOOK.fullmatch(value)
        or estimated_lines(value, fp, width) != 2
    ):
        return value
    middle = (len(value) + 1) // 2
    first, second = value[:middle], value[middle:]
    if estimated_lines(first, fp, width) == estimated_lines(second, fp, width) == 1:
        return first + "\n" + second
    return value


def emit_text_fallback(plan: TextFallback, size: Size, level: int) -> list[str]:
    lines: list[str] = []

    def emit(depth: int, value: str) -> None:
        lines.append("  " * (level + depth) + value)

    def text(depth: int, value: str, fp: int, color: str, weight: int, limit: int = 1) -> None:
        emit(depth, f"Text({json.dumps(value)}).fontSize({fp}).fontWeight({weight})")
        emit(depth + 1, f".fontColor($r('app.color.fallback_{color}')).maxLines({limit})")

    def details(depth: int, fp: int) -> None:
        for item in plan.extra:
            text(depth, item.contextual_value, fp, "secondary", 500)

    def close_card() -> None:
        emit(
            0,
            "}.width('100%').height('100%').alignItems(HorizontalAlign.Start)"
            ".justifyContent(FlexAlign.SpaceBetween)",
        )
        inset = INSETS[size]
        if plan.dense_lines and size == "2x4":
            emit(
                0,
                f".padding({{ left: {inset}, right: {inset}, top: {DENSE_WIDE_VERTICAL}, "
                f"bottom: {DENSE_WIDE_VERTICAL} }})",
            )
        else:
            emit(0, f".padding({inset})")
        emit(0, ".borderRadius(18).clip(true)")
        emit(0, ".backgroundColor($r('app.color.fallback_background'))")

    if plan.dense_lines:
        emit(0, "Column() {")
        text(1, plan.title, TITLE_FP[size], "secondary", 600)
        emit(1, f"Column({{ space: {3 if size != '4x4' else 8} }}) {{")
        font = plan.dense_fonts or DENSE_FONTS[size]
        for index, (row, count) in enumerate(
            zip((plan.focus, *plan.extra), plan.dense_lines, strict=True)
        ):
            text(
                2,
                row.contextual_value,
                font[int(index > 0)],
                "accent" if index == 0 else "title",
                650 if index == 0 else 500,
                count,
            )
            emit(2, ".width('100%')")
        emit(1, "}.width('100%').layoutWeight(1).alignItems(HorizontalAlign.Start)")
        emit(1, ".justifyContent(FlexAlign.Center)")
        close_card()
        return lines

    if plan.tied_focus:
        emit(0, "Column() {")
        text(1, plan.title, TITLE_FP[size], "secondary", 600)
        wide = plan.split
        group = "Row" if wide else "Column"
        emit(1, f"{group}() {{")
        for index, entry in enumerate((plan.focus, plan.tied_focus)):
            if index:
                emit(
                    2,
                    "Divider().strokeWidth(1).color($r('app.color.fallback_rule'))"
                    + (".vertical(true).height(45)" if wide else ".width('100%')"),
                )
            emit(2, "Column({ space: 2 }) {")
            if entry.needs_label:
                text(3, entry.label, 11, "secondary", 600)
            fp = 17 if wide else {"2x2": 15, "2x4": 15, "4x4": 24}[size]
            text(3, entry.value, fp, "title", 700, 2)
            emit(2, "}.layoutWeight(1).alignItems(HorizontalAlign.Start)")
            if wide:
                side = "right" if index == 0 else "left"
                emit(2, f".padding({{ {side}: 10 }})")
            else:
                emit(2, ".width('100%').justifyContent(FlexAlign.Center)")
        emit(1, "}.width('100%').layoutWeight(1)")
        if wide:
            emit(1, ".alignItems(VerticalAlign.Center)")
        for entry in plan.extra:
            text(1, entry.contextual_value, 12, "secondary", 500)
        close_card()
        return lines

    focus = plan.focus
    needs_label = focus.needs_label

    emit(0, "Column() {")
    feature = (
        size == "4x4" and plan.clock and len(plan.extra) == 2 and not plan.extra[0].needs_label
    )
    compact_book = None
    if size == "2x2":
        if focus.label == "书名" and not needs_label:
            compact_book = focus
        elif (
            plan.clock
            and plan.extra[0].label == "书名"
            and not plan.extra[0].needs_label
            and not needs_label
            and estimated_lines(focus.value, 15, plan.width) == 1
        ):
            compact_book = plan.extra[0]
    if compact_book:
        emit(1, "Column({ space: 5 }) {")
        text(2, plan.title, TITLE_FP[size], "secondary", 600)
        color = "accent" if compact_book == focus else "title"
        text(2, _book_display(compact_book, 15, plan.width), 15, color, 650, 2)
        emit(1, "}.width('100%').alignItems(HorizontalAlign.Start)")
    elif feature:
        emit(1, "Column({ space: 6 }) {")
        text(2, plan.title, TITLE_FP[size], "secondary", 600)
        text(2, plan.extra[0].value, 24, "title", 650, 2)
        emit(1, "}.width('100%').alignItems(HorizontalAlign.Start)")
    else:
        text(1, plan.title, TITLE_FP[size], "secondary", 600)
    if compact_book:
        emit(1, "Column({ space: 4 }) {")
        if compact_book != focus:
            text(2, focus.value, 15, "accent", 650, 2)
        for item in plan.extra:
            if item != compact_book:
                text(2, item.contextual_value, 12, "secondary", 500)
        emit(1, "}.width('100%').alignItems(HorizontalAlign.Start)")
    elif size == "2x2":
        emit(1, "Column({ space: 3 }) {")
        if needs_label:
            text(2, focus.label, 12, "secondary", 600)
        text(2, focus.value, 15, "accent", 700, 2)
        emit(1, "}.width('100%').alignItems(HorizontalAlign.Start)")
        emit(1, "Column({ space: 3 }) {")
        details(2, 12)
        emit(1, "}.width('100%').alignItems(HorizontalAlign.Start)")
    elif size == "2x4" and plan.split:
        emit(1, "Row({ space: 12 }) {")
        emit(2, "Column({ space: 4 }) {")
        if plan.clock:
            first = plan.extra[0]
            value = _book_display(first, 19, plan.width * 0.54 - 12)
            text(
                3,
                first.contextual_value if first.needs_label else value,
                19,
                "title",
                650,
                2,
            )
        else:
            text(3, focus.label, 12, "secondary", 600)
            value = _book_display(focus, 20, plan.width * 0.56 - 12)
            text(3, value, 20, "accent", 700, 2)
        emit(2, f"}}.layoutWeight({54 if plan.clock else 56}).alignItems(HorizontalAlign.Start)")
        emit(
            2,
            "Divider().vertical(true).height(50).strokeWidth(1).color($r('app.color.fallback_rule'))",
        )
        emit(2, "Column({ space: 5 }) {")
        if plan.clock:
            text(3, focus.label, 12, "secondary", 600)
            text(3, focus.value, 14, "accent", 700)
            for item in plan.extra[1:]:
                text(3, item.contextual_value, 13, "secondary", 500)
        else:
            details(3, 13)
        emit(2, f"}}.layoutWeight({46 if plan.clock else 44}).alignItems(HorizontalAlign.Start)")
        emit(1, "}.width('100%').layoutWeight(1).alignItems(VerticalAlign.Center)")
    elif size == "2x4":
        emit(1, "Column({ space: 4 }) {")
        if needs_label:
            text(2, focus.label, 12, "secondary", 600)
        text(2, focus.value, 17, "accent", 700)
        details(2, 13)
        emit(1, "}.width('100%').alignItems(HorizontalAlign.Start)")
    else:
        emit(1, "Column({ space: 5 }) {")
        text(2, focus.label, 13, "secondary", 600)
        if plan.clock:
            emit(2, "Text() {")
            for part, fp in zip(plan.clock, (14, 47, 14), strict=True):
                if part:
                    emit(3, f"Span({json.dumps(part)}).fontSize({fp}).fontWeight(650)")
                    emit(4, ".fontColor($r('app.color.fallback_accent'))")
            emit(2, "}.maxLines(1)")
        else:
            text(2, _book_display(focus, 27, plan.width), 27, "accent", 700, 2)
        emit(1, "}.width('100%').alignItems(HorizontalAlign.Start)")
        emit(1, "Column({ space: 9 }) {")
        for item in plan.extra[int(bool(feature)) :]:
            emit(2, "Divider().strokeWidth(1).color($r('app.color.fallback_rule'))")
            emit(2, "Row({ space: 8 }) {")
            text(3, item.label, 13, "secondary", 600)
            emit(3, ".layoutWeight(28)")
            text(3, item.value, 15, "title", 600, 2)
            emit(3, ".layoutWeight(72).textAlign(TextAlign.End)")
            emit(2, "}.width('100%').alignItems(VerticalAlign.Center)")
        emit(1, "}.width('100%')")
    close_card()
    return lines
