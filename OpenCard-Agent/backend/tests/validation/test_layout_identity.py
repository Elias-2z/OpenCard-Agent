"""Global IDs are an existing LayoutSpec invariant, not a new schema version."""

from pathlib import Path

import pytest

from opencard.contracts import parse_contract, serialize_contract
from opencard.validation import check_layout_coverage
from opencard.validation.layout_identity import check_layout_identity

ROOT = Path(__file__).resolve().parents[3]
LIVE = ROOT / "docs/logs/deepseek-course-live-20261117"
FIXTURE = ROOT / "backend/tests/fixtures/static_three_sizes"


def test_saved_real_response_reports_every_duplicate_at_its_definition():
    layout = parse_contract("layout-spec", (LIVE / "layout-agent-candidate.json").read_bytes())
    before = serialize_contract(layout)
    issues = check_layout_identity(layout)
    assert len(issues) == 10
    assert issues[0].code == "DUPLICATE_NODE_ID"
    assert issues[0].location == "/variants/1/root/id"
    assert "/variants/0/root/id" in issues[0].message
    assert {i.location for i in issues} == {
        f"/variants/{v}/root" + suffix + "/id"
        for v in (1, 2)
        for suffix in ("", "/children/0", "/children/1", "/children/2", "/children/3")
    }
    assert check_layout_identity(layout) == issues
    assert serialize_contract(layout) == before


@pytest.mark.parametrize("mutation", ["sibling", "across_variant", "nested_container"])
def test_global_check_covers_leaf_and_container_identities(mutation):
    layout = parse_contract("layout-spec", (FIXTURE / "layout-spec.json").read_bytes())
    root = layout.variants[0].root
    if mutation == "sibling":
        root.children[1].id = root.children[0].id
        expected = "/variants/0/root/children/1/id"
    elif mutation == "across_variant":
        layout.variants[1].root.id = root.id
        expected = "/variants/1/root/id"
    else:
        expected = f"/variants/0/root/children/{len(root.children)}/id"
        root.children.append(root.model_copy(update={"id": root.children[0].id, "children": []}))
    issues = check_layout_identity(layout)
    assert len(issues) == 1 and issues[0].location == expected
    card = parse_contract("card-spec", (FIXTURE / "card-spec.json").read_bytes())
    assert issues[0] in check_layout_coverage(layout, card)


@pytest.mark.parametrize(
    "path", [FIXTURE / "layout-spec.json", LIVE / "local-id-repair/layout-spec.json"]
)
def test_existing_valid_global_ids_remain_accepted(path):
    layout = parse_contract("layout-spec", path.read_bytes())
    assert check_layout_identity(layout) == []
