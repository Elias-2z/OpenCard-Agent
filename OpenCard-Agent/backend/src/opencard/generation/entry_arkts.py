"""Native ArkUI layout for a capacity-checked entry list."""

import json

from opencard.contracts.base import Size

from .entries import (
    COMPACT_PICKUP_TYPE,
    HEADER_FP,
    LARGE_FEATURE_GAP,
    LARGE_ROW_PADDING,
    PENDING,
    PICKUP_ROW_FP,
    PICKUP_SMALL_BOTTOM,
    READY,
    ROW_DETAIL_FP,
    ROW_GAP,
    ROW_NAME_FP,
    ROW_TIME_FP,
    SMALL_FEATURE_BOTTOM,
    SMALL_FEATURE_GAP,
    STANDARD_SUMMARY,
    TIME_WIDTH,
    EntryList,
    checklist_feature_fonts,
    feature_fonts,
    pickup_feature_code_font,
)


def emit_entries(
    plan: EntryList, size: Size, level: int, *, compact_pickup: bool = False
) -> list[str]:
    lines: list[str] = []

    def emit(depth: int, line: str) -> None:
        lines.append("  " * (level + depth) + line)

    def text(
        depth: int, value: str, fp: int, color: str, modifiers: str = "", *, limit: int = 1
    ) -> None:
        emit(depth, f"Text({json.dumps(value, ensure_ascii=True)}).fontSize({fp})")
        emit(depth + 1, f".fontColor($r('app.color.{color}')).maxLines({limit}){modifiers}")

    rows = plan.rows
    emit(0, "Column() {")
    text(1, plan.title, HEADER_FP[size], "card_entry_secondary", ".fontWeight(FontWeight.Bold)")
    if plan.summary and not (size == "2x2" or (size == "4x4" and plan.feature_first)):
        text(1, plan.summary, 12, "card_accent")
    if (size == "2x2" and not compact_pickup) or (size == "4x4" and plan.feature_first):
        focus, *remaining = rows
        rows = tuple(remaining)
        name_fp, value_fp, detail_fp = feature_fonts(size, focus.kind)
        gap = SMALL_FEATURE_GAP if size == "2x2" else LARGE_FEATURE_GAP
        emit(1, f"Column({{ space: {gap} }}) {{")
        if focus.kind == "course":
            text(2, focus.value, value_fp, "card_accent", ".fontWeight(600)")
            text(2, focus.name, name_fp, "card_entry_text", ".fontWeight(FontWeight.Bold)")
            if focus.detail:
                text(2, focus.detail, detail_fp, "card_entry_secondary")
        elif focus.kind == "status":
            name_fp, value_fp, detail_fp = checklist_feature_fonts(size, plan.summary)
            limit = (
                2
                if size == "2x2" and plan.summary and not STANDARD_SUMMARY.fullmatch(plan.summary)
                else 1
            )
            state_color = (
                "card_accent" if plan.summary or focus.value in PENDING else "card_entry_secondary"
            )
            text(
                2,
                plan.summary or focus.value,
                value_fp,
                state_color,
                ".fontWeight(600)",
                limit=limit,
            )
            emit(2, ".width('100%')")
            text(2, focus.name, name_fp, "card_entry_text", ".fontWeight(FontWeight.Bold)")
            if plan.summary:
                text(2, focus.value, detail_fp, "card_entry_secondary")
        elif size == "2x2":
            code_fp = pickup_feature_code_font(size, focus.value)
            text(2, focus.value, code_fp, "card_accent", ".fontWeight(600)")
            text(2, focus.name, detail_fp, "card_entry_secondary", limit=3)
            emit(2, ".width('100%')")
        else:
            text(2, focus.name, detail_fp, "card_entry_secondary", limit=2)
            emit(2, ".width('100%')")
            text(2, focus.value, value_fp, "card_accent", ".fontWeight(600)")
        emit(1, "}")
        emit(1, ".layoutWeight(1).width('100%').alignItems(HorizontalAlign.Start)")
        if size == "2x2":
            bottom = PICKUP_SMALL_BOTTOM if focus.kind == "pickup" else SMALL_FEATURE_BOTTOM
            emit(1, f".justifyContent(FlexAlign.End).padding({{ bottom: {bottom} }})")
        else:
            emit(1, ".justifyContent(FlexAlign.Center)")
    if rows and compact_pickup:
        name_fp, code_fp, row_height = COMPACT_PICKUP_TYPE[size]
        emit(1, "Column() {")
        for index, row in enumerate(rows):
            if index or (size == "4x4" and plan.feature_first):
                emit(2, "Divider().strokeWidth(1).color($r('app.color.card_entry_rule'))")
            if size == "2x2":
                emit(2, "Column() {")
                text(3, row.value, code_fp, "card_accent", ".fontWeight(600)")
                text(3, row.name, name_fp, "card_entry_text")
                emit(2, "}.alignItems(HorizontalAlign.Start).justifyContent(FlexAlign.Center)")
            else:
                emit(2, f"Row({{ space: {ROW_GAP} }}) {{")
                text(3, row.name, name_fp, "card_entry_text", ".layoutWeight(1)", limit=2)
                text(3, row.value, code_fp, "card_accent", ".fontWeight(600)")
                emit(2, "}.alignItems(VerticalAlign.Center)")
            if size == "2x2":
                emit(2, f".width('100%').height({row_height})")
            else:
                emit(2, f".width('100%').constraintSize({{ minHeight: {row_height} }})")
        emit(1, "}.width('100%').alignItems(HorizontalAlign.Start)")
        if not (size == "4x4" and plan.feature_first):
            emit(1, ".layoutWeight(1).justifyContent(FlexAlign.Center)")
    elif rows:
        emit(1, "Column() {")
        for index, row in enumerate(rows):
            if index or (size == "4x4" and plan.feature_first):
                emit(2, "Divider().strokeWidth(1).color($r('app.color.card_entry_rule'))")
            emit(2, f"Row({{ space: {ROW_GAP} }}) {{")
            if row.kind == "course":
                text(
                    3,
                    row.value,
                    ROW_TIME_FP,
                    "card_accent",
                    f".width({TIME_WIDTH}).fontWeight(600)",
                )
                emit(3, "Column({ space: 2 }) {")
                text(4, row.name, ROW_NAME_FP, "card_entry_text", ".width('100%').fontWeight(600)")
                if row.detail:
                    text(4, row.detail, ROW_DETAIL_FP, "card_entry_secondary", ".width('100%')")
                emit(3, "}")
                emit(3, ".layoutWeight(1).alignItems(HorizontalAlign.Start)")
            elif row.kind == "status":
                text(
                    3, row.name, ROW_NAME_FP, "card_entry_text", ".layoutWeight(1).fontWeight(600)"
                )
                color = "card_accent" if row.value in PENDING else "card_entry_secondary"
                mark = "✓ " if row.value in READY else ""
                text(3, mark + row.value, 12, color, ".fontWeight(600)")
            else:
                text(3, row.name, ROW_NAME_FP, "card_entry_text", ".layoutWeight(1)", limit=2)
                text(3, row.value, PICKUP_ROW_FP[size], "card_accent", ".fontWeight(600)")
            emit(2, "}")
            pad = LARGE_ROW_PADDING if size == "4x4" else 2
            bottom = 0 if size == "4x4" and index == len(rows) - 1 else pad
            emit(2, f".width('100%').padding({{ top: {pad}, bottom: {bottom} }})")
            align = "Top" if row.detail else "Center"
            emit(2, f".alignItems(VerticalAlign.{align})")
        emit(1, "}")
        emit(1, ".width('100%').alignItems(HorizontalAlign.Start)")
        if size == "2x4" or (size == "4x4" and not plan.feature_first):
            emit(1, ".layoutWeight(1).justifyContent(FlexAlign.SpaceEvenly)")
    emit(0, "}")
    emit(0, ".width('100%').alignItems(HorizontalAlign.Start)")
    return lines
