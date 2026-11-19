"""Presentation for an explicit page count in the 2x4 reading pilot."""

import re

from opencard.contracts.card import CardSpec
from opencard.contracts.layout import FieldText, Text

TRACK_HEIGHT = 6


def reading_ratio(card: CardSpec, node: Text) -> tuple[int, int] | None:
    if not isinstance(node.value, FieldText) or node.value.field != "reading_progress":
        return None
    value = card.data.sample.get(node.value.field)
    if not isinstance(value, str):
        return None
    match = re.fullmatch(r"([0-9]{1,9})\s*/\s*([0-9]{1,9})\s*页", value.strip())
    if match is None:
        return None
    current, total = map(int, match.groups())
    return (current, total) if total > 0 and current <= total else None
