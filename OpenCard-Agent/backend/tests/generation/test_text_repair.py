from pathlib import Path

from opencard.contracts import CardSpec, LayoutSpec, parse_contract, serialize_contract
from opencard.contracts.display import DisplayTargets
from opencard.generation.text_repair import propose_text_repair

ROOT = Path(__file__).resolve().parents[3]
FIXTURE = ROOT / "backend/tests/fixtures/adaptation_scenarios"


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
