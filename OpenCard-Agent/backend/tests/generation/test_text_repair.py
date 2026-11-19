import hashlib
from pathlib import Path

import pytest

from opencard.contracts import CardSpec, LayoutSpec, parse_contract, serialize_contract
from opencard.contracts.display import DisplayTargets, TargetDisplayProfile
from opencard.contracts.layout import Column, NodeStyle, Row, Text
from opencard.generation import generate_project
from opencard.generation.static import UI
from opencard.generation.text_repair import propose_text_repair

ROOT = Path(__file__).resolve().parents[3]
FIXTURE = ROOT / "backend/tests/fixtures/adaptation_scenarios"


def test_two_zone_checks_each_column_at_its_own_width():
    card = parse_contract("card-spec", (FIXTURE / "long-card.json").read_bytes())
    layout = parse_contract("layout-spec", (FIXTURE / "long-layout.json").read_bytes())
    assert isinstance(card, CardSpec) and isinstance(layout, LayoutSpec)
    targets = DisplayTargets.model_validate_json(
        (ROOT / "docs/logs/preview-20261116/target-plan.json").read_bytes()
    )
    variant = next(v for v in layout.variants if v.size == "2x4")
    assert isinstance(variant.root, Column)
    children = variant.root.children
    variant.root = Row(
        id="zones",
        type="row",
        gap="lg",
        children=[
            Column(id="zone_left", type="column", gap="sm", children=children[:2]),
            Column(id="zone_right", type="column", gap="sm", children=children[2:]),
        ],
    )
    default = propose_text_repair(card, layout, targets)
    assert any(
        i.location == "variants/1" and i.code == "TEXT_REPAIR_UNSUPPORTED" for i in default.issues
    )
    experimental = propose_text_repair(card, layout, targets, two_zone=True)
    issue = next(i for i in experimental.issues if i.location == "variants/1")
    assert issue.code == "TEXT_LAYOUT_NEEDS_CLARIFICATION"
    assert experimental.layout.variants[1] == variant


@pytest.mark.parametrize(
    ("value", "fits_with_bar_enabled"),
    [("80/200页", False), ("80/0页", True), ("已读80页", True)],
)
def test_reading_bar_reserves_space_only_for_a_valid_ratio(value, fits_with_bar_enabled):
    archive = ROOT / "docs/logs/two-zone-2x4-ab"
    card = parse_contract("card-spec", (archive / "reading/card-spec.json").read_bytes())
    layout = parse_contract(
        "layout-spec", (archive / "reading/after/layout-spec.json").read_bytes()
    )
    assert isinstance(card, CardSpec) and isinstance(layout, LayoutSpec)
    card.data.sample["reading_progress"] = value
    targets = DisplayTargets(
        sizes=("2x4",),
        profiles=(
            TargetDisplayProfile(
                profile_id="short-test",
                revision=1,
                runtime_os="OpenHarmony",
                api_version=20,
                host="test",
                size="2x4",
                width_vp=285.0,
                height_vp=118.0,
                provenance="synthetic",
                evidence="Only the text layout fits",
            ),
        ),
        data_case_ids=("normal",),
    )
    options = {"compact_focus": True, "two_zone": True}
    assert not propose_text_repair(card, layout, targets, **options).issues
    candidate = propose_text_repair(
        card, layout, targets, **options, reading_progress_field="reading_progress"
    )
    assert (not candidate.issues) == fits_with_bar_enabled


def test_grouped_reading_accounts_for_stacked_sections_and_requires_opt_in(tmp_path):
    archive = ROOT / "docs/logs/deepseek-varied-cards-20261117/reading"
    card = parse_contract("card-spec", (archive / "card-spec.json").read_bytes())
    layout = parse_contract("layout-spec", (archive / "layout-spec.json").read_bytes())
    assert isinstance(card, CardSpec) and isinstance(layout, LayoutSpec)
    card.sizes = ["4x4"]
    for info in card.information:
        info.required_in = ["4x4"]
    layout.variants = [v for v in layout.variants if v.size == "4x4"]
    root = layout.variants[0].root
    assert isinstance(root, Column)
    heading, title, progress, goal = root.children
    assert isinstance(heading, Text) and isinstance(progress, Text)
    progress.style = NodeStyle(role="hero")
    root.gap = "lg"
    root.children = [
        Column(id="test_heading", type="column", gap="sm", children=[heading, title]),
        Column(
            id="test_progress",
            type="column",
            gap="md",
            children=[heading.model_copy(update={"id": "test_progress_label"}), progress],
        ),
        Column(
            id="test_goal",
            type="column",
            gap="sm",
            children=[heading.model_copy(update={"id": "test_goal_label"}), goal],
        ),
    ]
    targets = DisplayTargets(
        sizes=("4x4",),
        profiles=(
            TargetDisplayProfile(
                profile_id="short-test",
                revision=1,
                runtime_os="OpenHarmony",
                api_version=20,
                host="test",
                size="4x4",
                width_vp=285.0,
                height_vp=252.0,
                provenance="synthetic",
                evidence="The groups fit only without the track",
            ),
        ),
        data_case_ids=("normal",),
    )
    assert not propose_text_repair(card, layout, targets, grouped_reading=True).issues
    with_bar = propose_text_repair(
        card, layout, targets, grouped_reading=True, reading_progress_field="reading_progress"
    )
    assert len(with_bar.issues) == 1 and "高度" in with_bar.issues[0].message

    card_path = tmp_path / "card.json"
    raw_card = serialize_contract(card)
    card_path.write_bytes(raw_card)
    layout.card_spec_ref = layout.card_spec_ref.model_copy(
        update={"sha256": hashlib.sha256(raw_card).hexdigest()}
    )
    layout_path = tmp_path / "layout.json"
    layout_path.write_bytes(serialize_contract(layout))
    for grouped in (False, True):
        snapshot = generate_project(
            card_path,
            layout_path,
            ROOT / "examples/baseline-card",
            ROOT / "schemas/examples/v0.1/source-manifest.json",
            tmp_path / str(grouped),
            grouped_reading=grouped,
            reading_progress_field="reading_progress",
        )
        ui = (snapshot.path / UI).read_text()
        assert ("Progress({ value: 80, total: 200" in ui) == grouped
        assert ".justifyContent(FlexAlign.Start)" in ui
        assert ("Column({ space: 12 })" in ui and ".borderRadius(18)" in ui) == grouped


def test_bounded_repair_keeps_content_and_flags_impossible_small_target():
    card = parse_contract("card-spec", (FIXTURE / "long-card.json").read_bytes())
    layout = parse_contract("layout-spec", (FIXTURE / "long-layout.json").read_bytes())
    assert isinstance(card, CardSpec) and isinstance(layout, LayoutSpec)
    targets = DisplayTargets.model_validate_json(
        (ROOT / "docs/logs/preview-20261116/target-plan.json").read_bytes()
    )
    before_card, before_layout = serialize_contract(card), serialize_contract(layout)
    result = propose_text_repair(card, layout, targets)
    assert result.changed_sizes == ("2x4", "4x4")
    assert len(result.issues) == 1 and result.issues[0].code == "TEXT_LAYOUT_NEEDS_CLARIFICATION"
    assert "132×132 vp" in result.issues[0].message
    assert "需要 6 行" in result.issues[0].message
    assert result.layout.variants[0] == layout.variants[0]
    assert result.layout.revision == layout.revision + 1
    assert serialize_contract(card) == before_card and serialize_contract(layout) == before_layout
    assert result.layout.card_spec_ref == layout.card_spec_ref
    parsed = parse_contract("layout-spec", serialize_contract(result.layout))
    assert parsed == result.layout
    for variant in result.layout.variants[1:]:
        body = variant.root.children[1]
        assert body.max_lines == {"2x4": 3, "4x4": 4}[variant.size]
        assert body.value.field == "task"
    assert result.layout.variants[1].padding == "md"
    assert result.layout.variants[1].root.gap == "sm"


def test_repair_is_bounded_and_does_not_repeat_revision_changes():
    card = parse_contract("card-spec", (FIXTURE / "long-card.json").read_bytes())
    layout = parse_contract("layout-spec", (FIXTURE / "long-layout.json").read_bytes())
    assert isinstance(card, CardSpec) and isinstance(layout, LayoutSpec)
    targets = DisplayTargets.model_validate_json(
        (ROOT / "docs/logs/preview-20261116/target-plan.json").read_bytes()
    )
    first = propose_text_repair(card, layout, targets)
    second = propose_text_repair(card, first.layout, targets)
    assert second.changed_sizes == () and second.layout == first.layout
    assert len(second.issues) == 1


def test_repair_cli_reports_partial_without_claiming_pass(tmp_path):
    import json
    import subprocess
    import sys

    command = [
        sys.executable,
        "-m",
        "opencard.orchestration.text_repair_cli",
        "--card",
        str(FIXTURE / "long-card.json"),
        "--layout",
        str(FIXTURE / "long-layout.json"),
        "--targets",
        str(ROOT / "docs/logs/preview-20261116/target-plan.json"),
        "--output",
        str(tmp_path / "proposal"),
    ]
    result = subprocess.run(command, capture_output=True, text=True, timeout=15)
    value = json.loads(result.stdout)
    assert result.returncode == 2 and value["status"] == "PARTIAL"
    assert value["changedSizes"] == ["2x4", "4x4"]
    before = (tmp_path / "proposal/layout.json").read_bytes()
    again = subprocess.run(command, capture_output=True, text=True, timeout=15)
    assert again.returncode == 2 and (tmp_path / "proposal/layout.json").read_bytes() == before
