import json
from pathlib import Path

import pytest
from pydantic import BaseModel

from opencard.contracts import ContractError, Message, parse_contract, serialize_contract
from opencard.contracts.internal import make_issue

EXAMPLES = Path(__file__).resolve().parents[3] / "schemas/examples/v0.1"
INDEX = json.loads((EXAMPLES / "index.json").read_text())


@pytest.mark.parametrize("fixture", INDEX["positive"])
def test_every_positive_is_typed(fixture):
    value = parse_contract(
        fixture["schema"].removesuffix(".schema.json"), (EXAMPLES / fixture["path"]).read_bytes()
    )
    assert isinstance(value, BaseModel)


@pytest.mark.parametrize(
    "kind", ["dispatch", "result", "clarification", "error", "decision", "cancel"]
)
def test_message_discriminator_and_flat_serialization(kind):
    raw = (EXAMPLES / f"message-{kind}.json").read_bytes()
    value = parse_contract("message", raw)
    assert isinstance(value, Message)
    assert value.root.kind == kind
    assert json.loads(serialize_contract(value)) == json.loads(raw)


def test_wrong_message_payload_is_rejected():
    data = json.loads((EXAMPLES / "message-result.json").read_text())
    data["kind"] = "cancel"
    with pytest.raises(ContractError):
        parse_contract("message", json.dumps(data).encode())


def test_unknown_kind():
    with pytest.raises(ContractError, match="Unknown contract kind"):
        parse_contract("../unknown", b"{}")


def test_typed_error_does_not_echo_input():
    data = json.loads((EXAMPLES / "card-spec.json").read_text())
    # JSON Schema accepts integral float; Python contract requires an actual int.
    data["revision"] = 3.0
    with pytest.raises(ContractError, match="Typed contract rejected input"):
        parse_contract("card-spec", json.dumps(data).encode())


def test_stable_diagnostics_and_identity():
    first = make_issue("REQUIRED_INFORMATION_MISSING", "/variants/0", "Missing progress")
    second = make_issue("REQUIRED_INFORMATION_MISSING", "/variants/0", "Missing progress")
    changed = make_issue("REQUIRED_INFORMATION_MISSING", "/variants/1", "Missing progress")
    assert first == second
    assert first.fingerprint != changed.fingerprint
    assert len(first.fingerprint) == 64
    assert not first.evidence_refs  # A diagnostic does not fabricate tool evidence.
