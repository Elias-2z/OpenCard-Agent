import asyncio

import pytest

from opencard.bootstrap import generate_and_build
from opencard.contracts.internal import PortError, ToolchainConfig


def test_pipeline_preserves_existing_output(tmp_path):
    output = tmp_path / "existing"
    output.mkdir()
    sentinel = output / "user.txt"
    sentinel.write_text("keep")
    with pytest.raises(PortError) as exc:
        asyncio.run(
            generate_and_build(
                tmp_path / "card",
                tmp_path / "layout",
                tmp_path / "template",
                tmp_path / "manifest",
                output,
                ToolchainConfig(tmp_path / "deveco", tmp_path / "sdk"),
            )
        )
    assert exc.value.code == "OUTPUT_EXISTS"
    assert sentinel.read_text() == "keep"


def test_pipeline_cannot_create_output_inside_template(tmp_path):
    template = tmp_path / "template"
    template.mkdir()
    output = template / "run"
    with pytest.raises(PortError) as exc:
        asyncio.run(
            generate_and_build(
                tmp_path / "card",
                tmp_path / "layout",
                template,
                tmp_path / "manifest",
                output,
                ToolchainConfig(tmp_path / "deveco", tmp_path / "sdk"),
            )
        )
    assert exc.value.code == "UNSAFE_PATH"
    assert not output.exists()
