"""Offline acceptance for feedback anchored to accepted artifacts of one work.

Feedback is evidence, not a verdict: these tests also pin that publishing it
never touches task state, checks or the HAP delivery gate.
"""

import asyncio
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import pytest
from pydantic import ValidationError

from opencard.agents import DeepSeekClient
from opencard.contracts import ContractError
from opencard.contracts.feedback import CardFeedback, FeedbackDraft
from opencard.contracts.internal import PortError
from opencard.contracts.tasks import ModifyCommand, SubmitCommand
from opencard.orchestration import LocalTaskService
from opencard.orchestration.bundle import export_bundle, verify_bundle

ROOT = Path(__file__).resolve().parents[3]
FIXTURE = ROOT / "backend/tests/fixtures/smoke_static_2x2"
EXAMPLES = ROOT / "backend/src/opencard/agents/examples"
SCHEMA_EXAMPLES = ROOT / "schemas/examples/v0.1"


def candidate(kind):
    return {"status": "candidate", "payload": json.loads((EXAMPLES / f"{kind}.json").read_text())}


def make_service(tmp_path, bodies=None):
    requests = []
    bodies = [candidate("card-spec"), candidate("layout-spec")] if bodies is None else bodies

    def handler(req):
        requests.append(json.loads(req.content))
        body = bodies[len(requests) - 1]
        return httpx.Response(
            200,
            json={
                "model": "fixture-model",
                "usage": {"prompt_tokens": 10, "completion_tokens": 20, "total_tokens": 30},
                "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(body)}}],
            },
        )

    service = LocalTaskService(
        tmp_path / "tasks",
        profile=FIXTURE / "profile.json",
        template=ROOT / "examples/baseline-card",
        template_manifest=ROOT / "schemas/examples/v0.1/source-manifest.json",
        client_factory=lambda: DeepSeekClient(
            "test-credential-do-not-persist", transport=httpx.MockTransport(handler)
        ),
    )
    return service, requests


def command(**changes):
    return SubmitCommand(
        description="本周学习，完成数据库实验，周五20:00截止", idempotency_key="demo", **changes
    )


def baseline(tmp_path):
    service, _ = make_service(tmp_path)
    request = service.submit(command())
    final = asyncio.run(service.advance(request.request_id))
    assert final.state == "BLOCKED_ENVIRONMENT", final.error_code  # No SDK in this offline test.
    return service, final


def draft(**changes):
    values = (
        {
            "category": "text_truncated",
            "description": "2x2 下书名被截断，作者消失",
            "expected": "书名与作者完整显示",
            "actual": "显示为「数据库系统概…」",
            "size": "2x2",
        }
        | changes
    )
    return FeedbackDraft(**values)


def accepted(parent, kind):
    return next(ref for ref in parent.latest_artifacts if ref.kind == kind)


def test_feedback_is_published_immutably_and_anchored_to_accepted_artifacts(tmp_path):
    service, parent = baseline(tmp_path)
    card = accepted(parent, "card_spec")

    ref = service.add_feedback(
        parent.request_id,
        draft(information_ids=["title_info"], node_ids=["v2x2_title"], artifact_refs=[card]),
    )
    assert ref.kind == "feedback" and ref.schema_version == "0.1.0"
    stored = CardFeedback.model_validate_json(
        service.read_artifact(parent.request_id, "feedback", ref.revision)
    )
    assert stored.request_id == parent.request_id and stored.task_id == parent.task_id
    assert stored.feedback_id.startswith("fb_")
    assert stored.artifact_refs == [card]
    assert stored.information_ids == ["title_info"] and stored.node_ids == ["v2x2_title"]

    # Repeating the identical draft is idempotent: no second revision.
    assert (
        service.add_feedback(
            parent.request_id,
            draft(information_ids=["title_info"], node_ids=["v2x2_title"], artifact_refs=[card]),
        )
        == ref
    )
    assert [item.feedback_id for item in service.feedback(parent.request_id)] == [
        stored.feedback_id
    ]

    # Feedback is evidence only: task state, checks and gate semantics are untouched.
    after = service.get(parent.request_id)
    assert after.state == parent.state and after.checks == parent.checks
    with pytest.raises(PortError) as error:
        service.read_artifact(parent.request_id, "hap")
    assert error.value.code == "ARTIFACT_NOT_DELIVERABLE"


def test_feedback_without_artifact_anchor_still_records_the_request(tmp_path):
    service, parent = baseline(tmp_path)
    ref = service.add_feedback(parent.request_id, draft())
    stored = CardFeedback.model_validate_json(
        service.read_artifact(parent.request_id, "feedback", ref.revision)
    )
    assert stored.artifact_refs == [] and stored.request_id == parent.request_id


def test_feedback_rejects_forged_or_foreign_anchors(tmp_path):
    service, parent = baseline(tmp_path)
    card = accepted(parent, "card_spec")

    forged = card.model_copy(update={"sha256": "0" * 64})
    with pytest.raises(PortError) as error:
        service.add_feedback(parent.request_id, draft(artifact_refs=[forged]))
    assert error.value.code == "FEEDBACK_UNKNOWN_ANCHOR"

    restarted, _ = make_service(tmp_path)
    other = restarted.submit(command().model_copy(update={"idempotency_key": "other"}))
    asyncio.run(restarted.advance(other.request_id))
    foreign = accepted(restarted.get(other.request_id), "card_spec")
    with pytest.raises(PortError) as error:
        service.add_feedback(parent.request_id, draft(artifact_refs=[foreign]))
    assert error.value.code == "FEEDBACK_UNKNOWN_ANCHOR"


def test_feedback_requires_an_existing_request(tmp_path):
    service, _ = baseline(tmp_path)
    with pytest.raises(PortError) as error:
        service.add_feedback("req_" + "0" * 32, draft())
    assert error.value.code == "TASK_NOT_FOUND"


@pytest.mark.parametrize(
    "changes",
    [
        {"description": "   "},
        {"category": "not-a-category"},
        {"node_ids": ["Bad-Node"]},
        {"information_ids": ["1_leading_digit"]},
        {"severity": "urgent"},
    ],
)
def test_feedback_draft_validation(changes):
    values = {"category": "other", "description": "说明"} | changes
    with pytest.raises(ValidationError):
        FeedbackDraft.model_validate(values)


def test_publication_rejects_schema_invalid_feedback(tmp_path):
    service, parent = baseline(tmp_path)
    context = service.publications.context(parent.task_id, parent.request_id)
    with pytest.raises(ContractError):
        service.publications.publish(context, "feedback", b'{"schemaVersion": "0.1.0"}')

    example = json.loads((SCHEMA_EXAMPLES / "feedback.json").read_text(encoding="utf-8"))
    example["viewport"]["width"] = 0  # Schema bounds a real vp viewport; pydantic alone does not.
    with pytest.raises(ContractError):
        service.publications.publish(
            context, "feedback", json.dumps(example, ensure_ascii=False).encode()
        )


def test_feedback_is_exported_in_the_evidence_bundle(tmp_path):
    service, parent = baseline(tmp_path)
    card = accepted(parent, "card_spec")
    ref = service.add_feedback(parent.request_id, draft(artifact_refs=[card]))
    # Fixture completion: the build gate is exercised in the real-toolchain scripts.
    context = service.publications.context(parent.task_id, parent.request_id)
    service.publications.publish(context, "hap", b"test-only-placeholder-not-a-real-hap")
    with service._db() as db:
        view = service._get(db, parent.request_id)
        view.state = "COMPLETED"
        service._save(db, view)

    bundle_path = tmp_path / "bundle.zip"
    export_bundle(service, parent.request_id, bundle_path)
    bundle = verify_bundle(bundle_path)
    assert any(entry.ref.kind == "feedback" for entry in bundle.artifacts)
    assert any(entry.ref == ref for entry in bundle.artifacts)
    assert bundle.task.state == "COMPLETED"


def test_feedback_rejects_anchor_from_previous_version(tmp_path):
    service, first = baseline(tmp_path)
    child = service.modify(
        first.request_id, ModifyCommand(description="两周计划", idempotency_key="v2")
    )
    restarted, _ = make_service(tmp_path)
    asyncio.run(restarted.advance(child.request_id))

    with pytest.raises(PortError) as error:
        restarted.add_feedback(
            child.request_id, draft(artifact_refs=[accepted(first, "card_spec")])
        )
    assert error.value.code == "FEEDBACK_UNKNOWN_ANCHOR"


def test_feedback_requires_an_accepted_artifact(tmp_path):
    service, _ = make_service(tmp_path)
    fresh = service.submit(command())  # RECEIVED, nothing generated yet
    with pytest.raises(PortError) as error:
        service.add_feedback(fresh.request_id, draft())
    assert error.value.code == "FEEDBACK_WITHOUT_BASELINE"
    assert service.feedback(fresh.request_id) == []


def test_concurrent_same_draft_creates_one_record(tmp_path):
    service, parent = baseline(tmp_path)
    with ThreadPoolExecutor(max_workers=8) as pool:
        refs = list(
            pool.map(
                lambda _: service.add_feedback(
                    parent.request_id, draft(artifact_refs=[accepted(parent, "card_spec")])
                ),
                range(12),
            )
        )
    assert len({(ref.artifact_id, ref.revision) for ref in refs}) == 1
    assert len(service.feedback(parent.request_id)) == 1


def test_concurrent_distinct_drafts_keep_contiguous_revisions(tmp_path):
    service, parent = baseline(tmp_path)
    with ThreadPoolExecutor(max_workers=8) as pool:
        refs = list(
            pool.map(
                lambda index: service.add_feedback(
                    parent.request_id,
                    draft(
                        description=f"并发反馈 {index}",
                        artifact_refs=[accepted(parent, "card_spec")],
                    ),
                ),
                range(8),
            )
        )
    assert {ref.revision for ref in refs} == set(range(1, 9))
    records = service.feedback(parent.request_id)
    assert len(records) == 8 and len({record.feedback_id for record in records}) == 8


def test_cli_feedback_add_and_list(tmp_path, monkeypatch):
    service, parent = baseline(tmp_path)
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    draft_path = tmp_path / "feedback.json"
    draft_path.write_text(
        json.dumps(
            {
                "category": "wrong_component",
                "description": "2x4 用了时间轴，应该是进度条",
                "expected": "显示进度条",
                "actual": "显示了时间轴",
                "size": "2x4",
                "informationIds": ["progress_info"],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    base = [
        sys.executable,
        "-m",
        "opencard.orchestration.cli",
        "--root",
        str(service.root),
        "--profile",
        str(FIXTURE / "profile.json"),
        "--template",
        str(ROOT / "examples/baseline-card"),
        "--template-manifest",
        str(ROOT / "schemas/examples/v0.1/source-manifest.json"),
    ]
    added = subprocess.run(
        [*base, "feedback-add", parent.request_id, "--file", str(draft_path)],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert added.returncode == 0, added.stdout + added.stderr
    ref = json.loads(added.stdout)
    assert ref["kind"] == "feedback" and ref["artifactId"] == "feedback"

    listed = subprocess.run(
        [*base, "feedback-list", parent.request_id], capture_output=True, text=True, timeout=30
    )
    assert listed.returncode == 0
    items = json.loads(listed.stdout)
    assert [item["category"] for item in items] == ["wrong_component"]
    assert items[0]["size"] == "2x4"

