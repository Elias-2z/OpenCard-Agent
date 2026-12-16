"""Offline projections are data previews, not SDK-render or visual evidence."""

import json

import pytest
from test_library import ROOT, seed

from opencard.contracts import CardSpec, LayoutSpec
from opencard.contracts.display import DisplayTargets
from opencard.generation.presentation import select_presentation
from opencard.library.presentation import project

pytest_plugins = ["test_library"]
SCENARIOS = ROOT / "backend/tests/fixtures/adaptation_scenarios"


def metric():
    card = CardSpec.model_validate_json((SCENARIOS / "normal-card.json").read_bytes())
    card.title = "打印余额"
    card.data.fields[0].label = "余额"
    card.data.sample["task"] = "125.50 元"
    layout = LayoutSpec.model_validate_json((SCENARIOS / "normal-layout.json").read_bytes())
    for variant in layout.variants:
        variant.root.children[0].value.literal = card.title
    targets = DisplayTargets.model_validate_json(
        (ROOT / "backend/examples/display-targets-three-sizes.json").read_bytes()
    )
    selection = select_presentation(card, layout, targets, "显示余额")
    return card, selection, targets


def publish(system, *, matching=True, mode=None):
    card, selection, _ = metric()
    view, _ = seed(
        system,
        card_payload=card.model_dump(mode="json", by_alias=True, exclude_none=True),
        layout_payload=selection.layout.model_dump(mode="json", by_alias=True, exclude_none=True),
    )
    library = system[2]
    work = library.index(view.request_id)
    record = {
        "kind": "text_capacity_estimate",
        "proposedLayoutSha256": work.refs["layout_spec"].sha256 if matching else "0" * 64,
        "presentation": mode if mode is not None else selection.modes,
        "metricFields": selection.metric_fields,
    }
    library.tasks.publications.publish(
        library.context(work), "raw_log", json.dumps(record).encode()
    )
    return work


def test_metric_uses_hash_bound_decision_preserves_precision_and_per_size_rows(system):
    work = publish(system)
    client, _, _, _, headers, _ = system
    for size in work.sizes:
        result = client.get(f"/v1/works/{work.work_id}/previews?size={size}", headers=headers)
        assert result.status_code == 200
        data = result.json()
        face = data["face"]
        assert data["kind"] == "APP_RENDER" and "items" not in data
        assert face["kind"] == "metric" and face["size"] == size
        assert face["headline"] == "125.50" and face["unit"].strip() == "元"
        assert any(row["value"] == "周五 20:00" for row in face["rows"])
        if size == "4x4":
            assert any("先整理需求" in row["value"] for row in face["rows"])


@pytest.mark.parametrize("mode", [None, {"2x2": "text_fallback"}])
def test_stale_or_unrecognized_decisions_never_reselect_metric(system, mode):
    work = publish(system, matching=mode is not None, mode=mode)
    result = system[0].get(f"/v1/works/{work.work_id}/previews", headers=system[4]).json()
    assert "face" not in result


def test_non_json_logs_do_not_break_old_reading_previews(system):
    view, _ = seed(system, reading=True)
    library = system[2]
    work = library.index(view.request_id)
    library.tasks.publications.publish(library.context(work), "raw_log", b"compiler output")
    result = system[0].get(f"/v1/works/{work.work_id}/previews", headers=system[4]).json()
    assert result["kind"] == "APP_RENDER" and result["card"]["completed"] == 80


def test_activity_progress_reuses_validated_face_without_inventing_values():
    raw = json.loads(
        (ROOT / "backend/tests/fixtures/final_acceptance/progress-b.json").read_bytes()
    )
    base = json.loads((SCENARIOS / "normal-card.json").read_bytes())
    base.update(raw["fixedResponses"][0]["payload"])
    card = CardSpec.model_validate(base)
    layout_raw = json.loads((SCENARIOS / "normal-layout.json").read_bytes())
    layout_raw.update(raw["fixedResponses"][1]["payload"])
    layout = LayoutSpec.model_validate(layout_raw)
    _, _, targets = metric()
    selection = select_presentation(card, layout, targets, raw["description"])
    assert selection.modes
    for size, mode in selection.modes.items():
        face = project(card, selection.layout, targets, size, mode)
        assert face is not None
        assert face.kind == "progress" and face.progress == 7 and face.total == 18
        assert face.unit == "份"


def test_entry_projection_keeps_code_pairs_and_size_omissions():
    card, _, targets = metric()
    card.title = "待取包裹"
    pairs = [("东门柜", "00-1234"), ("南门驿站", "02-0304"), ("西区柜", "11-0042")]
    for field, info, pair in zip(card.data.fields, card.information, pairs, strict=True):
        field.label = "取件条目"
        info.label = "取件条目"
        card.data.sample[field.id] = " · ".join(pair)
        info.required_in = ["2x2", "2x4", "4x4"] if field.id == "task" else ["2x4", "4x4"]
    layout = LayoutSpec.model_validate_json((SCENARIOS / "normal-layout.json").read_bytes())
    # Adjust bindings to the explicit information required for each size.
    for variant in layout.variants:
        variant.root.children[0].value.literal = card.title
        if variant.size == "2x2":
            variant.root.children = variant.root.children[:2]
        elif variant.size == "2x4":
            extra = layout.variants[-1].root.children[-1].model_copy(deep=True)
            extra.id = "wide_note"
            variant.root.children.append(extra)
    for size in card.sizes:
        face = project(card, layout, targets, size, "entry_list")
        assert face is not None
        expected = pairs[:1] if size == "2x2" else pairs
        assert [(row.label, row.value) for row in face.rows] == expected


def test_checklist_projection_preserves_custom_item_names_and_statuses():
    card, _, targets = metric()
    card.title = "答辩准备"
    expected = [("打印讲稿", "待准备"), ("演示稿", "已备妥"), ("转接头", "已备妥")]
    for field, info, pair in zip(card.data.fields, card.information, expected, strict=True):
        field.label = "状态条目"
        info.label = "状态条目"
        info.required_in = ["2x2", "2x4", "4x4"] if field.id == "task" else ["2x4", "4x4"]
        card.data.sample[field.id] = " · ".join(pair)
    layout = LayoutSpec.model_validate_json((SCENARIOS / "normal-layout.json").read_bytes())
    for variant in layout.variants:
        variant.root.children[0].value.literal = card.title
        if variant.size == "2x2":
            variant.root.children = variant.root.children[:2]
        elif variant.size == "2x4":
            extra = layout.variants[-1].root.children[-1].model_copy(deep=True)
            extra.id = "wide_checklist_note"
            variant.root.children.append(extra)
        face = project(card, layout, targets, variant.size, "entry_list")
        assert face is not None
        assert [(row.label, row.value) for row in face.rows] == (
            expected[:1] if variant.size == "2x2" else expected
        )


def test_unusable_optional_metadata_does_not_suppress_valid_reading_data(system, monkeypatch):
    view, _ = seed(system, reading=True)
    library = system[2]
    work = library.index(view.request_id)

    def invalid(_):
        raise ValueError("Unusable optional frozen target metadata")

    monkeypatch.setattr(library, "preview_targets", invalid)
    # Direct library preview uses the same instance patched here.
    from opencard.library.previews import preview

    result = preview(library, work, "2x2")
    assert result["kind"] == "APP_RENDER" and result["card"]["completed"] == 80
    assert result["resourceStatus"] == "PARTIAL"
