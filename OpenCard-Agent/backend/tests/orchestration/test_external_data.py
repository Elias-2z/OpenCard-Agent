"""Exercise developer input through both model roles and the real generator."""

import asyncio
import json
import os
import re
import sys
from pathlib import Path

import pytest

from opencard.contracts.display import DisplayTargets
from opencard.contracts.internal import PortError, ToolchainConfig
from opencard.contracts.model import ModelResponse
from opencard.external_data import normalize_external, read_external
from opencard.orchestration import LocalTaskService
from opencard.orchestration.bundle import export_bundle
from opencard.orchestration.cli import main

ROOT = Path(__file__).resolve().parents[3]
EXAMPLES = ROOT / "backend/examples"
DATA = EXAMPLES / "developer-integration"
CASES = ("course", "budget", "project", "activity", "todo")
SIZES = ["2x2", "2x4", "4x4"]


def targets():
    return DisplayTargets.model_validate_json(
        (EXAMPLES / "display-targets-three-sizes.json").read_bytes()
    )


class FixedResponses:
    def __init__(self, case, *, corrupt=None, retain_budget_fields=False):
        self.calls = []
        self.raw = (DATA / f"{case}.json").read_bytes()
        snapshot = normalize_external(read_external(self.raw))
        self.snapshot = snapshot
        info = []
        for field in snapshot.data.fields:
            binding = snapshot.mapping[field.id]
            if case == "budget" and field.id in {"spent", "budget"} and not retain_budget_fields:
                continue
            if case == "project" and field.id in {"done", "total"}:
                continue
            sizes = list(binding.required_in) or (
                SIZES[1:] if binding.paths == ("/tasks/1",) else SIZES
            )
            if retain_budget_fields and field.id in {"spent", "budget"}:
                sizes = SIZES[1:] if field.id == "spent" else SIZES[2:]
            info.append(
                {
                    "id": field.id,
                    "kind": "text",
                    "fieldIds": [field.id],
                    "requiredIn": sizes,
                    "priority": "primary" if not info else "secondary",
                    "label": field.label,
                }
            )
        requirements = {
            "intent": snapshot.request.description,
            "sizes": SIZES,
            "information": info,
            "style": {"theme": "neutral_light", "density": "compact", "accent": "#5B4CE1"},
            "actions": [],
            "assumptions": [],
            "acceptance": [
                {
                    "id": f"show_{index}",
                    "description": "Preserve the supplied field",
                    "check": "field_present",
                    "targetId": item["id"],
                    "required": True,
                }
                for index, item in enumerate(info)
            ],
        }
        layouts = []
        for size in SIZES:
            show = [i for i in info if size in i["requiredIn"]]
            items = [
                {
                    "id": f"v{size}_title",
                    "type": "text",
                    "value": {"literal": snapshot.title},
                    "style": {"role": "title"},
                    "maxLines": 1,
                    "overflow": "ellipsis",
                }
            ]
            for position, item in enumerate(show):
                items.append(
                    {
                        "id": f"v{size}_text_{position}",
                        "type": "text",
                        "informationId": item["id"],
                        "value": {"field": item["id"], "format": "plain"},
                        "style": {"role": "caption" if position else "body"},
                        "maxLines": 2,
                        "overflow": "wrap",
                    }
                )
            layouts.append(
                {
                    "size": size,
                    "root": {
                        "id": f"v{size}_root",
                        "type": "column",
                        "gap": "sm",
                        "children": items,
                    },
                    "omittedInformation": [
                        {"informationId": i["id"], "reason": "Developer-selected display sizes"}
                        for i in info
                        if i not in show
                    ],
                    "padding": "sm",
                    "emptyState": "暂无数据",
                }
            )
        if corrupt == "invented_data":
            requirements["data"] = {"sample": {"made_up": "123"}}
        elif corrupt == "missing_field":
            requirements["information"] = info[1:]
            requirements["acceptance"] = requirements["acceptance"][1:]
        elif corrupt == "invented_label":
            requirements["information"][0]["label"] = "Invented charge 99"
        elif corrupt == "literal":
            layouts[0]["root"]["children"][0]["value"] = {"literal": "Untrusted forecast 99"}
        self.bodies = {
            "requirements": requirements,
            "layout": {
                "theme": snapshot.request.theme or "neutral_light",
                "variants": layouts,
                "rationale": [
                    {"informationId": i["id"], "decision": "Bind external field"} for i in info
                ],
            },
        }

    async def generate(self, request, cancellation=None):
        self.calls.append(request)
        return ModelResponse(
            content=json.dumps({"status": "candidate", "payload": self.bodies[request.role]}),
            model="external-fixed-response",
            finish_reason="stop",
            execution_kind="test",
            prompt_tokens=None,
            completion_tokens=None,
            total_tokens=None,
            attempts=1,
            duration_ms=0,
        )


def service_at(root, client, config=None):
    return LocalTaskService(
        root,
        profile=EXAMPLES / "profile-static-three-sizes.json",
        template=ROOT / "examples/baseline-card",
        template_manifest=ROOT / "schemas/examples/v0.1/source-manifest.json",
        client_factory=lambda: client,
        config=config,
    )


def exercise(case, path, config=None):
    client = FixedResponses(case)
    service = service_at(path, client, config)
    submitted = service.submit_external(client.raw, idempotency_key=case, display_targets=targets())
    assert not client.calls and submitted.state == "RECEIVED"
    final = asyncio.run(service.advance(submitted.request_id))
    (path / "final-task.json").write_text(
        final.model_dump_json(by_alias=True, indent=2), encoding="utf-8"
    )
    return service, client, final


@pytest.mark.parametrize("case", CASES)
def test_snapshot_generation_through_task_service(case, tmp_path):
    service, client, final = exercise(case, tmp_path / case)
    assert final.state == "BLOCKED_ENVIRONMENT", final
    assert final.error_code == "TOOLCHAIN_NOT_CONFIGURED"
    assert [call.role for call in client.calls] == ["requirements", "layout"]
    assert final.model_calls_reserved == 2
    requirements, layout = [json.loads(call.user_prompt) for call in client.calls]
    assert requirements["externalSnapshot"]["mapping"] == layout["externalSnapshot"]["mapping"]
    assert requirements["userDescription"] == client.snapshot.request.description
    flow = service.root / "requests" / final.request_id / "flow"
    evidence = json.loads((flow / "user-input.json").read_text(encoding="utf-8"))
    assert evidence["externalInput"]["data"] == json.loads(client.raw)["data"]
    card = json.loads((flow / "card-spec.json").read_bytes())
    assert card["data"]["sample"] == client.snapshot.data.sample
    assert {
        v["size"] for v in json.loads((flow / "layout-spec.json").read_bytes())["variants"]
    } == set(SIZES)
    assert (flow / "source/entry/src/main/resources/base/profile/form_config.json").is_file()
    assert service.read_artifact(final.request_id, "source_archive")
    decision = json.loads((flow / "text-capacity.json").read_bytes())
    if case == "budget":
        assert decision["presentation"]["2x4"] == "native_activity_progress"
        assert decision["presentation"]["4x4"] == "native_activity_progress"
        source = (flow / "source/entry/src/main/ets/widget/pages/WidgetCard.ets").read_text("utf-8")
        assert json.dumps("1280/\n2000元") in source
    elif case == "project":
        assert set(decision["presentation"].values()) == {"native_activity_progress"}
    elif case == "activity":
        assert decision["nativeTrendSizes"] == ["2x4", "4x4"]
    elif case == "todo":
        assert decision["presentation"]["2x4"] == decision["presentation"]["4x4"] == "entry_list"
    assert asyncio.run(service.advance(final.request_id)).model_calls_reserved == 2


def test_budget_progress_preserves_additional_bound_amounts(tmp_path):
    client = FixedResponses("budget", retain_budget_fields=True)
    service = service_at(tmp_path / "budget-details", client)
    submitted = service.submit_external(
        client.raw, idempotency_key="details", display_targets=targets()
    )
    final = asyncio.run(service.advance(submitted.request_id))
    assert final.state == "BLOCKED_ENVIRONMENT", final
    flow = service.root / "requests" / final.request_id / "flow"
    decision = json.loads((flow / "text-capacity.json").read_bytes())
    assert decision["presentation"]["4x4"] == "native_activity_progress"
    assert decision["presentation"]["2x4"] == "native_activity_progress"
    assert decision["presentation"].get("2x2") != "native_activity_progress"
    source = (flow / "source/entry/src/main/ets/widget/pages/WidgetCard.ets").read_text("utf-8")
    assert "Progress({" in source
    # ArkTS emits JSON-escaped literals; decode them to inspect retained values.
    literals = [json.loads(match) for match in re.findall(r'"(?:[^"\\]|\\.)*"', source)]
    assert any(
        "月份" in value
        and "12月" in value
        and "已支出" in value
        and "1280 元" in value
        and "预算" in value
        and "2000 元" in value
        for value in literals
    )


@pytest.mark.parametrize(
    ("bad", "calls"),
    [("invented_data", 1), ("missing_field", 1), ("invented_label", 1), ("literal", 2)],
)
def test_model_cannot_replace_or_invent_data(bad, calls, tmp_path):
    client = FixedResponses("budget", corrupt=bad)
    service = service_at(tmp_path / "tasks", client)
    submitted = service.submit_external(client.raw, idempotency_key=bad, display_targets=targets())
    final = asyncio.run(service.advance(submitted.request_id))
    assert final.state == "FAILED"
    assert final.model_calls_reserved == len(client.calls) == calls
    assert all(ref.kind != "source_archive" for ref in final.latest_artifacts)


@pytest.mark.parametrize(
    "invalid",
    [
        b"{",
        b'{"data":1,"data":2}',
        b'{"source":"x"}',
        b'{"source":"x","description":"x","dataPolicy":"synthetic_or_redacted","data":{"x":Infinity}}',
        {"data": {"large": 2**53}},
        {"data": {"text": "x" * 241}},
        {"data": {"empty": {}}},
        {"data": {"api_key": "do not log this"}},
        {"data": {"x": True}, "fields": {"/x": {"type": "integer"}}},
        {"data": {"x": None}, "fields": {"/x": {"type": "string"}}},
        {"data": {"x": "hello"}, "fields": {"/missing": {"type": "string"}}},
        {
            "data": {"x": 3, "total": 5},
            "progress": {"value": "/x", "total": "/total", "label": "Progress", "unit": " "},
        },
    ],
)
def test_invalid_snapshot_is_rejected(invalid):
    payload = (
        ({"source": "Test", "description": "Test", "dataPolicy": "synthetic_or_redacted"} | invalid)
        if isinstance(invalid, dict)
        else invalid
    )
    with pytest.raises(PortError, match=".+") as error:
        normalize_external(read_external(payload))
    assert error.value.code == "INVALID_EXTERNAL_DATA"
    assert "do not log this" not in str(error.value)


def test_scalar_nested_mapping_preserves_null_boolean_and_identity():
    raw = {
        "source": "Test",
        "description": "Test",
        "dataPolicy": "synthetic_or_redacted",
        "data": {
            "data": {"a/b": 0, "enabled": False},
            "optional": None,
            "items": [1, None, "x"],
            "series": None,
            "schedule": None,
            "checklist": None,
        },
        "fields": {
            f"/{kind}": {"type": kind, "nullable": True}
            for kind in ("series", "schedule", "checklist")
        },
    }
    snapshot = normalize_external(read_external(raw))
    mapping = {binding.paths[0]: key for key, binding in snapshot.mapping.items()}
    assert snapshot.data.sample[mapping["/data/a~1b"]] == "0"
    assert snapshot.data.sample[mapping["/data/enabled"]] == "false"
    assert snapshot.data.sample["optional"] == "optional 未提供"
    assert snapshot.data.sample["items"] == 'items [1,null,"x"]'
    for kind in ("series", "schedule", "checklist"):
        assert snapshot.data.sample[kind] == f"{kind} 未提供"
        assert snapshot.mapping[kind].type == kind
    assert normalize_external(read_external(raw)).mapping == snapshot.mapping


def test_cli_submit_uses_same_api(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "opencard",
            "--root",
            str(tmp_path / "cli"),
            "--profile",
            str(EXAMPLES / "profile-static-three-sizes.json"),
            "--template",
            str(ROOT / "examples/baseline-card"),
            "--template-manifest",
            str(ROOT / "schemas/examples/v0.1/source-manifest.json"),
            "submit",
            "--idempotency-key",
            "budget-cli",
            "--display-targets",
            str(EXAMPLES / "display-targets-three-sizes.json"),
            "--data-file",
            str(DATA / "budget.json"),
        ],
    )
    assert main() == 0
    assert json.loads(capsys.readouterr().out)["state"] == "RECEIVED"


@pytest.mark.requires_sdk
@pytest.mark.parametrize("case", CASES)
def test_real_build_with_fixed_snapshot_responses(case, tmp_path):
    deveco, sdk = os.getenv("OPENCARD_DEVECO_CONTENTS"), os.getenv("OPENCARD_SDK_ROOT")
    if not deveco or not sdk:
        pytest.skip("A real DevEco/Hvigor and SDK must be configured")
    service, _, final = exercise(case, tmp_path / case, ToolchainConfig(Path(deveco), Path(sdk)))
    assert final.state == "COMPLETED", final
    assert final.checks[0].status == "PASS"
    assert service.read_artifact(final.request_id, "hap")
    export_bundle(service, final.request_id, service.root / "evidence.zip")
