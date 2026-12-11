"""Select and measure atomic course and pickup entries for static cards."""

import re
import unicodedata
from dataclasses import dataclass
from typing import Literal

from opencard.contracts import CardSpec
from opencard.contracts.base import Size
from opencard.contracts.display import DisplayTargets
from opencard.contracts.layout import Column, FieldText, LiteralText, Text, Variant

from .typography import estimated_lines

EntryKind = Literal["course", "pickup", "status"]
LABELS: dict[str, EntryKind] = {
    "课表条目": "course",
    "取件条目": "pickup",
    "状态条目": "status",
    "准备条目": "status",
    "办事清单": "status",
}
COUNT_LABELS = frozenset(("清单摘要", "缺项数"))
PENDING_LABELS = frozenset(("缺项摘要", "缺项", "待办事项", "待办"))
CLOCK = re.compile(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]")
PICKUP_CODE = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,10}[A-Za-z0-9])?")
READY = frozenset(("已备妥", "已完成", "已提交"))
PENDING = frozenset(("待准备", "待完成", "待提交", "未完成"))
STANDALONE_STATES = READY | PENDING | {"未确认"}
CUSTOM_STATE_LIMIT = 32
STANDARD_SUMMARY = re.compile(r"还差 [1-9][0-9]* 项")
PICKUP_SMALL_BOTTOM = 3
PLAIN_TEXT = re.compile(r"纯文[字本]|只(?:用|要|显示|看)文字")
ENTRY_PADDING = {"2x2": (13, 13), "2x4": (16, 12), "4x4": (20, 20)}
HEADER_FP = {"2x2": 13, "2x4": 13, "4x4": 14}
SMALL_FEATURE_BOTTOM = 5
SMALL_FEATURE_GAP = 3
LARGE_FEATURE_GAP = 4
TIME_WIDTH = 54
ROW_GAP = 8
LARGE_ROW_PADDING = 12
ROW_NAME_FP = 14
ROW_TIME_FP = 14
ROW_DETAIL_FP = 12
PICKUP_ROW_FP = {"2x2": 17, "2x4": 17, "4x4": 18}
COMPACT_PICKUP_TYPE: dict[Size, tuple[int, int, int]] = {
    "2x2": (10, 12, 26),
    "2x4": (12, 13, 17),
    "4x4": (14, 17, 28),
}
COMPACT_PICKUP_LIMIT: dict[Size, int] = {"2x2": 3, "2x4": 5, "4x4": 6}


@dataclass(frozen=True)
class Entry:
    kind: EntryKind
    name: str
    value: str
    detail: str = ""


@dataclass(frozen=True)
class EntryList:
    title: str
    rows: tuple[Entry, ...]
    feature_first: bool
    summary: str = ""


def parse_entry(label: str, value: object) -> Entry | None:
    kind = LABELS.get(label)
    if kind is None or not isinstance(value, str) or any(ord(char) < 32 for char in value):
        return None
    parts = value.split(" · ")
    if any(not part or part != part.strip() for part in parts):
        return None
    if kind == "course" and len(parts) in (2, 3) and CLOCK.fullmatch(parts[0]):
        return Entry(kind, parts[1], parts[0], parts[2] if len(parts) == 3 else "")
    if kind == "pickup" and len(parts) == 2 and PICKUP_CODE.fullmatch(parts[1]):
        return Entry(kind, parts[0], parts[1])
    if (
        kind == "status"
        and len(parts) == 2
        and len(parts[1]) <= CUSTOM_STATE_LIMIT
        and parts[1].isprintable()
    ):
        return Entry(kind, parts[0], parts[1])
    return None


def entry_list(card: CardSpec, variant: Variant) -> EntryList | None:
    root = variant.root
    if not isinstance(root, Column) or root.style is not None:
        return None
    fields = {
        field.id: entry
        for field in card.data.fields
        if (entry := parse_entry(field.label, card.data.sample.get(field.id))) is not None
    }
    labels = {field.id: field.label for field in card.data.fields}
    split_status: dict[str, Entry] = {}
    for item in card.information:
        if item.kind != "text" or len(item.field_ids) != 1:
            continue
        field_id = item.field_ids[0]
        label = labels.get(field_id)
        value = card.data.sample.get(field_id)
        if (
            label is not None
            and label not in LABELS
            and label == item.label
            and isinstance(value, str)
            and value in STANDALONE_STATES
            and (row := parse_entry("状态条目", f"{label} · {value}")) is not None
        ):
            split_status[field_id] = row
    if len(split_status) >= 2:
        fields.update(split_status)
    else:
        split_status.clear()
    # A small card may show one authorized item from a multi-entry card.
    if len(fields) < 2:
        return None
    infos = {info.id: info for info in card.information}
    field_order = {field.id: index for index, field in enumerate(card.data.fields)}
    heading = False
    summary = ""
    pending_alias: tuple[str, Entry, bool] | None = None
    entries: list[tuple[str, Entry, bool]] = []
    bindings: dict[str, set[str]] = {}
    for index, node in enumerate(root.children):
        if not isinstance(node, Text):
            return None
        if isinstance(node.value, LiteralText):
            if not heading and node.value.literal == card.title:
                heading = True
                continue
            following = root.children[index + 1] if index + 1 < len(root.children) else None
            if (
                isinstance(following, Text)
                and isinstance(following.value, FieldText)
                and (row := split_status.get(following.value.field)) is not None
                and row.name == node.value.literal
            ):
                continue
            return None
        elif isinstance(node.value, FieldText):
            field_id = node.value.field
            info = infos.get(node.information_id or "")
            if info is None or info.kind != "text" or field_id not in info.field_ids:
                return None
            bindings.setdefault(info.id, set()).add(field_id)
            label = labels.get(field_id)
            if label in COUNT_LABELS:
                value = card.data.sample[field_id]
                if (
                    summary
                    or not isinstance(value, str)
                    or not value.strip()
                    or len(value) > CUSTOM_STATE_LIMIT
                    or not value.isprintable()
                ):
                    return None
                summary = value
                continue
            if label in PENDING_LABELS:
                value = card.data.sample.get(field_id)
                matched = [
                    (identity, entry)
                    for identity, entry in fields.items()
                    if entry.kind == "status"
                    and entry.value in PENDING
                    and value
                    in (entry.name, entry.name + entry.value, entry.name + " · " + entry.value)
                ]
                if pending_alias is not None or len(matched) != 1:
                    return None
                identity, entry = matched[0]
                pending_alias = (identity, entry, info.priority == "primary")
                continue
            if field_id not in fields:
                return None
            entries.append((field_id, fields[field_id], info.priority == "primary"))
    if any(bound != set(infos[identity].field_ids) for identity, bound in bindings.items()):
        return None
    if pending_alias:
        if not entries and variant.size == "2x2":
            entries.append(pending_alias)
        elif not any(field_id == pending_alias[0] for field_id, _, _ in entries):
            return None
    if not entries or len({entry.kind for _, entry, _ in entries}) != 1:
        return None
    if len({field_id for field_id, _, _ in entries}) != len(entries):
        return None
    entries.sort(key=lambda row: field_order[row[0]])
    if variant.size == "2x2" and len(entries) != 1:
        if entries[0][1].kind != "pickup" or len(entries) > COMPACT_PICKUP_LIMIT["2x2"]:
            return None
    if variant.size != "2x2" and len(entries) < 2:
        return None
    focus = sum(primary for _, _, primary in entries) == 1 and entries[0][2]
    if entries[0][1].kind == "pickup" and entries[0][2] and not focus:
        small_fields = {
            field_id
            for info in card.information
            if "2x2" in info.required_in
            for field_id in info.field_ids
            if field_id in fields
        }
        focus = small_fields == {entries[0][0]}
    if entries[0][1].kind == "status":
        featured = [
            row
            for row in entries
            if row[1].value not in READY | {"未确认"}
            and (row[2] or (pending_alias and row[0] == pending_alias[0]))
        ]
        focus = variant.size != "2x4" and len(featured) == 1
        if focus:
            entries.remove(featured[0])
            entries.insert(0, featured[0])
    if summary and entries[0][1].kind != "status":
        return None
    return EntryList(card.title, tuple(entry for _, entry, _ in entries), focus, summary)


def _width(text: str, font: int) -> float:
    return sum(1.03 if unicodedata.east_asian_width(c) in ("W", "F") else 0.66 for c in text) * font


def feature_fonts(size: Size, kind: EntryKind) -> tuple[int, int, int]:
    if kind == "status":
        return (20 if size == "2x2" else 32, 14, 12)
    if size == "2x2":
        return (17, 22 if kind == "pickup" else 23, 12)
    return (27, 38 if kind == "pickup" else 19, 14)


def pickup_feature_code_font(size: Size, code: str) -> int:
    if size == "2x2" and len(code) > 7:
        return max(13, 154 // len(code))
    return feature_fonts(size, "pickup")[1]


def checklist_feature_fonts(size: Size, summary: str) -> tuple[int, int, int]:
    if size == "2x2" and summary and not STANDARD_SUMMARY.fullmatch(summary):
        return 18, 12, 12
    return feature_fonts(size, "status")


def entry_list_density(
    plan: EntryList, size: Size, targets: DisplayTargets
) -> Literal["standard", "compact_pickup"] | None:
    profiles = [profile for profile in targets.profiles if profile.size == size]
    if not profiles:
        return None
    horizontal, vertical = ENTRY_PADDING[size]
    width = min(profile.width_vp for profile in profiles) - 2 * horizontal
    height = min(profile.height_vp for profile in profiles) - 2 * vertical
    if (size != "2x2" or len(plan.rows) == 1) and _standard_fits(plan, size, width, height):
        return "standard"
    if _compact_pickup_fits(plan, size, width, height):
        return "compact_pickup"
    return None


def entry_list_fits(plan: EntryList, size: Size, targets: DisplayTargets) -> bool:
    return entry_list_density(plan, size, targets) is not None


def _compact_pickup_fits(plan: EntryList, size: Size, width: float, height: float) -> bool:
    count = len(plan.rows)
    if not 2 <= count <= COMPACT_PICKUP_LIMIT[size] or plan.summary:
        return False
    if any(row.kind != "pickup" for row in plan.rows):
        return False
    name_fp, value_fp, row_height = COMPACT_PICKUP_TYPE[size]
    header = HEADER_FP[size]
    used_height = header * 1.3 + 2 + count * row_height + count - 1
    if size == "4x4" and plan.feature_first:
        _, code_fp, place_fp = feature_fonts(size, "pickup")
        first = plan.rows[0]
        if max(_width(first.name, place_fp), _width(first.value, code_fp)) > width:
            return False
        used_height += (code_fp + place_fp) * 1.3 + LARGE_FEATURE_GAP + 8 - row_height
    if _width(plan.title, header) > width:
        return False
    rows = plan.rows[1:] if size == "4x4" and plan.feature_first else plan.rows
    for row in rows:
        name = _width(row.name, name_fp)
        code = _width(row.value, value_fp)
        if size == "2x2":
            if max(name, code) > width:
                return False
        else:
            name_lines = estimated_lines(row.name, name_fp, width - ROW_GAP - code - 4)
            if name_lines is None or name_lines > 2:
                return False
            used_height += (name_lines - 1) * name_fp * 1.3
    return used_height <= height


def _standard_fits(plan: EntryList, size: Size, width: float, height: float) -> bool:
    header = HEADER_FP[size]
    if _width(plan.title, header) > width:
        return False
    used_height = header * 1.3 + 6
    rows = plan.rows
    if size == "2x2" or (size == "4x4" and plan.feature_first):
        feature, *remaining = rows
        name_fp, value_fp, detail_fp = feature_fonts(size, feature.kind)
        if feature.kind == "pickup":
            name_fp = detail_fp
            value_fp = pickup_feature_code_font(size, feature.value)
        elif feature.kind == "status":
            name_fp, value_fp, detail_fp = checklist_feature_fonts(size, plan.summary)
        parts = [(feature.name, name_fp), (plan.summary or feature.value, value_fp)]
        if plan.summary:
            parts.append((feature.value, detail_fp))
        if feature.detail:
            parts.append((feature.detail, detail_fp))
        name_lines = 1
        if feature.kind == "pickup":
            count = estimated_lines(feature.name, name_fp, width - 4)
            if count is None or count > (3 if size == "2x2" else 2):
                return False
            name_lines = count
        else:
            if _width(feature.name, name_fp) > width:
                return False
        summary_lines = 1
        if size == "2x2" and plan.summary and not STANDARD_SUMMARY.fullmatch(plan.summary):
            count = estimated_lines(plan.summary, value_fp, width - 4)
            if count is None or count > 2:
                return False
            summary_lines = count
        elif _width(*parts[1]) > width:
            return False
        if any(_width(text, fp) > width for text, fp in parts[2:]):
            return False
        gap = SMALL_FEATURE_GAP if size == "2x2" else LARGE_FEATURE_GAP
        used_height += sum(fp * 1.3 for _, fp in parts) + gap * (len(parts) - 1)
        used_height += (name_lines - 1) * name_fp * 1.3
        used_height += (summary_lines - 1) * value_fp * 1.3
        if size == "2x2":
            used_height += PICKUP_SMALL_BOTTOM if feature.kind == "pickup" else SMALL_FEATURE_BOTTOM
        rows = tuple(remaining)
        if rows:
            used_height += 12
    if plan.summary and not (size == "2x2" or (size == "4x4" and plan.feature_first)):
        used_height += 16
        if _width(plan.summary, 12) > width:
            return False
    for row in rows:
        value_fp = ROW_TIME_FP if row.kind == "course" else PICKUP_ROW_FP[size]
        value_text = ("✓ " if row.value in READY else "") + row.value
        if row.kind == "status":
            value_fp = 12
        value_width = TIME_WIDTH if row.kind == "course" else max(70, _width(value_text, value_fp))
        name_width = width - value_width - ROW_GAP
        name_lines = 1
        if row.kind == "pickup":
            count = estimated_lines(row.name, ROW_NAME_FP, name_width - 4)
            if count is None or count > 2:
                return False
            name_lines = count
        elif _width(row.name, ROW_NAME_FP) > name_width:
            return False
        if _width(row.detail, ROW_DETAIL_FP) > name_width:
            return False
        used_height += max(ROW_NAME_FP * name_lines, value_fp) * 1.25
        if row.detail:
            used_height += ROW_DETAIL_FP * 1.3 + 2
        used_height += 2 * (LARGE_ROW_PADDING if size == "4x4" else 2) + 1
    if size == "4x4" and rows:
        used_height -= LARGE_ROW_PADDING
    return used_height <= height
