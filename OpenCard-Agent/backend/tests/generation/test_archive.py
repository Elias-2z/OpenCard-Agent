import hashlib
import io
import zipfile
from pathlib import Path

import pytest

from opencard.contracts.internal import PortError
from opencard.generation import archive_source, generate_project

ROOT = Path(__file__).resolve().parents[3]
FIXTURE = ROOT / "backend/tests/fixtures/smoke_static_2x2"


def snapshot(tmp_path):
    return generate_project(
        FIXTURE / "card-spec.json",
        FIXTURE / "layout-spec.json",
        ROOT / "examples/baseline-card",
        ROOT / "schemas/examples/v0.1/source-manifest.json",
        tmp_path / "source",
    )


def test_archive_is_reproducible_and_contains_exact_manifest_sources(tmp_path):
    source = snapshot(tmp_path)
    (source.path / "local.properties").write_text("sdk.dir=not-portable")
    cache = source.path / "entry/build"
    cache.mkdir()
    (cache / "old.hap").write_bytes(b"old output")
    first = archive_source(source)
    assert archive_source(source) == first
    with zipfile.ZipFile(io.BytesIO(first)) as archive:
        assert set(archive.namelist()) == {file.path for file in source.manifest.files}
        for file in source.manifest.files:
            content = archive.read(file.path)
            assert len(content) == file.bytes
            assert hashlib.sha256(content).hexdigest() == file.sha256
        assert "entry/src/main/resources/base/profile/form_config.json" in archive.namelist()
        assert "entry/src/main/ets/entryformability/EntryFormAbility.ets" in archive.namelist()


@pytest.mark.parametrize("symlink", [False, True])
def test_archive_rejects_changed_source_or_symlink(tmp_path, symlink):
    source = snapshot(tmp_path)
    target = source.path / source.manifest.files[0].path
    if symlink:
        other = tmp_path / "external"
        target.rename(other)
        target.symlink_to(other)
    else:
        target.write_text("tampered")
    with pytest.raises(PortError):
        archive_source(source)
