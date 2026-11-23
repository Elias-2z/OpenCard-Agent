"""Shared reading progress and the bounded 4x4 reading sections."""

import re

from opencard.contracts.card import CardSpec
from opencard.contracts.layout import Column, FieldText, LiteralText, NodeStyle, Text

TRACK_HEIGHT = 6
PANEL_PADDING = 12
PAIR_PADDING = 8
PAIR_TOP_PADDING = 16
PAIR_HORIZONTAL_MARGIN = 12
PAIR_COLUMN_GAP = "md"
PAIR_CONTENT_GAP = "md"
PAIR_HEIGHT = 144
PAIR_FOCUS_FONT = 22
PAIR_KEY_FONT = 34
PAIR_DETAIL_FONT = 16
PAIR_VALUE_FONTS = {"hero": PAIR_FOCUS_FONT, "title": 20}
PANEL_COLORS = {
    "warm_light": "#F4E8DC",
    "cool_light": "#E5EEF9",
    "neutral_light": "#EDF2F8",
    "neutral_dark": "#243247",
}


def group_label_value_sections(
    root: Column,
    heading: Text,
    title: Text,
    focus: Text,
    detail: Text,
    *,
    focus_label: str,
    detail_label: str,
) -> None:
    def label(node_id: str, value: str) -> Text:
        return Text(
            id=node_id,
            type="text",
            value=LiteralText(literal=value),
            max_lines=1,
            overflow="wrap",
            style=NodeStyle(role="caption", color="secondary_text"),
        )

    heading.style = NodeStyle(role="caption", color="secondary_text")
    title.style = NodeStyle(role="title")
    focus.style = NodeStyle(role="hero", color="accent")
    detail.style = NodeStyle(role="body")
    root.gap = "lg"
    root.children = [
        Column(id="visual_header_4x4", type="column", gap="sm", children=[heading, title]),
        Column(
            id="visual_focus_4x4",
            type="column",
            gap="md",
            children=[label("visual_focus_label_4x4", focus_label), focus],
        ),
        Column(
            id="visual_detail_4x4",
            type="column",
            gap="sm",
            children=[label("visual_detail_label_4x4", detail_label), detail],
        ),
    ]


def reading_sections(root: Column) -> tuple[Column, Column, Column] | None:
    if len(root.children) != 3:
        return None
    header, progress, goal = root.children
    if not all(isinstance(section, Column) for section in (header, progress, goal)):
        return None
    assert isinstance(header, Column) and isinstance(progress, Column) and isinstance(goal, Column)
    if (
        len(header.children) not in (2, 3)
        or len(progress.children) != 2
        or len(goal.children) != 2
        or any(
            not isinstance(node, Text)
            for section in (header, progress, goal)
            for node in section.children
        )
    ):
        return None
    return header, progress, goal


def reading_ratio(card: CardSpec, node: Text, field: str) -> tuple[int, int] | None:
    if not isinstance(node.value, FieldText) or node.value.field != field:
        return None
    return page_ratio(card.data.sample.get(field))


DEADLINE = re.compile(
    r"((?:周|星期)[一二三四五六日天]|今天|明天|后天|[0-9]{1,2}月[0-9]{1,2}日)"
    r"\s*((?:[01]?[0-9]|2[0-3]):[0-5][0-9])"
)


def paired_value_lines(
    card: CardSpec,
    column: Column,
    node: Text,
    progress_field: str | None,
) -> tuple[tuple[str, int, bool], ...]:
    """Return explicit font and emphasis for supported paired value treatments."""
    if not isinstance(node.value, FieldText):
        return ()
    value = card.data.sample.get(node.value.field)
    if not isinstance(value, str):
        return ()
    if progress_field and (ratio := reading_ratio(card, node, progress_field)):
        current, total = ratio
        return (
            (f"{100 * current // total}%", PAIR_KEY_FONT, True),
            (value, PAIR_DETAIL_FONT, False),
        )
    label = column.children[0]
    if not isinstance(label, Text) or not isinstance(label.value, LiteralText):
        return ()
    if label.value.literal in ("截止时间", "出发时间", "开始时间") and (
        deadline := DEADLINE.fullmatch(value.strip())
    ):
        date, time = deadline.groups()
        return ((date, PAIR_DETAIL_FONT, False), (time, PAIR_KEY_FONT, True))
    if label.value.literal == "本次目标":
        return ((value, 20, True),)
    return ()


def page_ratio(value: object) -> tuple[int, int] | None:
    if not isinstance(value, str):
        return None
    match = re.fullmatch(r"([0-9]{1,9})\s*/\s*([0-9]{1,9})\s*页", value.strip())
    if match is None:
        return None
    current, total = map(int, match.groups())
    return (current, total) if total > 0 and current <= total else None
