import asyncio
import json
from pathlib import Path

import httpx
import pytest

from opencard.agents import DeepSeekClient
from opencard.model_flow import run_model_flow

ROOT = Path(__file__).resolve().parents[3]
FIXTURE = ROOT / "backend/tests/fixtures/smoke_static_2x2"
EXAMPLES = ROOT / "backend/src/opencard/agents/examples"


def candidate(kind):
    return {"status": "candidate", "payload": json.loads((EXAMPLES / f"{kind}.json").read_text())}


def invoke(tmp_path, bodies):
    calls = []

    def handler(req):
        calls.append(json.loads(req.content))
        body = bodies[len(calls) - 1]
        content = body if isinstance(body, str) else json.dumps(body, ensure_ascii=False)
        return httpx.Response(
            200,
            json={
                "model": "test-provider",
                "choices": [{"finish_reason": "stop", "message": {"content": content}}],
            },
        )

    adapter = DeepSeekClient("test-key", transport=httpx.MockTransport(handler))
    result = asyncio.run(
        run_model_flow(
            "做一张学习任务卡，完成数据库实验，周五20:00截止",
            FIXTURE / "profile.json",
            ROOT / "examples/baseline-card",
            ROOT / "schemas/examples/v0.1/source-manifest.json",
            tmp_path / "run",
            adapter,
        )
    )
    return result, calls


def test_two_roles_reach_real_generator_without_claiming_real_model_or_build(tmp_path):
    result, calls = invoke(tmp_path, [candidate("card-spec"), candidate("layout-spec")])
    assert result.status == "GENERATED" and len(calls) == 2
    assert result.build_status == "NOT_RUN" and result.preview_status == "NOT_RUN"
    assert all(c.execution_kind == "test" for c in result.model_calls)
    assert (
        result.source
        and (result.source / "entry/src/main/resources/base/profile/form_config.json").exists()
    )
    card = json.loads((tmp_path / "run/card-spec.json").read_text())
    layout = json.loads((tmp_path / "run/layout-spec.json").read_text())
    assert card["cardId"] == layout["cardId"]
    assert card["cardId"].startswith("card_")
    assert "Schema" in calls[0]["messages"][0]["content"]
    assert not any(
        b"test-key" in p.read_bytes() for p in (tmp_path / "run").rglob("*") if p.is_file()
    )


def test_clarification_stops_without_generation(tmp_path):
    result, calls = invoke(
        tmp_path,
        [
            {
                "status": "clarification",
                "questions": [
                    {
                        "questionId": "data",
                        "reason": "缺少数据",
                        "question": "使用示例吗？",
                        "blocking": True,
                        "choices": [],
                    }
                ],
            }
        ],
    )
    assert result.status == "WAITING_INPUT" and len(calls) == 1
    assert result.questions and not (tmp_path / "run/source").exists()


@pytest.mark.parametrize(
    "body",
    [
        "```json\n{}\n```",
        '{"status":"candidate","status":"candidate","payload":{}}',
        {"status": "candidate", "payload": {}},
        {"status": "clarification", "questions": []},
    ],
)
def test_bad_output_fails_closed(tmp_path, body):
    result, calls = invoke(tmp_path, [body])
    assert result.status == "FAIL" and result.error_code == "INVALID_AGENT_OUTPUT"
    assert len(calls) == 1 and not (tmp_path / "run/source").exists()


def test_valid_json_inside_single_provider_fence_keeps_two_call_workflow(tmp_path):
    body = json.dumps(candidate("card-spec"), ensure_ascii=False)
    result, calls = invoke(tmp_path, [f"```json\n{body}\n```", candidate("layout-spec")])
    assert result.status == "GENERATED" and len(calls) == 2


def test_wrapped_duplicate_keys_are_rejected_with_safe_diagnostics(tmp_path):
    body = '```json\n{"status":"candidate","payload":{"private-key":1,"private-key":2}}\n```'
    result, calls = invoke(tmp_path, [body])
    assert result.error_code == "INVALID_AGENT_OUTPUT" and len(calls) == 1
    raw = (tmp_path / "run/agent-output-diagnostics.json").read_text()
    assert "DUPLICATE_JSON_KEY" in raw and "private-key" not in raw


def test_identical_model_keys_are_normalized_before_contract_validation(tmp_path):
    body = json.dumps(candidate("card-spec"), ensure_ascii=False)
    body = body.replace('"status": "candidate"', '"status": "candidate", "status": "candidate"')
    result, calls = invoke(tmp_path, [body, candidate("layout-spec")])
    assert result.status == "GENERATED" and len(calls) == 2


def test_candidate_rationale_does_not_enter_generated_artifacts(tmp_path):
    layout = {**candidate("layout-spec"), "rationale": "DO_NOT_RETAIN"}
    result, calls = invoke(tmp_path, [candidate("card-spec"), layout])
    assert result.status == "GENERATED" and len(calls) == 2
    assert all(
        b"DO_NOT_RETAIN" not in path.read_bytes() for path in (tmp_path / "run").rglob("*.json")
    )


def test_program_metadata_cannot_be_supplied_by_model(tmp_path):
    body = candidate("card-spec")
    body["payload"]["cardId"] = "model_chosen"
    result, _ = invoke(tmp_path, [body])
    assert result.status == "FAIL" and result.error_code == "INVALID_AGENT_OUTPUT"


def test_unsupported_card_stops_before_layout_call(tmp_path):
    body = candidate("card-spec")
    body["payload"]["sizes"] = ["4x4"]
    result, calls = invoke(tmp_path, [body])
    assert result.status == "FAIL" and len(calls) == 1
    assert result.error_code == "UNSUPPORTED_CAPABILITY"


def test_wrong_layout_binding_never_generates_source(tmp_path):
    layout = candidate("layout-spec")
    layout["payload"]["variants"][0]["root"]["children"][1]["value"]["field"] = "missing"
    result, calls = invoke(tmp_path, [candidate("card-spec"), layout])
    assert result.status == "FAIL" and len(calls) == 2
    assert not (tmp_path / "run/source").exists()


def test_duplicate_clarification_identity_is_rejected(tmp_path):
    question = {
        "questionId": "data",
        "reason": "缺少数据",
        "question": "使用示例吗？",
        "blocking": True,
        "choices": [],
    }
    result, _ = invoke(tmp_path, [{"status": "clarification", "questions": [question, question]}])
    assert result.status == "FAIL" and result.error_code == "INVALID_AGENT_OUTPUT"


@pytest.mark.parametrize(
    ("body", "stage", "location", "keyword"),
    [
        ("not json", "json", "/", "INVALID_JSON"),
        ({"status": "clarification", "questions": []}, "envelope", "/questions", "too_short"),
        ({"status": "candidate", "payload": {}}, "contract", "/", "required"),
    ],
)
def test_rejection_has_safe_diagnostics_and_records_completed_call(
    tmp_path, body, stage, location, keyword
):
    result, calls = invoke(tmp_path, [body])
    diagnostic = json.loads((tmp_path / "run/agent-output-diagnostics.json").read_text())
    assert result.status == "FAIL" and result.build_status == "NOT_RUN"
    assert len(calls) == len(result.model_calls) == 1
    assert diagnostic["role"] == "requirements" and diagnostic["stage"] == stage
    assert any(i["location"] == location and i["keyword"] == keyword for i in diagnostic["issues"])
    assert len(diagnostic["issues"]) <= 20
    assert not (tmp_path / "run/card-spec.json").exists()


def test_schema_type_error_locates_known_field_without_echoing_input(tmp_path):
    body = candidate("card-spec")
    body["payload"]["title"] = {"private-value": "DO_NOT_RETAIN"}
    result, _ = invoke(tmp_path, [body])
    raw = (tmp_path / "run/agent-output-diagnostics.json").read_text()
    diagnostic = json.loads(raw)
    assert result.error_code == "INVALID_AGENT_OUTPUT"
    assert any(i["location"] == "/title" and i["keyword"] == "type" for i in diagnostic["issues"])
    assert "DO_NOT_RETAIN" not in raw and "private-value" not in raw


def test_unknown_envelope_field_names_and_values_are_redacted(tmp_path):
    body = {"status": "clarification", "questions": [], "secret-extra-key": "DO_NOT_RETAIN"}
    invoke(tmp_path, [body])
    raw = (tmp_path / "run/agent-output-diagnostics.json").read_text()
    assert "secret-extra-key" not in raw and "DO_NOT_RETAIN" not in raw
    assert "<key>" in raw


def test_layout_contract_failure_keeps_both_call_summaries(tmp_path):
    layout = candidate("layout-spec")
    layout["payload"]["variants"][0]["root"]["children"][0]["style"]["fontSize"] = "bad"
    result, calls = invoke(tmp_path, [candidate("card-spec"), layout])
    diagnostic = json.loads((tmp_path / "run/agent-output-diagnostics.json").read_text())
    assert result.error_code == "INVALID_AGENT_OUTPUT"
    assert len(calls) == len(result.model_calls) == 2
    assert diagnostic["role"] == "layout" and diagnostic["stage"] == "contract"
    assert not (tmp_path / "run/source").exists()


def test_static_capability_rejection_keeps_code_and_locates_assumption(tmp_path):
    body = candidate("card-spec")
    body["payload"]["assumptions"][0]["requiresConfirmation"] = True
    result, calls = invoke(tmp_path, [body])
    diagnostic = json.loads((tmp_path / "run/agent-output-diagnostics.json").read_text())
    assert result.error_code == "UNSUPPORTED_CAPABILITY"
    assert diagnostic["stage"] == "semantics"
    assert diagnostic["issues"] == [
        {
            "keyword": "STATIC_CARD_ONLY",
            "location": "/assumptions/0/requiresConfirmation",
            "schema_location": "/",
        }
    ]
    assert len(calls) == len(result.model_calls) == 1
    assert not (tmp_path / "run/card-spec.json").exists()


@pytest.mark.parametrize(
    ("entries", "extra", "keyword", "location"),
    [
        (
            [{"id": "task", "label": "任务", "value": "A"}] * 2,
            {},
            "DUPLICATE_FIELD_ID",
            "/data/entries/1/id",
        ),
        ([{"id": "task", "label": "任务", "value": 5}], {}, "string_type", "/data/entries/0/value"),
        (
            [{"id": "task", "label": "任务", "value": "A"}],
            {"sample": {"task": "B"}},
            "extra_forbidden",
            "/data/sample",
        ),
    ],
)
def test_single_entry_data_rejects_ambiguous_or_invalid_inputs(
    tmp_path, entries, extra, keyword, location
):
    body = candidate("card-spec")
    body["payload"]["data"] = {
        "source": body["payload"]["data"]["source"],
        "entries": entries,
        **extra,
    }
    result, calls = invoke(tmp_path, [body])
    assert result.status == "FAIL" and len(calls) == 1
    log = json.loads((tmp_path / "run/agent-output-diagnostics.json").read_text())
    assert log["stage"] == "requirements_data"
    assert [(i["keyword"], i["location"]) for i in log["issues"]] == [(keyword, location)]
    assert not (tmp_path / "run/card-spec.json").exists()
