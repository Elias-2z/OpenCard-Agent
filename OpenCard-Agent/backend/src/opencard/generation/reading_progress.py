"""Presentation for an explicit page count in the 2x4 reading pilot."""

import re

from opencard.contracts.card import CardSpec
from opencard.contracts.layout import FieldText, Text

TRACK_HEIGHT = 6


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
