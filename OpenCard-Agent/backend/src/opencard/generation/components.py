"""Field-driven faces for paired panels. Capacity and ArkTS use the same selection."""

import re
from dataclasses import dataclass

from opencard.contracts.card import CardSpec
from opencard.contracts.layout import Column, FieldText, LiteralText, Text

ICON_SIZE = 16
ICON_GAP = 5
CHIP_X = 8
CHIP_Y = 3
# Paths occupy a 24-unit native Shape viewport. No font glyphs or image assets.
SYMBOLS = {
    "progress": "M4 18V13 M10 18V9 M16 18V5 M3 21H21",
    "goal": "M5 21V3 M6 4H19L16 8L19 12H6",
    "time": "M12 3a9 9 0 1 0 0.01 0 M12 6v6l4 2",
    "code": "M3 5h18v5a2 2 0 0 0 0 4v5H3v-5a2 2 0 0 0 0-4z M15 6v2m0 2v2m0 2v2",
    "place": "M12 21s7-7 7-12a7 7 0 0 0-14 0c0 5 7 12 7 12z M12 6a3 3 0 1 0 0.01 0",
    "quantity": "M3 7l9-4 9 4-9 4z M3 8v9l9 4 9-4V8 M12 11v10",
    "status": "M12 3a9 9 0 1 0 0.01 0 M12 7v5 M12 15v2",
}
TIME = re.compile(
    r"((?:周|星期)[一二三四五六日天]|今天|明天|后天|[0-9]{1,2}月[0-9]{1,2}日)?"
    r"\s*((?:[01]?[0-9]|2[0-3]):[0-5][0-9])"
)


@dataclass(frozen=True)
class PanelFace:
    kind: str = "text"
    lines: tuple[tuple[str, int, bool], ...] = ()


def select_panel_face(card: CardSpec, section: Column) -> PanelFace:
    label, node = section.children
    if (
        not isinstance(label, Text)
        or not isinstance(label.value, LiteralText)
        or not isinstance(node, Text)
        or not isinstance(node.value, FieldText)
    ):
        return PanelFace()
    field = node.value.field
    value = card.data.sample.get(field)
    if not isinstance(value, str) or not value.strip():
        return PanelFace()
    name = label.value.literal
    if name in ("截止时间", "出发时间", "开始时间", "报到时间", "预约时间", "开放时间"):
        if match := TIME.fullmatch(value.strip()):
            date, time = match.groups()
            clock = ((time, 34, True),)
            return PanelFace("time", ((date, 16, False),) + clock if date else clock)
    if name in ("本次目标", "今日目标", "阅读目标", "训练目标"):
        if match := re.fullmatch(
            r"([\u4e00-\u9fff]{1,5})([0-9]{1,3}(?:页|分钟|次|组|公里))", value
        ):
            return PanelFace("goal", ((match[1], 16, False), (match[2], 28, True)))
        return PanelFace("goal", ((value, 20, True),))
    if name in ("取件码", "取餐码", "预约码", "核销码") and re.fullmatch(
        r"[A-Z0-9][A-Z0-9-]{1,6}[A-Z0-9]", value
    ):
        return PanelFace("code", ((value, 26, True),))
    if name in ("取件点", "集合点", "地点", "上车点", "会场", "场馆", "归还地点"):
        return PanelFace("place")
    if name in ("剩余数量", "剩余额度", "剩余配额", "库存", "可用数量", "剩余次数", "剩余页数"):
        if re.fullmatch(r"[0-9]{1,6}(?:张|份|个|本|次|页|件|分钟)", value):
            return PanelFace("quantity", ((value, 32, True),))
    if name in ("状态", "当前状态", "预约状态", "借用状态", "领取状态") and len(value) <= 6:
        return PanelFace("status", ((value, 20, True),))
    return PanelFace()
