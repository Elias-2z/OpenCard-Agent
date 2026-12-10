"""Ordered static events and bounded timeline selection."""

import re

from pydantic import JsonValue

from opencard.contracts.base import Size
from opencard.contracts.card import CardSpec, DataField
from opencard.contracts.layout import Column, FieldText, Text, Variant

EVENT_FIELDS = (
    ("time", "时间", "string", True),
    ("event", "事项", "string", False),
)
FIRST_EVENT_LABELS = frozenset(("第一站", "第一项", "首站", "首项", "首个事项"))
TIME = re.compile(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]")
LIMITS = {"2x4": 2, "4x4": 5}


def is_schedule(field: DataField) -> bool:
    return field.type == "record_list" and [
        (item.id, item.type, item.nullable) for item in field.item_fields or []
    ] == [(key, kind, nullable) for key, _, kind, nullable in EVENT_FIELDS]


def valid_schedule(field: DataField, sample: JsonValue) -> bool:
    return (
        is_schedule(field)
        and not field.nullable
        and field.unit is None
        and isinstance(sample, list)
        and 1 <= len(sample) <= 14
        and all(
            isinstance(record, dict)
            and record.keys() == {"time", "event"}
            and (record["time"] is None or _line(record["time"], 32))
            and _line(record["event"], 96)
            for record in sample
        )
    )


def _line(value: JsonValue, limit: int) -> bool:
    return (
        isinstance(value, str) and 0 < len(value.strip()) <= limit and len(value.splitlines()) == 1
    )


def events(sample: JsonValue) -> list[tuple[str | None, str]]:
    assert isinstance(sample, list)
    result = []
    for record in sample:
        assert isinstance(record, dict)
        time, title = record["time"], record["event"]
        assert (time is None or isinstance(time, str)) and isinstance(title, str)
        result.append((time, title))
    return result


def schedule_text(field: DataField, sample: JsonValue, *, skip_first: bool = False) -> str:
    rows = [f"{time or '时间未提供'} {title}" for time, title in events(sample)[int(skip_first) :]]
    separator = "\n" if len(rows) <= 3 else "  ｜  "
    return field.label + "：" + separator.join(rows)


def schedule_highlight(
    card: CardSpec, root: Column, size: Size, *, wide_list: bool = False
) -> tuple[str, str] | None:
    """Find the visible primary summary and schedule it exactly represents."""
    if (size != "4x4" and not (size == "2x4" and wide_list)) or not all(
        isinstance(node, Text) for node in root.children
    ):
        return None
    fields = {field.id: field for field in card.data.fields}
    information = {info.id: info for info in card.information}
    summaries: list[tuple[str, str]] = []
    schedules: list[tuple[str, str]] = []
    for node in root.children:
        if not isinstance(node, Text) or not isinstance(node.value, FieldText):
            continue
        field_id = node.value.field
        info = information.get(node.information_id or "")
        field = fields[field_id]
        value = card.data.sample[field_id]
        if is_schedule(field):
            if not valid_schedule(field, value):
                return None
            rows = events(value)
            if len(rows) < 2:
                return None
            time, event = rows[0]
            if not time or not TIME.fullmatch(time):
                return None
            schedules.append((field_id, f"{time} · {event}"))
        elif (
            not schedules
            and info
            and info.priority == "primary"
            and info.field_ids == [field_id]
            and field.label in FIRST_EVENT_LABELS
            and isinstance(value, str)
        ):
            summaries.append((node.id, value))
    if len(summaries) == len(schedules) == 1:
        summary_id, label = summaries[0]
        schedule_id, canonical = schedules[0]
        if label == canonical or label == canonical.replace(" · ", " ", 1):
            return summary_id, schedule_id
    return None


def timeline_field(card: CardSpec, variant: Variant, *, wide_list: bool = False) -> str | None:
    if wide_list and variant.size != "2x4":
        return None
    minimum, limit = (3, 3) if wide_list else (2, LIMITS.get(variant.size))
    if limit is None or not isinstance(variant.root, Column):
        return None
    fields = {field.id for field in card.data.fields if is_schedule(field)}
    bindings = [
        node.value.field
        for node in variant.root.children
        if isinstance(node, Text)
        and isinstance(node.value, FieldText)
        and node.value.field in fields
    ]
    if len(bindings) == 1:
        field = bindings[0]
        entries = events(card.data.sample[field])
        if minimum <= len(entries) <= limit and all(
            time and TIME.fullmatch(time) for time, _ in entries
        ):
            return field
    return None
