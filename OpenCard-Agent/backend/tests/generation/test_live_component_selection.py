from pathlib import Path

import pytest

from opencard.contracts import CardSpec, LayoutSpec
from opencard.contracts.display import DisplayTargets
from opencard.contracts.layout import Column, LiteralText, Text
from opencard.generation.comparison import comparison
from opencard.generation.entries import entry_list
from opencard.generation.presentation import select_presentation
from opencard.generation.timeline import schedule_highlight, schedule_text

BACKEND = Path(__file__).resolve().parents[2]
FIXTURES = BACKEND / "tests/fixtures/live_component_selection"


def load_case(scenario):
    root = FIXTURES / scenario
    return (
        CardSpec.model_validate_json((root / "card-spec.json").read_bytes()),
        LayoutSpec.model_validate_json((root / "layout-agent-candidate.json").read_bytes()),
    )


@pytest.mark.parametrize(
    ("scenario", "mode"),
    [("trip-checklist", "entry_list"), ("electricity-compare", "comparison")],
)
def test_original_model_payloads_select_components_at_all_target_sizes(scenario, mode):
    card, layout = load_case(scenario)
    targets = DisplayTargets.model_validate_json(
        (BACKEND / "examples/display-targets-three-sizes.json").read_bytes()
    )
    result = select_presentation(card, layout, targets, card.intent)
    assert result.modes == dict.fromkeys(card.sizes, mode)


def test_status_summary_keeps_the_unique_matched_row_without_repeating_it():
    card, layout = load_case("trip-checklist")
    small, wide, large = [entry_list(card, variant) for variant in layout.variants]
    assert small and wide and large
    assert [row.name for row in small.rows] == ["打印行程单"]
    assert [row.name for row in wide.rows] == ["身份证", "演示电脑", "打印行程单"]
    assert [row.name for row in large.rows] == ["打印行程单", "身份证", "演示电脑"]
    assert {plan.summary for plan in (small, wide, large)} == {"还差 1 项"}
    card.data.sample["missing_summary"] = "打印行程单待提交"
    assert entry_list(card, layout.variants[0]) is None
    assert entry_list(card, layout.variants[2]) is None


def test_checklist_restores_names_when_the_model_splits_labels_from_states():
    card, layout = load_case("trip-checklist")
    rows = {"id_card": "身份证", "demo_laptop": "演示电脑", "itinerary": "打印行程单"}
    for field in card.data.fields:
        if field.id in rows:
            label, value = card.data.sample[field.id].split(" · ")
            field.label = label
            card.data.sample[field.id] = value
    for item in card.information:
        if item.field_ids[0] in rows:
            item.label = rows[item.field_ids[0]]
    _, wide, large = layout.variants
    wide_plan = entry_list(card, wide)
    assert wide_plan
    assert [(row.name, row.value) for row in wide_plan.rows] == [
        ("身份证", "已备妥"),
        ("演示电脑", "已备妥"),
        ("打印行程单", "待准备"),
    ]
    assert isinstance(large.root, Column)
    item_index = next(
        index
        for index, node in enumerate(large.root.children)
        if isinstance(node, Text) and getattr(node.value, "field", None) == "itinerary"
    )
    caption = Text(
        id="v4x4_checklist_caption",
        type="text",
        value=LiteralText(literal="打印行程单"),
        max_lines=1,
        overflow="wrap",
    )
    large.root.children.insert(item_index, caption)
    large_plan = entry_list(card, large)
    assert large_plan
    assert [row.name for row in large_plan.rows] == ["打印行程单", "身份证", "演示电脑"]
    caption.value = LiteralText(literal="打印后交给老师")
    assert entry_list(card, large) is None


def test_comparison_preserves_raw_units_and_requires_explicit_detail_scope():
    card, layout = load_case("electricity-compare")
    large = layout.variants[-1]
    plan = comparison(card, large)
    assert plan
    assert (plan.main.label, plan.main.raw) == ("本周", "12.40 千瓦时")
    assert (plan.reference.label, plan.reference.raw) == ("上周", "15.80 千瓦时")
    assert [(row.label, row.raw) for row in plan.details] == [
        ("照明", "4.30 千瓦时"),
        ("空调", "8.10 千瓦时"),
    ]
    card.intent = card.intent.replace("列出本周照明", "列出上周照明")
    assert comparison(card, large) is None
    card.data.sample["last_week"] = "15.80 元"
    assert comparison(card, layout.variants[0]) is None


def test_comparison_reads_the_period_from_a_bound_detail_group_label():
    card, layout = load_case("electricity-compare")
    for field in card.data.fields:
        if field.id in {"lighting", "ac"}:
            card.data.sample[field.id] = f"{field.label} · {card.data.sample[field.id]}"
            field.label = "本周明细"
    large = layout.variants[-1]
    plan = comparison(card, large)
    assert plan
    assert [row.label for row in plan.details] == ["照明", "空调"]
    next(field for field in card.data.fields if field.id == "ac").label = "上周明细"
    assert comparison(card, large) is None


def test_balance_with_matching_time_range_uses_one_caption():
    card, layout = load_case("print-credit")
    targets = DisplayTargets.model_validate_json(
        (BACKEND / "examples/display-targets-2x2.json").read_bytes()
    )

    def captions():
        selected = select_presentation(card, layout, targets, card.intent)
        assert selected.metric_fields == {"2x2": "balance"}
        root = selected.layout.variants[0].root
        assert isinstance(root, Column)
        return [
            child.value.literal
            for child in root.children
            if isinstance(child, Text) and isinstance(child.value, LiteralText)
        ]

    assert captions() == ["本月打印余额"]
    assert card.data.sample["balance"] == "47.50 元"

    original = layout.variants[0].root
    assert isinstance(original, Column)
    note = original.children[-1]
    assert isinstance(note, Text)
    note.value = LiteralText(literal="本月剩余额度仅限实验室")
    assert captions() == ["本月打印余额", "本月剩余额度仅限实验室"]


def test_only_the_exact_first_scheduled_stop_is_represented_by_the_highlight():
    card, layout = load_case("three-stop-visit")
    small, wide, large = layout.variants
    for variant in (small, wide):
        assert isinstance(variant.root, Column)
        assert schedule_highlight(card, variant.root, variant.size) is None
    assert isinstance(large.root, Column)
    assert schedule_highlight(card, large.root, large.size) == (
        "v4x4_first_stop",
        "visit_schedule",
    )
    field = next(f for f in card.data.fields if f.id == "visit_schedule")
    assert schedule_text(field, card.data.sample[field.id], skip_first=True) == (
        "参观安排：10:20 去校史馆\n14:10 去北楼实验中心"
    )
    card.data.sample["first_stop"] = "09:15 · 东门集合"
    assert schedule_highlight(card, large.root, large.size) is None
    card.data.sample["first_stop"] = "10:20 · 去校史馆"
    assert schedule_highlight(card, large.root, large.size) is None
