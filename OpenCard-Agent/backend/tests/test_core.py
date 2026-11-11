import copy
import json
from pathlib import Path

import pytest

from opencard.contracts import ContractError, parse_contract, serialize_contract
from opencard.validation import check_layout_coverage

EXAMPLES = Path(__file__).resolve().parents[2] / "schemas/examples/v0.1"


def load(name):
    return json.loads((EXAMPLES / (name + ".json")).read_text())


def parse(kind, data):
    return parse_contract(kind, json.dumps(data).encode())


@pytest.mark.parametrize("fixture", load("index")["positive"])
def test_existing_contract_examples(fixture):
    kind = fixture["schema"].removesuffix(".schema.json")
    original = (EXAMPLES / fixture["path"]).read_bytes()
    model = parse_contract(kind, original)
    assert json.loads(serialize_contract(model)) == json.loads(original)


@pytest.mark.parametrize(
    "raw", [b'{"x":1,"x":2}', b"NaN", b"1e999", b"\xff", b"[" * 65 + b"]" * 65]
)
def test_unsafe_json_rejected(raw):
    with pytest.raises(ContractError):
        parse_contract("card-spec", raw)


def test_bool_is_not_integer():
    data = load("card-spec")
    data["revision"] = True
    with pytest.raises(ValueError):
        parse("card-spec", data)


def test_layout_valid():
    assert not check_layout_coverage(
        parse("layout-spec", load("layout-spec")), parse("card-spec", load("card-spec"))
    )


@pytest.mark.parametrize(
    "name,code",
    [
        ("invalid-missing-required", "REQUIRED_INFORMATION_MISSING"),
        ("invalid-binding", "BINDING_NOT_FOUND"),
        ("invalid-size-coverage", "SIZE_COVERAGE_MISMATCH"),
    ],
)
def test_layout_negative(name, code):
    issues = check_layout_coverage(
        parse("layout-spec", load(name)), parse("card-spec", load("card-spec"))
    )
    assert code in {i.code for i in issues}


def test_progress_order_matters():
    data = copy.deepcopy(load("layout-spec"))
    node = data["variants"][0]["root"]["children"][2]
    node["valueField"], node["maxField"] = node["maxField"], node["valueField"]
    issues = check_layout_coverage(
        parse("layout-spec", data), parse("card-spec", load("card-spec"))
    )
    assert "INFORMATION_BINDING_MISMATCH" in {i.code for i in issues}


def test_container_cannot_cover_information():
    data = load("invalid-missing-required")
    data["variants"][0]["root"]["informationId"] = "goal_progress"
    issues = check_layout_coverage(
        parse("layout-spec", data), parse("card-spec", load("card-spec"))
    )
    assert {"INVALID_CONTAINER_COVERAGE", "REQUIRED_INFORMATION_MISSING"} <= {
        i.code for i in issues
    }
