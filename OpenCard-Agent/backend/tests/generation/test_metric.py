from pathlib import Path

import pytest

from opencard.contracts import CardSpec, LayoutSpec
from opencard.contracts.display import DisplayTargets
from opencard.contracts.layout import Column, LiteralText, Text
from opencard.generation.metric import metric_parts
from opencard.generation.presentation import select_presentation

ROOT = Path(__file__).resolve().parents[3]
FIXTURES = ROOT / "backend/tests/fixtures/adaptation_scenarios"


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("0 项", ("0", " 项")),
        ("125.50 元", ("125.50", " 元")),
        ("-3℃", ("-3", "℃")),
        ("03-0216", None),
        ("003 件", None),
        ("08:30", None),
        ("3/8 项", None),
        ("12", None),
        ("4小时20分", None),
    ],
)
def test_metric_keeps_sign_precision_and_unit(value, expected):
    assert metric_parts(value) == expected


@pytest.mark.parametrize(
    ("value", "description", "selected"),
    [
        ("36 张", "显示打印余额", {"2x2", "2x4", "4x4"}),
        ("125.50 元", "显示明确账户余额", {"2x2", "2x4", "4x4"}),
        ("12345678.90 元", "显示完整的账户余额", {"2x4", "4x4"}),
        ("876.54 千瓦时", "显示完整的用量", {"2x2", "2x4", "4x4"}),
        ("0 张", "只用文字显示打印余额", set()),
        ("12345678901234567 张", "显示打印余额", set()),
    ],
)
def test_metric_selection_preserves_text_when_size_or_intent_requires_it(
    value, description, selected
):
    card = CardSpec.model_validate_json((FIXTURES / "normal-card.json").read_bytes())
    card.title = "账户余额"
    card.data.fields[0].label = "余额"
    card.data.sample["task"] = value
    layout = LayoutSpec.model_validate_json((FIXTURES / "normal-layout.json").read_bytes())
    for variant in layout.variants:
        assert isinstance(variant.root, Column)
        heading = variant.root.children[0]
        assert isinstance(heading, Text)
        heading.value = LiteralText(literal=card.title)
    targets = DisplayTargets.model_validate_json(
        (ROOT / "backend/examples/display-targets-three-sizes.json").read_bytes()
    )
    result = select_presentation(card, layout, targets, description)
    assert result.metric_fields.keys() == selected
    for original, actual in zip(layout.variants, result.layout.variants, strict=True):
        assert actual.omitted_information == original.omitted_information
        if original.size not in selected:
            assert actual == original
