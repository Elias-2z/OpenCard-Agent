"""Reading progress presentation for capacity-checked card sizes."""

import json
import re
from dataclasses import dataclass

from opencard.contracts.base import Size
from opencard.contracts.card import CardSpec
from opencard.contracts.display import DisplayTargets
from opencard.contracts.external import EXTERNAL_PROGRESS_ID, EXTERNAL_SNAPSHOT_LABEL
from opencard.contracts.layout import Column, FieldText, LiteralText, Text, Variant

from .reading_progress import page_counts
from .typography import estimated_lines

READING_INSETS: dict[Size, tuple[int, int]] = {"2x2": (13, 13), "2x4": (16, 12), "4x4": (20, 19)}
TITLE_FP: dict[Size, int] = {"2x2": 17, "2x4": 20, "4x4": 27}
PERCENT_FP: dict[Size, int] = {"2x2": 0, "2x4": 26, "4x4": 63}
TONIGHT = re.compile(r"今晚读\s*([0-9]+)\s*页")
PAGE_COUNT = re.compile(r"([0-9]{1,9})\s*页")
ACTIVITY_COUNT = re.compile(
    r"(?:已(?:训练|完成|学习|打卡|坚持|审核)\s*)?([0-9]{1,9})\s*[/／]\s*"
    r"([0-9]{1,9})\s*(天|页|项|次|组|节|章|公里|份)"
)
EXTERNAL_COUNT = re.compile(r"([0-9]{1,9})/([0-9]{1,9})(元|步|天|页|项|次|组|节|章|公里|份)?")
ACTIVITY_LABELS = frozenset(
    ("训练进度", "打卡进度", "学习进度", "项目进度", "任务进度", "完成进度", "审核进度")
)
COMPLETED_LABELS = {"已完成", "已训练", "已审核", "已审完"}
TOTAL_LABELS = {"训练周期", "总天数", "总量", "本月目标", "报名材料总量", "报名材料总数"}
REMAINING_LABELS = {"剩余天数", "剩余", "待审核", "未审核"}
ReadingFields = tuple[str, str, str] | tuple[str, str, str, str]


@dataclass(frozen=True)
class ReadingFace:
    heading: str
    book: str
    current: str
    total: str
    goal: str
    ratio: tuple[int, int]
    percent: str
    percent_fp: int
    tonight_pages: str | None
    book_lines: int
    goal_lines: int
    count_separate: bool
    unit: str = "页"


def reading_page_counts(card: CardSpec, fields: ReadingFields) -> tuple[str, str] | None:
    value = card.data.sample.get(fields[1])
    if len(fields) == 3:
        return page_counts(value)
    total = card.data.sample.get(fields[3])
    if isinstance(value, str) and isinstance(total, str):
        current_match = PAGE_COUNT.fullmatch(value.strip())
        total_match = PAGE_COUNT.fullmatch(total.strip())
        if current_match and total_match:
            return page_counts(f"{current_match[1]}/{total_match[1]}页")
    return None


def reading_face(
    card: CardSpec,
    size: Size,
    targets: DisplayTargets,
    fields: ReadingFields,
) -> ReadingFace | None:
    book, goal = (card.data.sample.get(fields[index]) for index in (0, 2))
    if not isinstance(book, str) or not isinstance(goal, str):
        return None
    pages = reading_page_counts(card, fields)
    if pages is None:
        return None
    return _progress_face(card.title, book, goal, pages, "页", size, targets)


def activity_progress_face(
    card: CardSpec, variant: Variant, targets: DisplayTargets
) -> ReadingFace | None:
    root = variant.root
    if card.actions or not isinstance(root, Column) or root.style or root.action_id:
        return None
    fields = {field.id: field.label for field in card.data.fields}
    bound: dict[str, str] = {}
    captions: list[str] = []
    for node in root.children:
        if not isinstance(node, Text) or node.action_id:
            return None
        if isinstance(node.value, LiteralText):
            if node.value.literal != card.title:
                if node.information_id is not None:
                    return None
                captions.append(node.value.literal.strip())
        elif isinstance(node.value, FieldText):
            value = card.data.sample[node.value.field]
            if not isinstance(value, str) or node.value.field in bound:
                return None
            bound[node.value.field] = value

    information = {item.field_ids[0]: item for item in card.information if len(item.field_ids) == 1}
    candidates = []
    external = card.data.source.freshness_label == EXTERNAL_SNAPSHOT_LABEL
    for field, label in fields.items():
        if external and field == EXTERNAL_PROGRESS_ID and field in bound:
            candidates.append((field, EXTERNAL_COUNT.fullmatch(bound[field])))
        elif label.strip() in ACTIVITY_LABELS or (
            field in information and information[field].label.strip() in ACTIVITY_LABELS
        ):
            value = card.data.sample[field]
            if isinstance(value, str):
                candidates.append((field, ACTIVITY_COUNT.fullmatch(value.strip())))
    candidates = [candidate for candidate in candidates if candidate[0] in bound] or candidates
    if len(candidates) != 1 or (match := candidates[0][1]) is None:
        return None
    progress_field = candidates[0][0]
    heading = fields[progress_field]
    current, total, unit = match.groups()
    unit = unit or ""
    redundant_captions = {fields[field].strip() for field in bound} | {
        information[field].label.strip() for field in bound if field in information
    }
    redundant_captions.add("整体进度")
    if heading == "审核进度":
        detail = information[progress_field].label if progress_field in information else heading
        redundant_captions.update(
            ("已审核/总量", f"{detail}（{unit}）", f"{detail}（已审核/总量）")
        )
        if detail.endswith(heading):
            heading = detail
        captions = [re.sub(r"\s*/\s*", "/", caption) for caption in captions]
        redundant_captions.update(("已完成/总量", f"已完成/总量（{unit}）"))
    if any(caption not in redundant_captions for caption in captions):
        return None
    remaining = int(total) - int(current)
    if int(total) == 0 or remaining < 0:
        return None
    bound_labels = {fields[field] for field in bound}
    split_counts = progress_field not in bound
    if split_counts and not (bound_labels & COMPLETED_LABELS and bound_labels & TOTAL_LABELS):
        return None
    corroborating = {
        **dict.fromkeys(COMPLETED_LABELS, int(current)),
        **dict.fromkeys(TOTAL_LABELS, int(total)),
        **dict.fromkeys(REMAINING_LABELS, remaining),
    }
    if unit == "份" and fields[progress_field] == "审核进度":
        corroborating["报名材料"] = int(total)
    details: list[str] = []
    supplemental: list[str] = []
    for field, value in bound.items():
        if field == progress_field:
            continue
        label = fields[field]
        if label not in corroborating:
            supplemental.append(field)
            continue
        quantity = re.fullmatch(rf"([0-9]{{1,9}})\s*{re.escape(unit)}", value.strip())
        if quantity is None or corroborating.get(label) != int(quantity[1]):
            return None
        if label in {"剩余天数", "剩余"}:
            detail = f"剩余 {quantity[1]} {unit}"
            if detail not in details:
                details.append(detail)
        elif label in {"本月目标", "待审核", "未审核", "报名材料"}:
            details.append(f"{label} · {quantity[1]} {unit}")
    title = card.title
    if external and progress_field == EXTERNAL_PROGRESS_ID:
        # External snapshots may retain both the ratio and its source amounts.
        # Preserve every bound detail; the capacity check below decides whether
        # the native presentation fits instead of silently dropping fields.
        for detail_id in supplemental:
            label, value = fields[detail_id], bound[detail_id]
            details.append(value if label in value else f"{label} · {value}")
    elif supplemental:
        if split_counts:
            return None
        if (
            len(bound) != 3
            or len(supplemental) != 2
            or set(bound) != information.keys()
            or len(information) != len(card.information)
        ):
            return None
        if information[progress_field].priority != "primary" or any(
            information[field].priority == "primary" for field in supplemental
        ):
            return None
        main, detail_field = sorted(
            supplemental, key=lambda field: information[field].priority == "tertiary"
        )
        heading, title = card.title, bound[main]
        detail = bound[detail_field]
        label = information[detail_field].label
        details.append(detail if label in detail else f"{label} · {detail}")
    return _progress_face(
        heading, title, " · ".join(details), (current, total), unit, variant.size, targets
    )


def _progress_face(
    heading: str,
    book: str,
    goal: str,
    pages: tuple[str, str],
    unit: str,
    size: Size,
    targets: DisplayTargets,
) -> ReadingFace | None:
    profiles = [profile for profile in targets.profiles if profile.size == size]
    if not profiles:
        return None
    minimum_height = {"2x2": 132, "2x4": 132, "4x4": 293}[size]
    height = min(profile.height_vp for profile in profiles)
    if height < minimum_height:
        return None
    horizontal, vertical = READING_INSETS[size]
    width = min(profile.width_vp for profile in profiles) - 2 * horizontal
    available_height = height - 2 * vertical
    current, total = pages
    read, full = int(current), int(total)
    whole_percent, remainder = divmod(read * 100, full)
    percent = str(whole_percent)
    if remainder and whole_percent == 0:
        percent = "<1"
    elif remainder and whole_percent == 99:
        percent = ">99"
    count_width = len(current) * 11 + len(f" / {total} {unit}") * 8
    percent_fp = PERCENT_FP[size]
    percent_width = len(percent) * percent_fp * 0.65 + 20
    if size == "4x4" and len(percent) == 3 and count_width + percent_width + 8 > width:
        percent_fp = 56
        percent_width = len(percent) * percent_fp * 0.65 + 20
    title_width = width - percent_width - 8 if size == "2x4" else width
    goal_width = width - count_width - 8 if size == "2x4" else width
    book_lines = estimated_lines(book, TITLE_FP[size], title_width)
    goal_lines = estimated_lines(goal, 16 if size == "4x4" else 12, goal_width)
    if estimated_lines(heading, 13, width) != 1 or not book_lines or not goal_lines:
        return None
    count_separate = size == "4x4" and count_width + percent_width + 8 > width
    if count_width > width or (count_separate and percent_width > width):
        return None
    if size == "2x2" and (book_lines > 1 or goal_lines > 1):
        return None
    if size == "2x4":
        # Heading, title/percent row, track and page/goal row, plus minimum gaps.
        content_height = 17 + 4 + max(book_lines * 26, 34) + 8 + max(22, goal_lines * 16) + 4
        if book_lines > 2 or goal_lines > 2 or content_height > available_height:
            return None
    if size == "4x4":
        content_height = 17 + 4 + book_lines * 35 + 82 + 12 + 12 + 13 + max(34, goal_lines * 21)
        if count_separate:
            content_height += 26
        if book_lines > 2 or goal_lines > 2 or content_height > available_height:
            return None
    tonight = TONIGHT.fullmatch(goal)
    tonight_pages = tonight[1] if tonight and len(tonight[1]) * 17 + 90 <= width else None
    return ReadingFace(
        heading,
        book,
        current,
        total,
        goal,
        (read, full),
        percent,
        percent_fp,
        tonight_pages,
        book_lines,
        goal_lines,
        count_separate,
        unit,
    )


def emit_reading(face: ReadingFace, size: Size, level: int) -> list[str]:
    lines: list[str] = []

    def emit(depth: int, source: str) -> None:
        lines.append("  " * (level + depth) + source)

    def text(
        depth: int, value: str, font: int, color: str, weight: int = 400, max_lines: int = 1
    ) -> None:
        emit(depth, f"Text({json.dumps(value)}).fontSize({font}).fontWeight({weight})")
        emit(depth + 1, f".fontColor($r('app.color.reading_{color}')).maxLines({max_lines})")

    def pair(
        depth: int, first: str, rest: str, font: int, rest_font: int, color: str, rest_color: str
    ) -> None:
        emit(depth, "Text() {")
        emit(depth + 1, f"Span({json.dumps(first)}).fontSize({font}).fontWeight(650)")
        emit(depth + 2, f".fontColor($r('app.color.reading_{color}'))")
        emit(depth + 1, f"Span({json.dumps(rest)}).fontSize({rest_font})")
        emit(depth + 2, f".fontColor($r('app.color.reading_{rest_color}'))")
        emit(depth, "}.maxLines(1)")

    def percent(depth: int) -> None:
        pair(
            depth,
            face.percent,
            "%",
            face.percent_fp,
            15 if size == "2x4" else 33,
            "accent",
            "accent",
        )

    def count(depth: int) -> None:
        pair(depth, face.current, f" / {face.total} {face.unit}", 17, 12, "ink", "muted")

    def track(depth: int) -> None:
        read, full = face.ratio
        thickness = 8 if size == "2x4" else 12
        emit(depth, f"Progress({{ value: {read}, total: {full}, type: ProgressType.Linear }})")
        emit(depth + 1, f".width('100%').height({thickness})")
        emit(depth + 1, f".style({{ strokeWidth: {thickness}, enableSmoothEffect: false }})")
        emit(depth + 1, ".color($r('app.color.reading_accent'))")
        emit(depth + 1, ".backgroundColor($r('app.color.reading_track'))")

    row_end = (
        "}.width('100%').justifyContent(FlexAlign.SpaceBetween).alignItems(VerticalAlign.Bottom)"
    )
    emit(0, "Column() {")
    emit(1, "Column({ space: 4 }) {")
    text(2, face.heading, 13, "muted", 600)
    if size == "2x4":
        emit(2, "Row({ space: 8 }) {")
        text(3, face.book, TITLE_FP[size], "ink", 650, face.book_lines)
        if face.book_lines > 1:
            emit(4, ".layoutWeight(1)")
        percent(3)
        emit(2, row_end)
    else:
        text(2, face.book, TITLE_FP[size], "ink", 650, face.book_lines)
    emit(1, "}.width('100%').alignItems(HorizontalAlign.Start)")
    if size == "2x2":
        emit(1, "Column({ space: 3 }) {")
        count(2)
        if face.goal:
            text(2, face.goal, 12, "muted")
        emit(1, "}.alignItems(HorizontalAlign.Start)")
    elif size == "2x4":
        track(1)
        emit(1, "Row({ space: 8 }) {")
        count(2)
        if face.goal:
            text(2, face.goal, 12, "muted", max_lines=face.goal_lines)
        if face.goal_lines > 1:
            emit(3, ".layoutWeight(1).textAlign(TextAlign.End)")
        emit(1, row_end)
    else:
        emit(1, "Column({ space: 12 }) {")
        if face.count_separate:
            emit(2, "Column({ space: 4 }) {")
            percent(3)
            count(3)
            emit(2, "}.width('100%').alignItems(HorizontalAlign.Start)")
        else:
            emit(2, "Row({ space: 8 }) {")
            percent(3)
            count(3)
            emit(2, row_end)
        track(2)
        emit(1, "}.width('100%')")
        if face.goal:
            emit(1, "Column({ space: 12 }) {")
            emit(2, "Divider().strokeWidth(1).color($r('app.color.reading_rule'))")
            if face.tonight_pages:
                emit(2, "Row({ space: 8 }) {")
                text(3, "今晚目标", 13, "muted", 600)
                pair(3, face.tonight_pages, " 页", 26, 13, "accent", "ink")
                emit(2, row_end)
            else:
                text(2, face.goal, 16, "ink", 600, face.goal_lines)
            emit(1, "}.width('100%').alignItems(HorizontalAlign.Start)")
    emit(0, "}.width('100%').height('100%').alignItems(HorizontalAlign.Start)")
    emit(0, ".justifyContent(FlexAlign.SpaceBetween)")
    horizontal, vertical = READING_INSETS[size]
    emit(
        0,
        f".padding({{ left: {horizontal}, right: {horizontal}, "
        f"top: {vertical}, bottom: {vertical} }})",
    )
    emit(0, ".borderRadius(18).clip(true).backgroundColor($r('app.color.reading_surface'))")
    return lines
