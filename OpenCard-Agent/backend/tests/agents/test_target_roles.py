"""Offline role contracts; verified capability flags here are test fixtures only."""

import asyncio
import hashlib
import json
from pathlib import Path

import pytest

from opencard.agents import AgentRunner
from opencard.agents.roles import OWNED
from opencard.contracts import parse_contract, serialize_contract
from opencard.contracts.base import ArtifactRef
from opencard.contracts.display import DisplayTargets, TargetDisplayProfile
from opencard.contracts.internal import PortError
from opencard.contracts.model import ModelResponse
from opencard.generation import generate_project

ROOT = Path(__file__).resolve().parents[3]
THREE = ROOT / "backend/tests/fixtures/static_three_sizes"
PROFILE = ROOT / "backend/tests/fixtures/smoke_static_2x2/profile.json"
SIZES = ("2x2", "2x4", "4x4")


def profile():
    result = parse_contract("capability-profile", PROFILE.read_bytes())
    for size in result.sizes:
        size.status = "verified"
        size.evidence_paths = ["test-only: not a platform certification"]
    return result


def targets(sizes=SIZES):
    dimensions = {"2x2": (132.0, 132.0), "2x4": (285.0, 132.0), "4x4": (285.0, 293.0)}
    return DisplayTargets(
        sizes=sizes,
        profiles=tuple(
            TargetDisplayProfile(
                profile_id="test-" + size,
                revision=1,
                runtime_os="OpenHarmony",
                api_version=20,
                host="Previewer",
                size=size,
                width_vp=dimensions[size][0],
                height_vp=dimensions[size][1],
                provenance="sdk_previewer",
                evidence="docs/development/real-preview-report.md",
            )
            for size in sizes
        ),
        data_case_ids=("normal",),
    )


def reference(kind):
    return ArtifactRef(
        artifact_id=kind,
        kind=kind,
        revision=1,
        path=kind + ".json",
        sha256="a" * 64,
        schema_version="0.1.0",
    )


def payload(role):
    kind = "card-spec" if role == "requirements" else "layout-spec"
    raw = json.loads((THREE / (kind + ".json")).read_text())
    return {key: value for key, value in raw.items() if key not in OWNED[role]}


class Client:
    def __init__(self, body):
        self.body, self.calls = body, []

    async def generate(self, request, cancellation=None):
        self.calls.append(request)
        return ModelResponse(
            content=json.dumps({"status": "candidate", "payload": self.body}),
            model="offline-fixture",
            finish_reason="stop",
            prompt_tokens=None,
            completion_tokens=None,
            total_tokens=None,
            attempts=1,
            duration_ms=0,
            execution_kind="test",
        )


def invoke(role, body=None, **changes):
    client = Client(payload(role) if body is None else body)
    kwargs = dict(
        description="展示本周学习任务",
        card_id="weekly_study",
        revision=1,
        profile_ref=reference("capability_profile"),
        profile=profile(),
        display_targets=targets(),
        requested_sizes=SIZES,
    )
    if role == "layout":
        kwargs.update(
            card=parse_contract("card-spec", (THREE / "card-spec.json").read_bytes()),
            card_ref=reference("card_spec"),
        )
    kwargs.update(changes)
    return client, kwargs


def run(role, client, kwargs):
    return asyncio.run(AgentRunner().invoke(role, client, **kwargs))


def test_two_role_contexts_preserve_targets_and_reach_three_size_generator(tmp_path):
    req_client, req_args = invoke("requirements")
    card = run("requirements", req_client, req_args).candidate
    layout_client, layout_args = invoke(
        "layout",
        card=card,
        card_ref=reference("card_spec").model_copy(
            update={"sha256": hashlib.sha256(serialize_contract(card)).hexdigest()}
        ),
    )
    layout = run("layout", layout_client, layout_args).candidate
    for client in (req_client, layout_client):
        assert len(client.calls) == 1
        context = json.loads(client.calls[0].user_prompt)
        assert context["requestedSizes"] == list(SIZES)
        assert context["capabilities"]["sizes"] == list(SIZES)
        assert context["typography"]["policyId"] == "static_type_v1"
        assert context["typography"]["fontsFp"]["4x4"]["body"] == 18
        assert context["displayTargets"] == targets().model_dump(mode="json", by_alias=True)
        assert "目前只支持OpenHarmony API20静态2x2" not in client.calls[0].system_prompt
        assert client.calls[0].max_output_tokens == 4096  # No automatic budget increase.
    context = json.loads(layout_client.calls[0].user_prompt)
    assert context["cardSpec"] == json.loads(serialize_contract(card))
    card_path, layout_path = tmp_path / "card.json", tmp_path / "layout.json"
    card_path.write_bytes(serialize_contract(card))
    layout_path.write_bytes(serialize_contract(layout))
    snapshot = generate_project(
        card_path,
        layout_path,
        ROOT / "examples/baseline-card",
        ROOT / "schemas/examples/v0.1/source-manifest.json",
        tmp_path / "source",
    )
    config = json.loads(
        (snapshot.path / "entry/src/main/resources/base/profile/form_config.json").read_text()
    )
    assert set(config["forms"][0]["supportDimensions"]) == {"2*2", "2*4", "4*4"}


@pytest.mark.parametrize("role", ["requirements", "layout"])
def test_candidate_cannot_drop_or_expand_requested_sizes(role):
    body = payload(role)
    if role == "requirements":
        body["sizes"] = ["2x2"]
        for info in body["information"]:
            info["requiredIn"] = ["2x2"]
    else:
        body["variants"] = body["variants"][:1]
    client, kwargs = invoke(role, body)
    with pytest.raises(PortError) as error:
        run(role, client, kwargs)
    assert error.value.code in ("UNSUPPORTED_CAPABILITY", "INVALID_AGENT_OUTPUT")
    assert len(client.calls) == 1


@pytest.mark.parametrize(
    "mutation", ["missing_required", "wrong_binding", "wrong_theme", "duplicate"]
)
def test_layout_rejects_incomplete_or_inconsistent_variants(mutation):
    body = payload("layout")
    if mutation == "missing_required":
        body["variants"][1]["root"]["children"] = body["variants"][1]["root"]["children"][:1]
    elif mutation == "wrong_binding":
        body["variants"][2]["root"]["children"][1]["value"]["field"] = "deadline"
    elif mutation == "wrong_theme":
        body["theme"] = "neutral_dark"
    else:
        body["variants"][2]["size"] = "2x4"
    client, kwargs = invoke("layout", body)
    with pytest.raises(PortError) as error:
        run("layout", client, kwargs)
    assert error.value.code == "INVALID_AGENT_OUTPUT"


@pytest.mark.parametrize(
    "change",
    ["unverified", "duplicate", "missing_targets", "target_mismatch", "card_mismatch", "platform"],
)
def test_invalid_role_inputs_stop_before_model_call(change):
    client, kwargs = invoke("layout")
    if change == "unverified":
        kwargs["profile"] = parse_contract("capability-profile", PROFILE.read_bytes())
    elif change == "duplicate":
        kwargs["requested_sizes"] = ("2x2", "2x2")
    elif change == "missing_targets":
        kwargs["display_targets"] = None
    elif change == "target_mismatch":
        kwargs["display_targets"] = targets(("2x2",))
    elif change == "card_mismatch":
        kwargs["requested_sizes"] = ("2x2",)
    else:
        kwargs["profile"].api_version = 19
    with pytest.raises((PortError, ValueError)):
        run("layout", client, kwargs)
    assert not client.calls


def test_single_large_size_uses_only_that_size_in_context_and_examples():
    body = payload("requirements")
    body["sizes"] = ["4x4"]
    for info in body["information"]:
        info["requiredIn"] = ["4x4"]
    client, kwargs = invoke(
        "requirements", body, requested_sizes=("4x4",), display_targets=targets(("4x4",))
    )
    outcome = run("requirements", client, kwargs)
    assert outcome.candidate.sizes == ["4x4"]
    context = json.loads(client.calls[0].user_prompt)
    assert context["requestedSizes"] == context["capabilities"]["sizes"] == ["4x4"]
    example = json.loads(client.calls[0].system_prompt.split("候选payload示例（仅说明格式）:\n")[1])
    assert example["sizes"] == ["4x4"]
    assert all(info["requiredIn"] == ["4x4"] for info in example["information"])


def test_legacy_default_does_not_accept_unsolicited_three_sizes():
    client, kwargs = invoke(
        "requirements", requested_sizes=("2x2",), display_targets=targets(("2x2",))
    )
    with pytest.raises(PortError) as error:
        run("requirements", client, kwargs)
    assert error.value.code == "UNSUPPORTED_CAPABILITY" and len(client.calls) == 1


@pytest.mark.parametrize("sizes", [("2x2",), ("2x4",), SIZES])
def test_actual_prompt_examples_pass_roles_and_generator_with_unique_ids(tmp_path, sizes):
    from opencard.agents.roles import _prompt
    from opencard.validation.layout_identity import check_layout_identity

    # Parse the actual final example supplied to the model, then exercise the real
    # candidate parser and generator rather than matching instruction wording.
    schema_text, example_text = _prompt("requirements", sizes).split(
        "候选payload示例（仅说明格式）:\n"
    )
    schema = json.loads(schema_text.split("payload JSON Schema:\n")[1])
    information = schema["properties"]["information"]["items"]["properties"]
    assert information["kind"] == {"const": "text"}
    assert information["requiredIn"]["items"] == {"enum": list(sizes)}
    card_body = json.loads(example_text)
    client, kwargs = invoke(
        "requirements", card_body, requested_sizes=sizes, display_targets=targets(sizes)
    )
    card = run("requirements", client, kwargs).candidate
    layout_body = json.loads(_prompt("layout", sizes).split("候选payload示例（仅说明格式）:\n")[1])
    client, kwargs = invoke(
        "layout",
        layout_body,
        card=card,
        requested_sizes=sizes,
        display_targets=targets(sizes),
        card_ref=reference("card_spec").model_copy(
            update={"sha256": hashlib.sha256(serialize_contract(card)).hexdigest()}
        ),
    )
    layout = run("layout", client, kwargs).candidate
    assert check_layout_identity(layout) == []
    card_path, layout_path = tmp_path / "card.json", tmp_path / "layout.json"
    card_path.write_bytes(serialize_contract(card))
    layout_path.write_bytes(serialize_contract(layout))
    snapshot = generate_project(
        card_path,
        layout_path,
        ROOT / "examples/baseline-card",
        ROOT / "schemas/examples/v0.1/source-manifest.json",
        tmp_path / "source",
    )
    config = json.loads(
        (snapshot.path / "entry/src/main/resources/base/profile/form_config.json").read_text()
    )
    assert set(config["forms"][0]["supportDimensions"]) == {s.replace("x", "*") for s in sizes}


@pytest.mark.parametrize("across_variant", [False, True])
def test_layout_duplicate_identity_rejected_with_location_without_retry(across_variant):
    body = payload("layout")
    if across_variant:
        body["variants"][1]["root"]["id"] = body["variants"][0]["root"]["id"]
        location = "/variants/1/root/id"
    else:
        children = body["variants"][0]["root"]["children"]
        children[1]["id"] = children[0]["id"]
        location = "/variants/0/root/children/1/id"
    before = json.dumps(body)
    client, kwargs = invoke("layout", body)
    with pytest.raises(PortError) as error:
        run("layout", client, kwargs)
    assert error.value.code == "DUPLICATE_NODE_ID"
    assert error.value.issues[0].location == location
    assert len(client.calls) == 1 and json.dumps(body) == before
