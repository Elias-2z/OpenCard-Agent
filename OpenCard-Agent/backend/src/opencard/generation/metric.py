"""Select and format an explicitly bound scalar metric."""

import math
import re

from opencard.contracts import CardSpec
from opencard.contracts.base import Size
from opencard.contracts.layout import Column, FieldText, LiteralText, Row, Text

from .two_zone import two_zone_columns

_MEASUREMENT = re.compile(
    r"([+−-]?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?)([ \t]*)"
    r"(项|件|个|张|份|本|次|页|人|天|小时|分钟|秒|步|公里|千米|米|公斤|千克|克|元|千瓦时|kWh|℃|°C|GB|MB)"
)
_QUANTITATIVE_LABEL = re.compile(
    r"数量|余额|库存|配额|剩余|待交|待办|待取|总数|时长|里程|温度|体重|金额|用量|步数|次数|收入|支出"
)
_EXCLUDED_LABEL = re.compile(r"编号|代码|序号|取件码|进度|完成率")
PERIOD_LABEL = re.compile(r"(?:本|上)(?:周|月|年|季度)|今天|昨天|今日|昨日|[0-9]{1,2} ?月")
METRIC_TYPE = {
    "2x2": (56, 54, 36, 28, 22),
    "2x4": (57, 48, 38, 36, 36),
    "4x4": (71, 68, 60, 57, 53),
}
METRIC_HEADER_FP = {"2x2": 13, "2x4": 13, "4x4": 14}
METRIC_SECTION_SPACE = 21
METRIC_PADDING = {"2x2": (13, 13), "2x4": (16, 12), "4x4": (20, 16)}
METRIC_WIDE_WEIGHTS = (38, 62)
METRIC_WIDE_HEADING_GAP = 6
METRIC_WIDE_RULE_HEIGHT = 55
METRIC_WIDE_DEADLINE_GAP = 3
METRIC_DETAIL_TIME_WIDTH = 94
METRIC_DETAIL_GAP = 8
METRIC_DETAIL_PADDING = 17
METRIC_LAST_DETAIL_BOTTOM = 4
METRIC_DETAIL_TITLE_FP = 16
METRIC_DETAIL_TIME_FP = 13
METRIC_LARGE_DETAIL_TIME_FP = 12
METRIC_DETAIL_RULE_HEIGHT = 1
_DEADLINE = re.compile(
    r"(.+) · ((?:周[一二三四五六日]|今天|明天|后天) ?(?:[01]?[0-9]|2[0-3]):[0-5][0-9])"
)


def metric_deadline(value: str) -> tuple[str, str] | None:
    if match := _DEADLINE.fullmatch(value):
        return match[1], match[2]
    return None


def metric_parts(value: str) -> tuple[str, str] | None:
    if match := _MEASUREMENT.fullmatch(value):
        numeral, space, unit = match.groups()
        return numeral, space + unit
    return None


def displayed_metric_parts(value: str) -> tuple[str, str] | None:
    period, separator, amount = value.partition(" · ")
    if separator and PERIOD_LABEL.fullmatch(period):
        return metric_parts(amount)
    return metric_parts(value)


def metric_field(card: CardSpec) -> str | None:
    primary = [item for item in card.information if item.priority == "primary"]
    if len(primary) != 1 or primary[0].kind != "text" or len(primary[0].field_ids) != 1:
        return None
    item = primary[0]
    field_id = item.field_ids[0]
    field = next((field for field in card.data.fields if field.id == field_id), None)
    value = card.data.sample.get(field_id)
    if field is None or field.type != "string" or not isinstance(value, str):
        return None
    labels = f"{field.label} {item.label}"
    if _EXCLUDED_LABEL.search(labels) or not _QUANTITATIVE_LABEL.search(labels):
        return None
    return field_id if metric_parts(value) else None


def _metric_width_units(parts: tuple[str, str]) -> tuple[float, float]:
    number, unit = parts
    return (
        sum(0.4 if char == "." else 0.66 for char in number),
        sum(0.5 if char.isspace() else 1.0 for char in unit),
    )


def metric_fonts(parts: tuple[str, str], size: Size, width: float | None = None) -> tuple[int, int]:
    count = len(parts[0])
    numeral = METRIC_TYPE[size][min(count, 5) - 1]
    unit = 14 if size == "2x2" and count >= 4 else 17
    if size == "4x4":
        unit = 19
    if width is None:
        return numeral, unit
    minimum = {"2x2": 16, "2x4": 21, "4x4": 28}[size]
    number_width, unit_width = _metric_width_units(parts)
    while unit > 12 and number_width * minimum + unit_width * unit > width:
        unit -= 1
    number_limit = math.floor((width - unit_width * unit) / number_width)
    return max(minimum, min(numeral, number_limit)), unit


def metric_width(parts: tuple[str, str], size: Size, width: float | None = None) -> float:
    number_fp, unit_fp = metric_fonts(parts, size, width)
    number_width, unit_width = _metric_width_units(parts)
    return number_width * number_fp + unit_width * unit_fp


def metric_wide_columns(root: Row) -> tuple[Text, Column, Column] | None:
    columns = two_zone_columns(root)
    if columns is None:
        return None
    left, right = columns
    heading = left.children[0]
    if (
        len(left.children) < 2
        or not isinstance(heading, Text)
        or not isinstance(heading.value, LiteralText)
        or heading.style is None
        or heading.style.role != "caption"
    ):
        return None
    return heading, left.model_copy(update={"children": left.children[1:]}), right


_PERIOD_CAPTION = re.compile(r"本周|本月|本季度|本年|今天|今日|昨天")
_BALANCE_TITLE = re.compile(r".*余额")
_OTHER_BALANCE_PERIOD = re.compile(r"上周|上月|上季度|去年|明天|明日")


def metric_balance_period(title: str, field_label: str) -> str | None:
    """Find an explicit period shared by a balance label and its display title."""
    if not _BALANCE_TITLE.fullmatch(title):
        return None
    period = _PERIOD_CAPTION.match(field_label)
    if period is None or field_label[period.end() :] != "余额":
        return None
    periods = set(_PERIOD_CAPTION.findall(title))
    if periods - {period[0]} or _OTHER_BALANCE_PERIOD.search(title):
        return None
    return period[0]


def redundant_balance_caption(node: Text, period: str) -> bool:
    return (
        isinstance(node.value, LiteralText)
        and node.information_id is None
        and node.action_id is None
        and node.value.literal in (period, period + "剩余", period + "余额")
    )


def fold_metric_period(root: Column, field_id: str) -> None:
    if len(root.children) != 3:
        return
    heading, value, period = root.children
    if (
        not isinstance(heading, Text)
        or not isinstance(heading.value, LiteralText)
        or not isinstance(value, Text)
        or not isinstance(value.value, FieldText)
        or value.value.field != field_id
        or not isinstance(period, Text)
        or not isinstance(period.value, LiteralText)
        or period.information_id is not None
        or not _PERIOD_CAPTION.fullmatch(period.value.literal)
    ):
        return
    prefix = period.value.literal
    if prefix not in heading.value.literal:
        heading.value = LiteralText(literal=prefix + heading.value.literal)
    root.children = [heading, value]


def single_metric_focus(root: Column, field_id: str) -> tuple[Text, Text] | None:
    if len(root.children) != 2:
        return None
    heading, value = root.children
    if (
        isinstance(heading, Text)
        and isinstance(heading.value, LiteralText)
        and isinstance(value, Text)
        and isinstance(value.value, FieldText)
        and value.value.field == field_id
    ):
        return heading, value
    return None
