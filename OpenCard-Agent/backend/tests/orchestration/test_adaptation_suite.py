import hashlib
import json
from pathlib import Path

import pytest

from opencard.contracts.display import DisplayTargets
from opencard.orchestration.adaptation_suite import prepare_suite

ROOT = Path(__file__).resolve().parents[3]
FIXTURE = ROOT / "backend/tests/fixtures/adaptation_scenarios"


def targets():
    return DisplayTargets.model_validate_json(
        (ROOT / "docs/logs/preview-20261116/target-plan.json").read_bytes()
    )


def inputs():
    return {
        key: (FIXTURE / value["card"], FIXTURE / value["layout"])
        for key, value in json.loads((FIXTURE / "inputs.json").read_text()).items()
    }


def prepare(output, values=None):
    return prepare_suite(
        inputs() if values is None else values,
        targets(),
        ROOT / "examples/baseline-card",
        ROOT / "schemas/examples/v0.1/source-manifest.json",
        output,
    )


def test_prepared_matrix_binds_each_actual_preview_and_data(tmp_path):
    output = tmp_path / "suite"
    cases = prepare(output)
    assert len(cases) == 18 and len({c.case_id for c in cases}) == 18
    assert json.loads((output / "matrix.json").read_text())["summary"]["notRun"] == 18
    for case in cases:
        root = output / case.data_case_id
        manifest = (root / case.target.size / "source-manifest.json").read_bytes()
        assert hashlib.sha256(manifest).hexdigest() == case.source_sha256
        assert hashlib.sha256((root / "card.json").read_bytes()).hexdigest() == case.input_sha256
    assert len({c.source_sha256 for c in cases}) == 9
    ui = "entry/src/main/ets/widget/pages/WidgetCard.ets"
    empty = (output / "empty/2x2/source" / ui).read_text()
    assert json.dumps("暂无学习任务", ensure_ascii=True) in empty
    assert 'Text("")' not in empty
    assert "@LocalStorageProp('dimension') dimension: number = 2;" in empty


def test_missing_scenario_and_existing_output_rejected(tmp_path):
    with pytest.raises(ValueError):
        prepare(tmp_path / "missing", {"normal": inputs()["normal"]})
    output = tmp_path / "keep"
    output.mkdir()
    with pytest.raises(ValueError):
        prepare(output)
    assert list(output.iterdir()) == []
