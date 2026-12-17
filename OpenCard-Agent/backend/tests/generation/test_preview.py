import hashlib
import json
from pathlib import Path

import pytest

from opencard.contracts import serialize_contract
from opencard.generation import generate_project, verify_snapshot
from opencard.generation.preview import seed_preview_snapshot

ROOT = Path(__file__).resolve().parents[3]


def source(tmp_path):
    fixtures = ROOT / "backend/tests/fixtures/static_three_sizes"
    return generate_project(
        fixtures / "card-spec.json",
        fixtures / "layout-spec.json",
        ROOT / "examples/baseline-card",
        ROOT / "schemas/examples/v0.1/source-manifest.json",
        tmp_path / "production",
    )


@pytest.mark.parametrize("size,dimension", [("2x2", 2), ("2x4", 3), ("4x4", 4)])
def test_preview_seeds_only_local_default_and_preserves_source(tmp_path, size, dimension):
    original = source(tmp_path)
    before = serialize_contract(original.manifest)
    preview = seed_preview_snapshot(original, size, tmp_path / "preview")
    verify_snapshot(original)
    verify_snapshot(preview)
    assert serialize_contract(original.manifest) == before
    ui = "entry/src/main/ets/widget/pages/WidgetCard.ets"
    text = (preview.path / ui).read_text()
    assert f"dimension: number = {dimension};" in text
    assert preview.manifest.manifest_id == "preview_source"
    for item in preview.manifest.files:
        if item.path != ui:
            assert (original.path / item.path).read_bytes() == (
                preview.path / item.path
            ).read_bytes()
    assert json.loads(
        (preview.path / "entry/src/main/resources/base/profile/form_config.json").read_text()
    )["forms"][0]["supportDimensions"] == ["2*2", "2*4", "4*4"]
    if size != "2x2":
        assert (
            hashlib.sha256(before).digest()
            != hashlib.sha256(serialize_contract(preview.manifest)).digest()
        )


def test_preview_never_overwrites_output(tmp_path):
    original = source(tmp_path)
    output = tmp_path / "keep"
    output.mkdir()
    (output / "user.txt").write_text("keep")
    with pytest.raises(ValueError):
        seed_preview_snapshot(original, "4x4", output)
    assert (output / "user.txt").read_text() == "keep"


def test_component_preview_only_changes_verified_copy(tmp_path):
    original = source(tmp_path)
    ui = "entry/src/main/ets/widget/pages/WidgetCard.ets"
    raw = (original.path / ui).read_bytes()
    preview = seed_preview_snapshot(original, "2x4", tmp_path / "component", component_preview=True)
    verify_snapshot(preview)
    assert "@Preview\n@Component" in (preview.path / ui).read_text()
    assert "dimension: number = 3;" in (preview.path / ui).read_text()
    assert (original.path / ui).read_bytes() == raw
    with pytest.raises(ValueError, match="without preview annotations"):
        seed_preview_snapshot(preview, "2x4", tmp_path / "nested-preview", component_preview=True)


@pytest.mark.parametrize("size,dimension", [("2x2", 2), ("2x4", 3), ("4x4", 4)])
def test_locked_preview_exposes_only_the_tab_for_the_seeded_branch(tmp_path, size, dimension):
    original = source(tmp_path)
    preview = seed_preview_snapshot(original, size, tmp_path / "preview", lock_size=True)
    verify_snapshot(preview)
    verify_snapshot(original)
    ui = "entry/src/main/ets/widget/pages/WidgetCard.ets"
    profile = "entry/src/main/resources/base/profile/form_config.json"
    assert f"dimension: number = {dimension};" in (preview.path / ui).read_text()
    form = json.loads((preview.path / profile).read_text())["forms"][0]
    expected = size.replace("x", "*")
    assert form["defaultDimension"] == expected
    assert form["supportDimensions"] == [expected]
    for item in preview.manifest.files:
        if item.path not in (ui, profile):
            assert (original.path / item.path).read_bytes() == (
                preview.path / item.path
            ).read_bytes()
