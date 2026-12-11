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
