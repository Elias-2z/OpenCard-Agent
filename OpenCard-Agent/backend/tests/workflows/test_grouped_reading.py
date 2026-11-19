import importlib
from pathlib import Path

import pytest

from opencard.contracts.layout import Column, FieldText, Text

ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.parametrize(
    ("sample", "height", "grouped", "has_bar", "wrapped_field"),
    [
        ("long-book", None, True, True, "book_title"),
        ("long-goal", None, True, True, "session_goal"),
        ("invalid-pages", None, True, False, None),
        ("long-book", 280.0, True, False, "book_title"),
        ("long-both", None, False, False, "book_title"),
    ],
)
def test_reading_groups_prioritize_complete_text(
    monkeypatch, sample, height, grouped, has_bar, wrapped_field
):
    monkeypatch.syspath_prepend(str(ROOT / "workflows/card-generation/example"))
    replay = importlib.import_module("replay_grouped_reading")
    card, baseline, targets = replay.read_inputs(sample)
    if height is not None:
        profiles = tuple(p.model_copy(update={"height_vp": height}) for p in targets.profiles)
        targets = targets.model_copy(update={"profiles": profiles})

    result, progress_field, uses_groups = replay.select_grouping(baseline, card, targets)

    assert uses_groups is grouped
    assert progress_field == ("reading_progress" if has_bar else None)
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
