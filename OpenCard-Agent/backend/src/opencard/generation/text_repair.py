"""One deterministic layout proposal; estimates never certify visual PASS."""

import math
import unicodedata
from dataclasses import dataclass

from opencard.contracts import CardSpec, LayoutSpec
from opencard.contracts.base import Issue, Size
from opencard.contracts.display import DisplayTargets
from opencard.contracts.internal import make_issue
from opencard.contracts.layout import Column, FieldText, Text, Variant
from opencard.validation import check_layout_coverage

from .static import validate_static_card
from .typography import EMPTY_GAP, GAPS, PADDING, empty_data, font_size


@dataclass(frozen=True)
class TextRepairProposal:
    layout: LayoutSpec
    changed_sizes: tuple[Size, ...]
    issues: tuple[Issue, ...]


def _font(node: Text, size: Size) -> int:
    return font_size(size, node.style.role if node.style and node.style.role else "body")


def _lines(value: str, font: int, width: float) -> int:
    # Deliberately simple estimate. Actual shaping/wrapping must be previewed.
    return sum(
        max(
            1,
            math.ceil(
                sum(
                    font * (1 if unicodedata.east_asian_width(c) in ("W", "F") else 0.6)
                    for c in line
                )
                / width
            ),
        )
        for line in value.split("\n")
    )


def propose_text_repair(
    card: CardSpec,
    layout: LayoutSpec,
    targets: DisplayTargets,
) -> TextRepairProposal:
    validate_static_card(card)
    if check_layout_coverage(layout, card) or set(card.sizes) != set(targets.sizes):
        raise ValueError("Repair requires consistent card, layout and display targets")
    result = layout.model_copy(deep=True)
    changed: list[Size] = []
    issues: list[Issue] = []
    information = {item.id: item for item in card.information}
    for index, original in enumerate(layout.variants):
        candidate = original.model_copy(deep=True)
        root = candidate.root
        if not isinstance(root, Column) or not all(isinstance(n, Text) for n in root.children):
            issues.append(
                make_issue(
                    "TEXT_REPAIR_UNSUPPORTED",
                    f"variants/{index}",
                    "Only flat Column/Text layouts have a bounded repair rule",
                )
            )
            continue
        profiles = [p for p in targets.profiles if p.size == original.size]
        width = min(p.width_vp for p in profiles)
        height = min(p.height_vp for p in profiles)

        def adjust(variant: Variant, width: float = width, height: float = height) -> bool:
            assert isinstance(variant.root, Column)
            available = width - 2 * PADDING[variant.padding]
            if available <= 0:
                return False
            used = 2.0 * PADDING[variant.padding]
            if empty_data(card.data.sample):
                used += EMPTY_GAP
                for value, role in ((card.title, "title"), (variant.empty_state, "body")):
                    font = font_size(variant.size, role)
                    used += _lines(value, font, available) * font * 1.2
                return used <= height
            used += max(0, len(variant.root.children) - 1) * GAPS[variant.root.gap]
            for node in variant.root.children:
                assert isinstance(node, Text)
                value = (
                    str(card.data.sample[node.value.field])
                    if isinstance(node.value, FieldText)
                    else node.value.literal
                )
                needed = _lines(value, _font(node, variant.size), available)
                item = information.get(node.information_id or "")
                if item and variant.size in item.required_in:
                    if needed > 4:  # Current Schema bound, never loosened here.
                        return False
                    node.max_lines = max(node.max_lines, needed)
                    node.overflow = "wrap"
                used += min(needed, node.max_lines) * _font(node, variant.size) * 1.2
            return used <= height

        if not adjust(candidate):
            candidate = original.model_copy(deep=True)
            assert isinstance(candidate.root, Column)
            candidate.root.gap = "sm"
            candidate.padding = "md"  # 12vp; retain readable type and edge space.
            fits = adjust(candidate)
            if not fits and original.size == "2x4":
                # Recompute wrapping from the original under the wider content area.
                candidate = original.model_copy(deep=True)
                assert isinstance(candidate.root, Column)
                candidate.root.gap = "sm"
                candidate.padding = "sm"
                fits = adjust(candidate)
            if not fits:
                issues.append(
                    make_issue(
                        "TEXT_LAYOUT_NEEDS_CLARIFICATION",
                        f"variants/{index}",
                        f"{original.size}: required text exceeds the current line/space budget; "
                        "preserve content and request a larger target or approved concise wording",
                    )
                )
                continue
        if candidate != original:
            result.variants[index] = candidate
            changed.append(original.size)
    if changed:
        result.revision += 1
    return TextRepairProposal(result, tuple(changed), tuple(issues))
