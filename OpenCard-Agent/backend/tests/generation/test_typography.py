import hashlib
import zipfile
from pathlib import Path

from opencard.contracts import CardSpec, LayoutSpec, parse_contract, serialize_contract
from opencard.contracts.display import DisplayTargets
from opencard.generation import generate_project
from opencard.generation.text_repair import propose_text_repair

ROOT = Path(__file__).resolve().parents[3]
OLD = ROOT / "docs/logs/multisize-task-20261116"
FIXTURE = ROOT / "backend/tests/fixtures/adaptation_scenarios"
UI = "entry/src/main/ets/widget/pages/WidgetCard.ets"


def test_larger_type_and_top_alignment_keep_original_compact_branch(tmp_path):
    # Compare actual ArkTS against the previous accepted source archive, not this policy table.
    snapshot = generate_project(
        OLD / "card-spec.json",
        OLD / "layout-spec.json",
        ROOT / "examples/baseline-card",
        ROOT / "schemas/examples/v0.1/source-manifest.json",
        tmp_path / "source",
    )
    with zipfile.ZipFile(OLD / "delivered-source.zip") as archive:
        previous = archive.read(UI).decode()
    current = (snapshot.path / UI).read_text()
    assert current.split("} else if")[0] == previous.split("} else if")[0]
    middle = current.split("} else if")[1].split("} else {")[0]
    large = current.split("} else {")[1]
    assert ".fontSize(20)" in middle and ".fontSize(16)" in middle
    assert ".fontSize(24)" in large and ".fontSize(18)" in large and ".fontSize(14)" in large
    assert ".justifyContent(FlexAlign.Start)" in large


def test_capacity_repair_counts_new_body_font_instead_of_old_font():
    card = parse_contract("card-spec", (FIXTURE / "normal-card.json").read_bytes())
    layout = parse_contract("layout-spec", (FIXTURE / "normal-layout.json").read_bytes())
    assert isinstance(card, CardSpec) and isinstance(layout, LayoutSpec)
    card.data.sample["task"] = "学" * 34
    targets = DisplayTargets.model_validate_json(
        (ROOT / "backend/examples/display-targets-three-sizes.json").read_bytes()
    )
    proposal = propose_text_repair(card, layout, targets)
    middle = next(v for v in proposal.layout.variants if v.size == "2x4")
    # 34 full-width chars fit two lines at 14fp, but need three at the new 16fp.
    assert middle.root.children[1].max_lines == 3
    assert any(issue.code == "TEXT_LAYOUT_NEEDS_CLARIFICATION" for issue in proposal.issues)
    assert card.data.sample["task"] == "学" * 34  # No summarization to make it fit.


def test_empty_state_capacity_checks_actual_rendered_text_and_size(tmp_path):
    card = parse_contract("card-spec", (FIXTURE / "empty-card.json").read_bytes())
    layout = parse_contract("layout-spec", (FIXTURE / "empty-layout.json").read_bytes())
    assert isinstance(card, CardSpec) and isinstance(layout, LayoutSpec)
    for variant in layout.variants:
        variant.empty_state = "暂无任务，请稍后查看。" * 20
    targets = DisplayTargets.model_validate_json(
        (ROOT / "backend/examples/display-targets-three-sizes.json").read_bytes()
    )
    before = serialize_contract(card)
    proposal = propose_text_repair(card, layout, targets)
    assert len(proposal.issues) == 3 and all(
        i.code == "TEXT_LAYOUT_NEEDS_CLARIFICATION" for i in proposal.issues
    )
    assert serialize_contract(card) == before
    # The business empty-state path also uses the size-specific policy when rendered.
    cp, lp = tmp_path / "card.json", tmp_path / "layout.json"
    cp.write_bytes(before)
    layout.card_spec_ref.sha256 = hashlib.sha256(before).hexdigest()
    lp.write_bytes(serialize_contract(layout))
    source = generate_project(
        cp,
        lp,
        ROOT / "examples/baseline-card",
        ROOT / "schemas/examples/v0.1/source-manifest.json",
        tmp_path / "source",
    )
    large = (source.path / UI).read_text().split("} else {")[1]
    assert ".fontSize(24)" in large and ".fontSize(18)" in large
