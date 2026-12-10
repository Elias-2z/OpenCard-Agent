from pathlib import Path

import pytest

from opencard.contracts.base import Size
from opencard.contracts.display import DisplayTargets
from opencard.generation.comparison import (
    Comparison,
    StackedComparison,
    comparison_layout,
    emit_comparison,
    parse_measure,
)
from opencard.generation.entries import Entry, parse_entry


@pytest.mark.parametrize(
    ("raw", "parts"),
    [
        ("104.20 元", (("104.20", " 元"),)),
        ("0 元", (("0", " 元"),)),
        ("-3℃", (("-3", "℃"),)),
        ("4 小时 20 分", (("4", " 小时"), ("20", " 分"))),
        ("4 小时 60 分", None),
        ("03-0216", None),
        ("100", None),
    ],
)
def test_comparison_measure_preserves_sign_unit_and_precision(raw, parts):
    result = parse_measure("本期", raw)
    assert (result.parts if result else None) == parts
    if result:
        assert result.raw == raw


@pytest.mark.parametrize("value", ["已备妥", "待准备", "未确认"])
def test_status_row_keeps_explicit_state(value):
    assert parse_entry("状态条目", f"转接头 · {value}") == Entry("status", "转接头", value)


def test_custom_status_preserves_text_and_missing_state_is_rejected():
    assert parse_entry("状态条目", "讲稿 · 待老师回复") == Entry("status", "讲稿", "待老师回复")
    assert parse_entry("状态条目", "讲稿") is None


@pytest.mark.parametrize("size", ["2x2", "2x4", "4x4"])
def test_large_measurements_use_stacked_comparison(size: Size):
    main = parse_measure("10 月", "123456.78 千瓦时")
    prior = parse_measure("9 月", "98765.43 千瓦时")
    assert main and prior
    plan = Comparison("园区用电对照", main, prior, (), True)
    targets = DisplayTargets.model_validate_json(
        (
            Path(__file__).resolve().parents[2] / "examples/display-targets-three-sizes.json"
        ).read_bytes()
    )
    layout = comparison_layout(plan, size, targets)
    assert isinstance(layout, StackedComparison)
    source = "\n".join(emit_comparison(plan, size, 0, layout))
    assert 'Text("123456.78")' in source and 'Text("98765.43")' in source
    assert source.count(r"\u5343\u74e6\u65f6") == 2
