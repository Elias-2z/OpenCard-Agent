"""One deterministic layout proposal; estimates never certify visual PASS."""

from dataclasses import dataclass

from opencard.contracts import CardSpec, LayoutSpec
from opencard.contracts.base import Issue, Size
from opencard.contracts.display import DisplayTargets
from opencard.contracts.internal import make_issue
from opencard.contracts.layout import Column, FieldText, LiteralText, Row, Text, Variant
from opencard.validation import check_layout_coverage

from .components import CHIP_X, CHIP_Y, ICON_GAP, ICON_SIZE, PanelFace, select_panel_face
from .metric import (
    METRIC_DETAIL_GAP,
    METRIC_DETAIL_PADDING,
    METRIC_DETAIL_RULE_HEIGHT,
    METRIC_DETAIL_TIME_FP,
    METRIC_DETAIL_TIME_WIDTH,
    METRIC_DETAIL_TITLE_FP,
    METRIC_HEADER_FP,
    METRIC_LARGE_DETAIL_TIME_FP,
    METRIC_LAST_DETAIL_BOTTOM,
    METRIC_PADDING,
    METRIC_SECTION_SPACE,
    METRIC_WIDE_DEADLINE_GAP,
    METRIC_WIDE_HEADING_GAP,
    METRIC_WIDE_RULE_HEIGHT,
    METRIC_WIDE_WEIGHTS,
    displayed_metric_parts,
    metric_deadline,
    metric_fonts,
    metric_wide_columns,
    metric_width,
)
from .reading_progress import (
    PAIR_COLUMN_GAP,
    PAIR_CONTENT_GAP,
    PAIR_HEIGHT,
    PAIR_HORIZONTAL_MARGIN,
    PAIR_PADDING,
    PAIR_TOP_PADDING,
    PAIR_VALUE_FONTS,
    PANEL_PADDING,
    reading_sections,
)
from .static import validate_static_card
from .timeline import (
    schedule_highlight,
    schedule_text,
)
from .trend import format_field
from .two_zone import two_zone_columns
from .typography import EMPTY_GAP, GAPS, PADDING, empty_data, estimated_lines, font_size


@dataclass(frozen=True)
class TextRepairProposal:
    layout: LayoutSpec
    changed_sizes: tuple[Size, ...]
    issues_by_size: dict[Size, Issue]

    @property
    def issues(self) -> tuple[Issue, ...]:
        return tuple(self.issues_by_size.values())


def propose_text_repair(
    card: CardSpec,
    layout: LayoutSpec,
    targets: DisplayTargets,
    *,
    compact_focus: bool = False,
    two_zone: bool = False,
    grouped_reading: bool = False,
    paired_reading: bool = False,
    only_size: Size | None = None,
    preserve_all_text: bool = False,
    compact_small: bool = False,
    metric_field: str | None = None,
) -> TextRepairProposal:
    validate_static_card(card)
    if check_layout_coverage(layout, card) or set(card.sizes) != set(targets.sizes):
        raise ValueError("Repair requires consistent card, layout and display targets")
    result = layout.model_copy(deep=True)
    changed: list[Size] = []
    issues: dict[Size, Issue] = {}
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
            issues[original.size] = make_issue(
                "TEXT_REPAIR_UNSUPPORTED",
                f"variants/{index}",
                "Only flat Column/Text layouts have a bounded repair rule",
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
            highlight = (
                schedule_highlight(card, root_node, variant.size)
                if isinstance(root_node, Column)
                else None
            )
            empty = empty_data(card.data.sample)
            paired = grouped and paired_reading and not empty
            padding = PADDING[variant.padding]
            horizontal, vertical = (
                METRIC_PADDING[variant.size] if metric_field else (padding, padding)
            )
            margin = PAIR_HORIZONTAL_MARGIN if paired else horizontal
            available = width - 2 * margin
            columns: tuple[Column, ...] | None = (
                (root_node,) if isinstance(root_node, Column) else two_zone_columns(root_node)
            )
            if grouped:
                assert isinstance(root_node, Column)
                columns = reading_sections(root_node)
            assert columns is not None
            heading_height = 0.0
            wide = (
                metric_wide_columns(root_node)
                if metric_field and isinstance(root_node, Row)
                else None
            )
            if wide:
                wide_heading, left, right = wide
                assert isinstance(wide_heading.value, LiteralText)
                font = METRIC_HEADER_FP[variant.size]
                heading_lines = estimated_lines(wide_heading.value.literal, font, available)
                if not heading_lines or heading_lines > 4:
                    return "关键数值标题需要更多空间"
                wide_heading.max_lines = max(wide_heading.max_lines, heading_lines)
                wide_heading.overflow = "wrap"
                heading_height = heading_lines * font * 1.2 + METRIC_WIDE_HEADING_GAP
                columns = (left, right)
                available -= 2 * GAPS[root_node.gap] + 1
            elif isinstance(root_node, Row) and not empty:
                available = (available - GAPS[root_node.gap]) / 2
            if available <= 0:
                return "内边距已占满可用宽度"
            used = 2.0 * vertical
            if empty:
                used += EMPTY_GAP
                for value, role in ((card.title, "title"), (variant.empty_state, "body")):
                    font = font_size(variant.size, role)
                    needed = estimated_lines(value, font, available)
                    if needed is None:
                        return "可用宽度不足以显示单个字符"
                    used += needed * font * 1.2
            else:
                heights = []
                for column_index, column in enumerate(columns):
                    panel = grouped and column_index == 1
                    column_height = float(max(0, len(column.children) - 1) * GAPS[column.gap])
                    column_width = (
                        available * METRIC_WIDE_WEIGHTS[column_index] / 100 if wide else available
                    )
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
                    face = select_panel_face(card, column) if in_pair else PanelFace()
                    for node_index, node in enumerate(column.children, start=1):
                        assert isinstance(node, Text)
                        schedule_tail = bool(
                            highlight
                            and isinstance(node.value, FieldText)
                            and node.value.field == highlight[1]
                        )
                        value = (
                            format_field(card, node.value.field, variant.size)
                            if isinstance(node.value, FieldText)
                            else node.value.literal
                        )
                        if schedule_tail:
                            assert isinstance(node.value, FieldText)
                            field = next(f for f in card.data.fields if f.id == node.value.field)
                            value = schedule_text(
                                field, card.data.sample[field.id], skip_first=True
                            )
                        if (
                            metric_field
                            and isinstance(node.value, FieldText)
                            and node.value.field == metric_field
                            and (parts := displayed_metric_parts(value))
                        ):
                            if metric_width(parts, variant.size, column_width) > column_width:
                                return "关键数值与单位需要更多单行空间"
                            column_height += (
                                metric_fonts(parts, variant.size, column_width)[0] * 1.2
                            )
                            if variant.size == "4x4" and any(
                                isinstance(detail, Text) and isinstance(detail.value, FieldText)
                                for detail in column.children[node_index:]
                            ):
                                column_height += METRIC_SECTION_SPACE + GAPS[column.gap]
                            continue
                        if metric_field and isinstance(node.value, FieldText):
                            deadline = metric_deadline(value) if variant.size != "2x2" else None
                            if deadline:
                                name, when = deadline
                                large = variant.size == "4x4"
                                time_width = METRIC_DETAIL_TIME_WIDTH if large else column_width
                                time_fp = (
                                    METRIC_LARGE_DETAIL_TIME_FP if large else METRIC_DETAIL_TIME_FP
                                )
                                name_width = (
                                    column_width - time_width - METRIC_DETAIL_GAP
                                    if large
                                    else column_width
                                )
                                name_lines = estimated_lines(
                                    name, METRIC_DETAIL_TITLE_FP, name_width
                                )
                                if (
                                    not name_lines
                                    or name_lines > 4
                                    or estimated_lines(when, time_fp, time_width) != 1
                                ):
                                    return "截止明细需要更多可读空间"
                                node.max_lines = name_lines
                                node.overflow = "wrap"
                                column_height += name_lines * METRIC_DETAIL_TITLE_FP * 1.2
                                bottom = (
                                    METRIC_LAST_DETAIL_BOTTOM
                                    if node_index == len(column.children)
                                    else METRIC_DETAIL_PADDING
                                )
                                column_height += (
                                    METRIC_DETAIL_PADDING + bottom + METRIC_DETAIL_RULE_HEIGHT
                                    if large
                                    else METRIC_DETAIL_TIME_FP * 1.2 + METRIC_WIDE_DEADLINE_GAP
                                )
                                continue
                        role = node.style.role if node.style and node.style.role else "body"
                        font = font_size(
                            variant.size,
                            role,
                            compact_focus=compact_focus
                            or (compact_small and variant.size == "2x2"),
                        )
                        if metric_field and node_index == 1 and not wide:
                            if isinstance(node.value, LiteralText):
                                font = METRIC_HEADER_FP[variant.size]
                        if highlight and node.id == highlight[0]:
                            font = font_size(variant.size, "title")
                        if in_pair:
                            font = PAIR_VALUE_FONTS.get(role, font)
                        icon_label = node_index == 1 and face.kind != "text"
                        text_width = column_width - (ICON_SIZE + ICON_GAP if icon_label else 0)
                        display = face.lines if node_index == 2 else ()
                        if face.kind == "status" and node_index == 2:
                            text_width -= 2 * CHIP_X
                            column_height += 2 * CHIP_Y
                        if len(display) > 1:
                            if any(
                                estimated_lines(text, fp, column_width) != 1
                                for text, fp, _ in display
                            ):
                                return "分层重点的单行文字超出并排区域宽度"
                            needed = 1
                            text_height = sum(fp * 1.2 for _, fp, _ in display)
                            text_height += (len(display) - 1) * GAPS[PAIR_CONTENT_GAP]
                        else:
                            if display:
                                value, font, _ = display[0]
                            needed = estimated_lines(value, font, text_width)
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
                    heights.append(column_height)
                if paired:
                    if max(heights[1:]) > PAIR_HEIGHT:
                        return "并排区域高度不足"
                    used += heights[0] + GAPS[root_node.gap] + PAIR_HEIGHT
                elif grouped:
                    used += sum(heights) + (len(columns) - 1) * GAPS[root_node.gap]
                else:
                    used += heading_height + max(
                        [METRIC_WIDE_RULE_HEIGHT, *heights] if wide else heights
                    )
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
            issues[original.size] = make_issue(
                "TEXT_LAYOUT_NEEDS_CLARIFICATION",
                f"variants/{index}",
                f"{original.size}（{width:g}×{height:g} vp）：{problem}。",
            )
            continue
        if candidate != original:
            result.variants[index] = candidate
            changed.append(original.size)
    if changed:
        result.revision += 1
    return TextRepairProposal(result, tuple(changed), issues)
