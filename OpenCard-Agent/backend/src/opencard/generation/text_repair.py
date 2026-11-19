"""One deterministic layout proposal; estimates never certify visual PASS."""

import unicodedata
from dataclasses import dataclass

from opencard.contracts import CardSpec, LayoutSpec
from opencard.contracts.base import Issue, Size
from opencard.contracts.display import DisplayTargets
from opencard.contracts.internal import make_issue
from opencard.contracts.layout import Column, FieldText, Row, Text, Variant
from opencard.validation import check_layout_coverage

from .reading_progress import (
    PAIR_COLUMN_GAP,
    PAIR_CONTENT_GAP,
    PAIR_HEIGHT,
    PAIR_HORIZONTAL_MARGIN,
    PAIR_PADDING,
    PAIR_TOP_PADDING,
    PAIR_VALUE_FONTS,
    PANEL_PADDING,
    TRACK_HEIGHT,
    paired_value_lines,
    reading_ratio,
    reading_sections,
)
from .static import validate_static_card
from .two_zone import two_zone_columns
from .typography import EMPTY_GAP, GAPS, PADDING, empty_data, font_size


@dataclass(frozen=True)
class TextRepairProposal:
    layout: LayoutSpec
    changed_sizes: tuple[Size, ...]
    issues: tuple[Issue, ...]


def _lines(value: str, font: int, width: float) -> int | None:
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


def propose_text_repair(
    card: CardSpec,
    layout: LayoutSpec,
    targets: DisplayTargets,
    *,
    compact_focus: bool = False,
    two_zone: bool = False,
    reading_progress_field: str | None = None,
    grouped_reading: bool = False,
    paired_reading: bool = False,
    only_size: Size | None = None,
    preserve_all_text: bool = False,
) -> TextRepairProposal:
    validate_static_card(card)
    if check_layout_coverage(layout, card) or set(card.sizes) != set(targets.sizes):
        raise ValueError("Repair requires consistent card, layout and display targets")
    result = layout.model_copy(deep=True)
    changed: list[Size] = []
    issues: list[Issue] = []
    information = {item.id: item for item in card.information}
    for index, original in enumerate(layout.variants):
        if only_size is not None and original.size != only_size:
            continue
        candidate = original.model_copy(deep=True)
        root = candidate.root
        is_row = isinstance(root, Row)
        valid_row = (
            two_zone
            and original.size == "2x4"
            and isinstance(root, Row)
            and two_zone_columns(root) is not None
        )
        flat_column = isinstance(root, Column) and all(isinstance(n, Text) for n in root.children)
        grouped = (
            grouped_reading
            and original.size == "4x4"
            and isinstance(root, Column)
            and reading_sections(root) is not None
        )
        if not (flat_column or valid_row or grouped):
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

        def adjust(
            variant: Variant, width: float = width, height: float = height, grouped: bool = grouped
        ) -> str | None:
            root_node = variant.root
            assert isinstance(root_node, (Column, Row))
            empty = empty_data(card.data.sample)
            paired = grouped and paired_reading and not empty
            margin = PAIR_HORIZONTAL_MARGIN if paired else PADDING[variant.padding]
            available = width - 2 * margin
            columns: tuple[Column, ...] | None = (
                (root_node,) if isinstance(root_node, Column) else two_zone_columns(root_node)
            )
            if grouped:
                assert isinstance(root_node, Column)
                columns = reading_sections(root_node)
            assert columns is not None
            if isinstance(root_node, Row) and not empty:
                available = (available - GAPS[root_node.gap]) / 2
            if available <= 0:
                return "内边距已占满可用宽度"
            used = 2.0 * PADDING[variant.padding]
            if empty:
                used += EMPTY_GAP
                for value, role in ((card.title, "title"), (variant.empty_state, "body")):
                    font = font_size(variant.size, role)
                    needed = _lines(value, font, available)
                    if needed is None:
                        return "可用宽度不足以显示单个字符"
                    used += needed * font * 1.2
            else:
                heights = []
                for column_index, column in enumerate(columns):
                    panel = grouped and column_index == 1
                    column_height = float(max(0, len(column.children) - 1) * GAPS[column.gap])
                    column_width = available
                    in_pair = paired and column_index > 0
                    if in_pair:
                        border = 0 if panel else 1
                        column_width = (available - GAPS[PAIR_COLUMN_GAP]) / 2 - 2 * (
                            PAIR_PADDING + border
                        )
                        column_height = (
                            max(0, len(column.children) - 1) * GAPS[PAIR_CONTENT_GAP]
                            + PAIR_TOP_PADDING
                            + PAIR_PADDING
                            + 2 * border
                        )
                    elif panel:
                        column_width -= 2 * PANEL_PADDING
                        column_height += 2 * PANEL_PADDING
                    for node_index, node in enumerate(column.children, start=1):
                        assert isinstance(node, Text)
                        value = (
                            str(card.data.sample[node.value.field])
                            if isinstance(node.value, FieldText)
                            else node.value.literal
                        )
                        role = node.style.role if node.style and node.style.role else "body"
                        font = font_size(variant.size, role, compact_focus=compact_focus)
                        if in_pair:
                            font = PAIR_VALUE_FONTS.get(role, font)
                        display = (
                            paired_value_lines(card, column, node, reading_progress_field)
                            if in_pair
                            else ()
                        )
                        if len(display) > 1:
                            if any(_lines(text, fp, column_width) != 1 for text, fp, _ in display):
                                return "分层重点的单行文字超出并排区域宽度"
                            needed = 1
                            text_height = sum(fp * 1.2 for _, fp, _ in display)
                            text_height += (len(display) - 1) * GAPS[PAIR_CONTENT_GAP]
                        else:
                            if display:
                                value, font, _ = display[0]
                            needed = _lines(value, font, column_width)
                            text_height = 0.0
                        if needed is None:
                            return f"第 {node_index} 项文字的可用宽度不足以显示单个字符"
                        if in_pair and needed > (1 if role in PAIR_VALUE_FONTS else 2):
                            return "并排区域的文字需要更多行"
                        item = information.get(node.information_id or "")
                        if preserve_all_text or (item and variant.size in item.required_in):
                            if needed > 4:  # Current Schema bound.
                                return f"第 {node_index} 项文字预计需要 {needed} 行，最多允许 4 行"
                            node.max_lines = max(node.max_lines, needed)
                            node.overflow = "wrap"
                        column_height += (
                            text_height
                            if len(display) > 1
                            else min(needed, node.max_lines) * font * 1.2
                        )
                        if (
                            reading_progress_field
                            and (isinstance(root_node, Row) or panel)
                            and reading_ratio(card, node, reading_progress_field)
                        ):
                            column_height += (
                                GAPS[PAIR_CONTENT_GAP if in_pair else column.gap] + TRACK_HEIGHT
                            )
                    heights.append(column_height)
                if paired:
                    if max(heights[1:]) > PAIR_HEIGHT:
                        return "并排区域高度不足"
                    used += heights[0] + GAPS[root_node.gap] + PAIR_HEIGHT
                elif grouped:
                    used += sum(heights) + (len(columns) - 1) * GAPS[root_node.gap]
                else:
                    used += max(heights)
            return f"预计需要 {used:g} vp 高度，可用 {height:g} vp" if used > height else None

        problem = adjust(candidate)
        if problem and not is_row and not grouped:
            candidate = original.model_copy(deep=True)
            assert isinstance(candidate.root, Column)
            candidate.root.gap = "sm"
            candidate.padding = "md"  # 12vp; retain readable type and edge space.
            problem = adjust(candidate)
            if problem and original.size in ("2x2", "2x4"):
                # Recompute wrapping from the original under the wider content area.
                candidate = original.model_copy(deep=True)
                assert isinstance(candidate.root, Column)
                candidate.root.gap = "sm"
                candidate.padding = "sm"
                problem = adjust(candidate)
        if problem:
            issues.append(
                make_issue(
                    "TEXT_LAYOUT_NEEDS_CLARIFICATION",
                    f"variants/{index}",
                    f"{original.size}（{width:g}×{height:g} vp）：{problem}。",
                )
            )
            continue
        if candidate != original:
            result.variants[index] = candidate
            changed.append(original.size)
    if changed:
        result.revision += 1
    return TextRepairProposal(result, tuple(changed), tuple(issues))
