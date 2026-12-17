import hashlib
import json
from pathlib import Path

import pytest

from opencard.contracts import parse_contract
from opencard.contracts.internal import PortError
from opencard.generation import generate_project, verify_snapshot

ROOT = Path(__file__).resolve().parents[3]
FIXTURE = ROOT / "backend/tests/fixtures/smoke_static_2x2"
TEMPLATE = ROOT / "examples/baseline-card"
MANIFEST = ROOT / "schemas/examples/v0.1/source-manifest.json"
UI = "entry/src/main/ets/widget/pages/WidgetCard.ets"


def generate(tmp_path, card=None, layout=None, manifest=MANIFEST):
    card = card or json.loads((FIXTURE / "card-spec.json").read_text())
    layout = layout or json.loads((FIXTURE / "layout-spec.json").read_text())
    cp, lp = tmp_path / "card.json", tmp_path / "layout.json"
    cp.write_text(json.dumps(card, ensure_ascii=False))
    layout["cardSpecRef"]["sha256"] = hashlib.sha256(cp.read_bytes()).hexdigest()
    lp.write_text(json.dumps(layout, ensure_ascii=False))
    return generate_project(cp, lp, TEMPLATE, manifest, tmp_path / "project")


def test_complete_project_and_unchanged_template(tmp_path):
    before = {
        f["path"]: hashlib.sha256((TEMPLATE / f["path"]).read_bytes()).hexdigest()
        for f in json.loads(MANIFEST.read_text())["files"]
    }
    snapshot = generate(tmp_path)
    verify_snapshot(snapshot)
    assert len(snapshot.manifest.files) == len(before)
    assert (snapshot.path / "entry/src/main/module.json5").exists()
    form = json.loads(
        (snapshot.path / "entry/src/main/resources/base/profile/form_config.json").read_text()
    )
    assert form["forms"][0]["name"] == "weekly_study"
    assert form["forms"][0]["supportDimensions"] == ["2*2"]
    assert not (snapshot.path / "local.properties").exists()
    hint = (snapshot.path / "entry/src/main/ets/pages/Index.ets").read_text()
    assert json.dumps("请从桌面的服务卡片列表添加“本周学习”卡片。", ensure_ascii=True) in hint
    assert all(
        hashlib.sha256((TEMPLATE / f).read_bytes()).hexdigest() == digest
        for f, digest in before.items()
    )
    # The original schema remains valid for the generated snapshot.
    from opencard.contracts import serialize_contract

    assert parse_contract("source-manifest", serialize_contract(snapshot.manifest))


def test_text_is_escaped_as_data(tmp_path):
    card = json.loads((FIXTURE / "card-spec.json").read_text())
    value = '" ); malicious() //\n${not_code}\\\u2028'
    card["data"]["sample"]["task"] = value
    snapshot = generate(tmp_path, card=card)
    source = (snapshot.path / UI).read_text()
    assert "Text(" + json.dumps(value, ensure_ascii=True) + ")" in source
    assert "\\u2028" in source


def test_existing_output_is_preserved(tmp_path):
    output = tmp_path / "project"
    output.mkdir()
    sentinel = output / "user.txt"
    sentinel.write_text("keep")
    with pytest.raises(PortError) as exc:
        generate(tmp_path)
    assert exc.value.code == "OUTPUT_EXISTS"
    assert sentinel.read_text() == "keep"


def test_changed_template_manifest_is_rejected(tmp_path):
    data = json.loads(MANIFEST.read_text())
    data["files"][0]["sha256"] = "0" * 64
    manifest = tmp_path / "bad-manifest.json"
    manifest.write_text(json.dumps(data))
    with pytest.raises(PortError) as exc:
        generate(tmp_path, manifest=manifest)
    assert exc.value.code == "TEMPLATE_HASH_MISMATCH"
    assert not (tmp_path / "project").exists()


@pytest.mark.parametrize("change", ["row", "missing", "duplicate", "field_type", "multi_size"])
def test_unsupported_or_invalid_inputs_fail_closed(tmp_path, change):
    card = json.loads((FIXTURE / "card-spec.json").read_text())
    layout = json.loads((FIXTURE / "layout-spec.json").read_text())
    root = layout["variants"][0]["root"]
    if change == "row":
        root["type"] = "row"
    if change == "missing":
        root["children"].pop()
    if change == "duplicate":
        root["children"][1]["id"] = root["id"]
    if change == "field_type":
        card["data"]["sample"]["task"] = 123
    if change == "multi_size":
        card["sizes"].append("2x4")
    with pytest.raises(PortError):
        generate(tmp_path, card, layout)
    assert not (tmp_path / "project").exists()


def test_snapshot_detects_changed_source(tmp_path):
    snapshot = generate(tmp_path)
    (snapshot.path / UI).write_text("changed")
    with pytest.raises(PortError) as exc:
        verify_snapshot(snapshot)
    assert exc.value.code == "SOURCE_HASH_MISMATCH"


@pytest.mark.parametrize("extra", ["unexpected.ets", "entry/src/main/ets/build/unexpected.ets"])
def test_snapshot_detects_extra_source(tmp_path, extra):
    snapshot = generate(tmp_path)
    target = snapshot.path / extra
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("extra")
    with pytest.raises(PortError) as exc:
        verify_snapshot(snapshot)
    assert exc.value.code == "SOURCE_SET_MISMATCH"


def test_snapshot_rejects_symlink(tmp_path):
    snapshot = generate(tmp_path)
    (snapshot.path / "alias").symlink_to(TEMPLATE, target_is_directory=True)
    with pytest.raises(PortError) as exc:
        verify_snapshot(snapshot)
    assert exc.value.code == "UNSAFE_PATH"


def test_layout_must_reference_exact_card_bytes(tmp_path):
    layout = json.loads((FIXTURE / "layout-spec.json").read_text())
    layout["cardSpecRef"]["sha256"] = "0" * 64
    lp = tmp_path / "layout.json"
    lp.write_text(json.dumps(layout))
    with pytest.raises(PortError) as exc:
        generate_project(FIXTURE / "card-spec.json", lp, TEMPLATE, MANIFEST, tmp_path / "project")
    assert exc.value.code == "SPEC_REFERENCE_MISMATCH"


def test_snapshot_excludes_only_known_build_outputs_and_local_sdk_config(tmp_path, monkeypatch):
    snapshot = generate(tmp_path)
    cache = snapshot.path / "entry/build/cache.txt"
    cache.parent.mkdir(parents=True)
    cache.write_text("generated build output")
    original = Path.iterdir

    def reject_build_walk(directory):
        assert directory != cache.parent, "SDK build caches must be pruned before traversal"
        return original(directory)

    monkeypatch.setattr(Path, "iterdir", reject_build_walk)
    (snapshot.path / "local.properties").write_text("sdk.dir=/local/sdk")
    verify_snapshot(snapshot)
    (snapshot.path / "entry/src/main/ets/extra.ets").write_text("unexpected source")
    with pytest.raises(PortError) as exc:
        verify_snapshot(snapshot)
    assert exc.value.code == "SOURCE_SET_MISMATCH"


def test_publication_failure_removes_only_its_new_output(tmp_path):
    from unittest.mock import patch

    with patch("opencard.generation.static.shutil.move", side_effect=OSError("injected")):
        with pytest.raises(OSError):
            generate(tmp_path)
    assert not (tmp_path / "project").exists()
    assert not list(tmp_path.glob(".generate-*"))


def three_sizes():
    source = ROOT / "backend/tests/fixtures/static_three_sizes"
    return (
        json.loads((source / "card-spec.json").read_text()),
        json.loads((source / "layout-spec.json").read_text()),
    )


def test_three_sizes_have_real_distinct_branches_and_binding(tmp_path):
    card, layout = three_sizes()
    snapshot = generate(tmp_path, card, layout)
    verify_snapshot(snapshot)
    form = json.loads(
        (snapshot.path / "entry/src/main/resources/base/profile/form_config.json").read_text()
    )["forms"][0]
    assert form["supportDimensions"] == ["2*2", "2*4", "4*4"]
    assert form["defaultDimension"] == "2*2"
    code = (snapshot.path / UI).read_text()
    assert "this.dimension === 2" in code and "this.dimension === 3" in code
    assert code.count(".height('100%')") == 3
    assert code.count(json.dumps(card["data"]["sample"]["note"], ensure_ascii=True)) == 1
    ability_path = snapshot.path / "entry/src/main/ets/entryformability/EntryFormAbility.ets"
    ability = ability_path.read_text()
    assert "FormParam.DIMENSION_KEY" in ability and "{ dimension:" in ability


@pytest.mark.parametrize("change", ["missing_variant", "missing_required", "duplicate_node"])
def test_multi_size_does_not_hide_errors_in_later_variants(tmp_path, change):
    card, layout = three_sizes()
    if change == "missing_variant":
        layout["variants"].pop()
    elif change == "missing_required":
        layout["variants"][-1]["root"]["children"].pop()
    else:
        layout["variants"][-1]["root"]["id"] = layout["variants"][0]["root"]["id"]
    with pytest.raises(PortError):
        generate(tmp_path, card, layout)
    assert not (tmp_path / "project").exists()
