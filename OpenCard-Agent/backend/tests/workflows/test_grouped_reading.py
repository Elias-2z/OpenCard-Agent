import importlib
import json
from pathlib import Path

import pytest

from opencard.contracts import serialize_contract
from opencard.contracts.layout import Column, FieldText, Text
from opencard.generation.static import UI

ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.parametrize(
    ("sample", "height", "grouped", "wrapped_field"),
    [
        ("long-book", None, True, "book_title"),
        ("long-goal", None, True, "session_goal"),
        ("invalid-pages", None, True, None),
        ("long-book", 280.0, True, "book_title"),
        ("long-both", None, False, "book_title"),
    ],
)
def test_reading_groups_prioritize_complete_text(
    monkeypatch, sample, height, grouped, wrapped_field
):
    monkeypatch.syspath_prepend(str(ROOT / "workflows/card-generation/example"))
    replay = importlib.import_module("replay_grouped_reading")
    card, baseline, targets = replay.read_inputs(sample)
    if height is not None:
        profiles = tuple(p.model_copy(update={"height_vp": height}) for p in targets.profiles)
        targets = targets.model_copy(update={"profiles": profiles})

    result, uses_groups = replay.select_grouping(baseline, card, targets)

    assert uses_groups is grouped
    root = result.variants[0].root
    assert isinstance(root, Column)
    nodes = (
        [node for section in root.children for node in section.children]
        if grouped
        else root.children
    )
    bound = {
        node.value.field: node
        for node in nodes
        if isinstance(node, Text) and isinstance(node.value, FieldText)
    }
    assert set(bound) == {"book_title", "reading_progress", "session_goal"}
    if wrapped_field:
        assert bound[wrapped_field].max_lines >= 2 and bound[wrapped_field].overflow == "wrap"


@pytest.mark.parametrize(
    ("sample", "paired"),
    [("normal", True), ("long-goal", False), ("invalid-pages", True)],
)
def test_paired_reading_preserves_goal_in_text_layout(tmp_path, monkeypatch, sample, paired):
    monkeypatch.syspath_prepend(str(ROOT / "workflows/card-generation/example"))
    replay = importlib.import_module("replay_grouped_reading")
    card, baseline, targets = replay.read_inputs(sample)
    layout, grouped, selected_pair = replay.select_pair(baseline, card, targets)
    assert grouped and paired == selected_pair
    card_path = tmp_path / "card.json"
    card_path.write_bytes(serialize_contract(card))
    snapshot = replay.write_snapshot(
        tmp_path / "candidate",
        card_path,
        layout,
        grouped_reading=grouped,
        paired_reading=selected_pair,
    )
    ui = (snapshot.path / UI).read_text()
    assert ("Row({" in ui) == paired
    assert "Progress({" not in ui
    if paired:
        goal = ("今晚读", "20页")
        assert "".join(goal) == card.data.sample["session_goal"]
        prefix, amount = (f"Text({json.dumps(part)})" for part in goal)
        assert 0 <= ui.find(prefix) < ui.find(amount)
    else:
        assert json.dumps(card.data.sample["session_goal"], ensure_ascii=True) in ui
