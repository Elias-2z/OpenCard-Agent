"""Static ordered series shared by the text fallback and native trend chart."""

import re
from datetime import date

from pydantic import JsonValue

from opencard.contracts.base import Size
from opencard.contracts.card import CardSpec, DataField
from opencard.contracts.external import EXTERNAL_PROGRESS_ID, EXTERNAL_SNAPSHOT_LABEL
from opencard.contracts.layout import Column, FieldText, Text, Variant

from .timeline import is_schedule, schedule_text

ISO_DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
MONTH_DAY = re.compile(r"(?:([0-9]{4})年)?([0-9]{1,2})月([0-9]{1,2})日")
POINT_FIELDS = (
    ("label", "时间", "string", False),
    ("value", "数值", "number", True),
)


def valid_series(field: DataField, sample: JsonValue) -> bool:
    if (
        field.nullable
        or not field.unit
        or not 0 < len(field.unit.strip()) <= 12
        or "\n" in field.unit
        or [(item.id, item.type, item.nullable) for item in field.item_fields or []]
        != [(key, kind, nullable) for key, _, kind, nullable in POINT_FIELDS]
        or not isinstance(sample, list)
        or not 1 <= len(sample) <= 14
    ):
        return False
    labels: set[str] = set()
    for point in sample:
        if not isinstance(point, dict) or point.keys() != {"label", "value"}:
            return False
        label, value = point["label"], point["value"]
        if not isinstance(label, str) or not 0 < len(label.strip()) <= 18 or "\n" in label:
            return False
        if label.strip() in labels:
            return False
        if value is not None and not (
            isinstance(value, (int, float)) and not isinstance(value, bool) and abs(value) <= 10**9
        ):
            return False
        labels.add(label.strip())
    return True


def format_field(card: CardSpec, field_id: str, size: Size) -> str:
    value = card.data.sample[field_id]
    if isinstance(value, str):
        if (
            size == "2x2"
            and field_id == EXTERNAL_PROGRESS_ID
            and card.data.source.freshness_label == EXTERNAL_SNAPSHOT_LABEL
            and value.count("/") == 1
        ):
            # Keep each quantity intact when the compact text fallback wraps.
            # Capacity estimation and ArkTS emission both use this formatter.
            current, total = value.split("/")
            return f"{current}/\n{total}"
        return value
    field = next(field for field in card.data.fields if field.id == field_id)
    if is_schedule(field):
        return schedule_text(field, value)
    assert isinstance(value, list)
    labels, values = _series_rows(value)
    month, days = _same_month(labels)
    calendar = all(MONTH_DAY.fullmatch(label) or ISO_DAY.fullmatch(label) for label in labels)
    separator = " · " if calendar else ""
    parts = [
        f"{label}{separator}{'未记录' if measure is None else measure}"
        for label, measure in zip(days or labels, values, strict=True)
    ]
    prefix = f"{month} · " if month else ""
    heading = f"{prefix}{field.label}（{field.unit}）："
    if size == "4x4":
        heading += "\n"
    if len(parts) in (6, 7):
        return heading + "  ".join(parts[:3]) + "\n" + "  ".join(parts[3:])
    return heading + "  ".join(parts)


def chart_field(card: CardSpec, variant: Variant) -> str | None:
    if variant.size not in ("2x4", "4x4") or not isinstance(variant.root, Column):
        return None
    series = {
        field.id
        for field in card.data.fields
        if field.type == "record_list" and not is_schedule(field)
    }
    fields = {
        node.value.field
        for node in variant.root.children
        if isinstance(node, Text)
        and isinstance(node.value, FieldText)
        and node.value.field in series
    }
    if len(fields) == 1:
        (field,) = fields
        if chart_path(card.data.sample[field]):
            return field
    return None


def chart_requested(description: str, intent: str) -> bool:
    return not re.search(
        r"纯文[字本]|只(?:用|要|显示)文字|(?:不用|不要|不画)(?:图|折线)", description
    ) and (re.search(r"走势|趋势|折线|变化", description + "\n" + intent) is not None)


def _equally_spaced(labels: list[str]) -> bool:
    if len(labels) < 2:
        return False
    weekdays = {"周" + day: index for index, day in enumerate("一二三四五六日")}
    if all(label in weekdays for label in labels):
        positions = [weekdays[label] for label in labels]
        return all(
            (end - start) % 7 == 1 for start, end in zip(positions, positions[1:], strict=False)
        )
    try:
        captured = [MONTH_DAY.fullmatch(label) for label in labels]
        if all(captured):
            positions = []
            for match in captured:
                assert match is not None
                if match[1] is None and match[2] == "2" and match[3] == "29":
                    return False
                positions.append(
                    date(int(match[1] or "2001"), int(match[2]), int(match[3])).toordinal()
                )
        else:
            positions = [date.fromisoformat(label).toordinal() for label in labels]
    except ValueError:
        return False
    intervals = [end - start for start, end in zip(positions, positions[1:], strict=False)]
    return intervals[0] > 0 and len(set(intervals)) == 1


def _series_rows(series: JsonValue) -> tuple[list[str], list[JsonValue]]:
    assert isinstance(series, list)
    labels, values = [], []
    for point in series:
        assert isinstance(point, dict)
        labels.append(str(point["label"]).strip())
        values.append(point["value"])
    return labels, values


def _same_month(labels: list[str]) -> tuple[str, list[str]]:
    dates = [MONTH_DAY.fullmatch(label) for label in labels]
    if any(match is None for match in dates):
        return "", []
    scopes = {(match[1], int(match[2])) for match in dates if match is not None}
    if len(scopes) != 1:
        return "", []
    year, month = scopes.pop()
    prefix = f"{year}年" if year else ""
    return f"{prefix}{month}月", [f"{int(match[3])}日" for match in dates if match is not None]


def trend_cells(
    series: JsonValue, *, max_value_length: int | None = 3
) -> tuple[str, list[tuple[str, str]]]:
    labels, values = _series_rows(series)
    month, days = _same_month(labels)
    if not days and not all(re.fullmatch(r"周[一二三四五六日]", label) for label in labels):
        return "", []
    cells = [
        (label, "—" if value is None else str(value))
        for label, value in zip(days or labels, values, strict=True)
    ]
    if max_value_length is not None and any(len(value) > max_value_length for _, value in cells):
        return "", []
    return month, cells


def dated_trend_cells(series: JsonValue) -> tuple[str, str, list[tuple[str, str]]]:
    """Return the shared year, exact last label and unambiguous month/day ticks."""
    labels, values = _series_rows(series)
    month_day: list[tuple[str, int, int]] = []
    for label in labels:
        if match := MONTH_DAY.fullmatch(label):
            month_day.append((match[1] or "", int(match[2]), int(match[3])))
        elif ISO_DAY.fullmatch(label):
            year, month, day = label.split("-")
            month_day.append((year, int(month), int(day)))
        else:
            return "", "", []
    years = {year for year, _, _ in month_day}
    if len(years) != 1 or not _equally_spaced(labels):
        return "", "", []
    year = years.pop()
    return (
        f"{year}年" if year else "",
        labels[-1],
        [
            (f"{month}/{day}", "—" if value is None else str(value))
            for (_, month, day), value in zip(month_day, values, strict=True)
        ],
    )


def chart_path(
    series: JsonValue,
    *,
    plot_height: int = 48,
    cell_centers: bool = False,
    show_markers: bool = False,
) -> str:
    labels, values = _series_rows(series)
    measured = [float(value) for value in values if isinstance(value, (int, float))]
    if not 3 <= len(measured) <= len(values) <= 7 or not _equally_spaced(labels):
        return ""
    low, high = min(measured), max(measured)
    span = high - low
    line, dots = [], []
    connected = False
    for index, value in enumerate(values):
        if value is None:
            connected = False
            continue
        assert isinstance(value, (int, float))
        if cell_centers:
            x = 240 * (index + 0.5) / len(values)
        else:
            x = 6 + 228 * index / (len(values) - 1)
        y = (
            plot_height / 2
            if span == 0
            else (plot_height - 5 - (plot_height - 10) * (value - low) / span)
        )
        line.append(f"{'L' if connected else 'M'}{x:.2f} {y:.2f}")
        if show_markers:
            radius = 2.6 if index == len(values) - 1 else 1.8
            diameter = 2 * radius
            dots.append(
                f"M{x - radius:.2f} {y:.2f}a{radius} {radius} 0 1 0 {diameter} 0"
                f"a{radius} {radius} 0 1 0 {-diameter} 0"
            )
        else:
            dots.append(f"M{x - 0.35:.2f} {y:.2f}h0.70")
        connected = True
    return " ".join(line + dots)
