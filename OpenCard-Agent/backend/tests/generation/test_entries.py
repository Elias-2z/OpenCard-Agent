from pathlib import Path

import pytest

from opencard.contracts.display import DisplayTargets
from opencard.generation.entries import (
    Entry,
    EntryList,
    entry_list_density,
    entry_list_fits,
    parse_entry,
)


@pytest.mark.parametrize(
    ("label", "raw", "result"),
    [
        ("取件条目", "南门驿站 · 03-0216", Entry("pickup", "南门驿站", "03-0216")),
        ("取件条目", "南门驿站 · 000007", Entry("pickup", "南门驿站", "000007")),
        ("取件条目", "南门驿站", None),
        ("取件条目", "南门驿站 · 03-0216 · 北门", None),
        ("取件条目", "南门驿站 · \n03-0216", None),
        ("其它说明", "南门驿站 · 03-0216", None),
        (
            "课表条目",
            "08:30 · 软件工程 · 博学楼 302",
            Entry("course", "软件工程", "08:30", "博学楼 302"),
        ),
        ("课表条目", "08:30 · 数据结构", Entry("course", "数据结构", "08:30")),
        ("课表条目", "25:70 · 软件工程", None),
    ],
)
def test_parse_entry_preserves_pairs_and_uses_only_explicit_shapes(label, raw, result):
    assert parse_entry(label, raw) == result


def test_checked_capacity_keeps_repeated_times_and_rejects_overlong_entries():
    targets = DisplayTargets.model_validate_json(
        (
            Path(__file__).resolve().parents[2] / "examples/display-targets-three-sizes.json"
        ).read_bytes()
    )
    rows = (
        Entry("course", "软件工程", "08:30"),
        Entry("course", "数据结构", "08:30"),
        Entry("course", "计算机网络", "14:00"),
    )
    assert entry_list_fits(EntryList("明日课表", rows, False), "2x4", targets)
    assert not entry_list_fits(EntryList("明日课表", (*rows, rows[0]), False), "2x4", targets)
    long_name = Entry("pickup", "很长的取件站点名称" * 3, "03-0216")
    assert not entry_list_fits(EntryList("待取包裹", (long_name,), True), "2x2", targets)


def test_dense_pickup_layout_respects_the_size_specific_row_budget():
    targets = DisplayTargets.model_validate_json(
        (
            Path(__file__).resolve().parents[2] / "examples/display-targets-three-sizes.json"
        ).read_bytes()
    )
    rows = tuple(Entry("pickup", "南门驿站", f"03-{index:04d}") for index in range(6))
    small = EntryList("待取包裹", rows[:3], True)
    wide = EntryList("待取包裹", rows[:5], True)
    assert entry_list_density(small, "2x2", targets) == "compact_pickup"
    assert entry_list_density(wide, "2x4", targets) == "compact_pickup"
    assert not entry_list_fits(wide, "2x2", targets)
    assert not entry_list_fits(EntryList("待取包裹", rows, True), "2x4", targets)
