"""Shared reading progress and the bounded 4x4 reading sections."""

import re

from opencard.contracts.card import CardSpec
from opencard.contracts.layout import Column, FieldText, LiteralText, NodeStyle, Text

TRACK_HEIGHT = 6
PANEL_PADDING = 12
PAIR_PADDING = 8
PAIR_HEIGHT = 168
PAIR_FOCUS_FONT = 22
PANEL_COLORS = {
    "warm_light": "#F4E8DC",
    "cool_light": "#E5EEF9",
    "neutral_light": "#EDF2F8",
    "neutral_dark": "#243247",
}


def group_reading_sections(
    root: Column, heading: Text, title: Text, progress: Text, goal: Text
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
    progress.style = NodeStyle(role="hero", color="accent")
    goal.style = NodeStyle(role="body")
    root.gap = "lg"
    root.children = [
        Column(id="reading_header_4x4", type="column", gap="sm", children=[heading, title]),
        Column(
            id="reading_progress_4x4",
            type="column",
            gap="md",
            children=[label("reading_progress_label_4x4", "阅读进度"), progress],
        ),
        Column(
            id="reading_goal_4x4",
            type="column",
            gap="sm",
            children=[label("reading_goal_label_4x4", "本次目标"), goal],
        ),
    ]


def reading_sections(root: Column) -> tuple[Column, Column, Column] | None:
    if len(root.children) != 3:
        return None
    header, progress, goal = root.children
    if not all(isinstance(section, Column) for section in (header, progress, goal)):
        return None
    assert isinstance(header, Column) and isinstance(progress, Column) and isinstance(goal, Column)
    if any(
        len(section.children) != 2 or not all(isinstance(node, Text) for node in section.children)
        for section in (header, progress, goal)
    ):
        return None
    return header, progress, goal


def reading_ratio(card: CardSpec, node: Text, field: str) -> tuple[int, int] | None:
    if not isinstance(node.value, FieldText) or node.value.field != field:
        return None
    return page_ratio(card.data.sample.get(field))


def page_ratio(value: object) -> tuple[int, int] | None:
    if not isinstance(value, str):
        return None
    match = re.fullmatch(r"([0-9]{1,9})\s*/\s*([0-9]{1,9})\s*页", value.strip())
    if match is None:
        return None
    current, total = map(int, match.groups())
    return (current, total) if total > 0 and current <= total else None
