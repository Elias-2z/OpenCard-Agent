"""Program-owned type policy shared by ArkTS emission and capacity estimates."""

import unicodedata
from collections.abc import Collection, Mapping
from types import MappingProxyType

from opencard.contracts.base import Size

from .reading_progress import PAIR_FOCUS_FONT

POLICY_ID = "static_type_v1"
FONTS = MappingProxyType(
    {
        "2x2": MappingProxyType(dict(title=16, hero=32, body=14, caption=12)),
        "2x4": MappingProxyType(dict(title=20, hero=36, body=16, caption=12)),
        "4x4": MappingProxyType(dict(title=24, hero=40, body=18, caption=14)),
    }
)
GAPS = MappingProxyType({"sm": 4, "md": 8, "lg": 12})
PADDING = MappingProxyType({"sm": 8, "md": 12, "lg": 16})
EMPTY_GAP = 12


def font_size(size: Size, role: str, *, compact_focus: bool = False) -> int:
    if compact_focus and size == "2x2" and role == "hero":
        return 22
    if compact_focus and size == "2x4" and role == "hero":
        return 24
    return FONTS[size][role]


def root_alignment(size: Size) -> str:
    return "Start" if size == "4x4" else "Center"


def empty_data(sample: Mapping[str, object]) -> bool:
    return bool(sample) and all(not str(value).strip() for value in sample.values())


def type_context(
    sizes: tuple[Size, ...],
    *,
    compact_focus_sizes: Collection[Size] = (),
    paired_reading: bool = False,
) -> dict[str, object]:
    return {
        "policyId": POLICY_ID,
        "fontsFp": {
            size: {
                role: PAIR_FOCUS_FONT
                if paired_reading and size == "4x4" and role == "hero"
                else font_size(size, role, compact_focus=size in compact_focus_sizes)
                for role in FONTS[size]
            }
            for size in sizes
        },
        "gapsVp": dict(GAPS),
        "paddingVp": dict(PADDING),
        "rootAlignment": {size: root_alignment(size) for size in sizes},
    }


def estimated_lines(value: str, font: int, width: float) -> int | None:
    # Count whole characters per line. Summing all widths first can incorrectly
    # reuse the leftover width at the end of each line.
    lines = 1
    used = 0
    available = width * 10
    for char in value:
        if char == "\n":
            lines += 1
            used = 0
            continue
        advance = font * (10 if unicodedata.east_asian_width(char) in ("W", "F") else 6)
        if advance > available:
            return None
        if used + advance > available:
            lines += 1
            used = 0
        used += advance
    return lines
