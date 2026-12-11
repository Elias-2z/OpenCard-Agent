"""Shared reading progress and the bounded 4x4 reading sections."""

import re

from opencard.contracts.layout import Column, LiteralText, NodeStyle, Text

PANEL_PADDING = 12
PAIR_PADDING = 8
PAIR_TOP_PADDING = 16
PAIR_HORIZONTAL_MARGIN = 12
PAIR_COLUMN_GAP = "md"
PAIR_CONTENT_GAP = "md"
PAIR_HEIGHT = 144
PAIR_FOCUS_FONT = 22
PAIR_VALUE_FONTS = {"hero": PAIR_FOCUS_FONT, "title": 20}
PANEL_COLORS = {
    "warm_light": "#F4E8DC",
    "cool_light": "#E5EEF9",
    "neutral_light": "#EDF2F8",
    "neutral_dark": "#243247",
}
PAGE_COUNTS = (
    re.compile(r"([0-9]{1,9})\s*[/／]\s*([0-9]{1,9})\s*页"),
    re.compile(
        r"(?:已读|(?:已经)?读了)\s*([0-9]{1,9})\s*页\s*(?:[/／,，、]\s*)?"
        r"(?:全书(?:共)?|共|总计)\s*([0-9]{1,9})\s*页[。.]?"
    ),
)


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


def page_counts(value: object) -> tuple[str, str] | None:
    if not isinstance(value, str):
        return None
    text = value.strip()
    for pattern in PAGE_COUNTS:
        if match := pattern.fullmatch(text):
            current, total = match.groups()
            total_pages = int(total)
            if total_pages > 0 and int(current) <= total_pages:
                return current, total
    return None
