"""Offline acceptance for feedback anchored to accepted artifacts of one work.

Feedback is evidence, not a verdict: these tests also pin that publishing it
never touches task state, checks or the HAP delivery gate.
"""

import asyncio
import hashlib
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Thread

import httpx
import pytest
from pydantic import ValidationError

from opencard.agents import DeepSeekClient
from opencard.contracts import ContractError, LayoutSpec
from opencard.contracts.display import DisplayTargets
from opencard.contracts.feedback import CardFeedback, FeedbackDraft
from opencard.contracts.internal import PortError
from opencard.contracts.tasks import ModifyCommand, SubmitCommand
from opencard.orchestration import LocalTaskService
from opencard.orchestration.bundle import export_bundle, verify_bundle

ROOT = Path(__file__).resolve().parents[3]
FIXTURE = ROOT / "backend/tests/fixtures/smoke_static_2x2"
EXAMPLES = ROOT / "backend/src/opencard/agents/examples"
SCHEMA_EXAMPLES = ROOT / "schemas/examples/v0.1"
THREE_SIZE_PROFILE = ROOT / "backend/examples/profile-static-three-sizes.json"


def candidate(kind):
    return {"status": "candidate", "payload": json.loads((EXAMPLES / f"{kind}.json").read_text())}


def make_service(tmp_path, bodies=None, *, profile=FIXTURE / "profile.json"):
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
        profile=profile,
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


def three_size_service(tmp_path, heading):
    candidates = ROOT / "backend/tests/fixtures/adaptation_candidates"
    card = json.loads((candidates / "normal-card.json").read_bytes())
    layout = json.loads((candidates / "normal-layout.json").read_bytes())
    for variant in layout["payload"]["variants"]:
        variant["root"]["children"][0]["value"]["literal"] = heading
    service, _ = make_service(tmp_path, [card, layout], profile=THREE_SIZE_PROFILE)
    return service


def test_feedback_still_locates_v2_wide_layout_after_v3_is_generated(tmp_path):
    service = three_size_service(tmp_path, "本周学习")
    targets = ROOT / "backend/examples/display-targets-three-sizes.json"
    v1 = service.submit(
        command(
            sizes=["2x2", "2x4", "4x4"],
            display_targets=DisplayTargets.model_validate_json(targets.read_bytes()),
        )
    )
    asyncio.run(service.advance(v1.request_id))

    service = three_size_service(tmp_path, "两周计划")
    v2 = service.modify(v1.request_id, ModifyCommand(description="两周计划", idempotency_key="v2"))
    v2 = asyncio.run(service.advance(v2.request_id))
    v2_layout = accepted(v2, "layout_spec")
    with pytest.raises(PortError) as error:
        service.add_feedback(v2.request_id, draft(size="2x4", node_ids=["heading_2_2"]))
    assert error.value.code == "FEEDBACK_NODE_NOT_IN_LAYOUT"
    with pytest.raises(PortError) as error:
        service.add_feedback(
            v2.request_id, draft(size=None, node_ids=["heading_2_2", "heading_2_4"])
        )
    assert error.value.code == "FEEDBACK_NODE_NOT_IN_LAYOUT"
    assert service.feedback(v2.request_id) == []

    feedback = draft(size="2x4", node_ids=["heading_2_4"])
    feedback_ref = service.add_feedback(v2.request_id, feedback)
    assert service.feedback(v2.request_id)[0].artifact_refs == [v2_layout]

    service = three_size_service(tmp_path, "三周计划")
    v3 = service.modify(v2.request_id, ModifyCommand(description="三周计划", idempotency_key="v3"))
    v3 = asyncio.run(service.advance(v3.request_id))
    assert [node.version for node in service.lineage(v3.request_id).nodes] == [1, 2, 3]
    assert accepted(v3, "layout_spec").sha256 != v2_layout.sha256

    restarted, _ = make_service(tmp_path, profile=THREE_SIZE_PROFILE)
    assert restarted.feedback(v3.request_id) == []
    assert restarted.add_feedback(v2.request_id, feedback) == feedback_ref
    explicit = draft(size="2x4", node_ids=["heading_2_4"], artifact_refs=[v2_layout])
    assert restarted.add_feedback(v2.request_id, explicit) == feedback_ref
    [record] = restarted.feedback(v2.request_id)
    [layout_ref] = record.artifact_refs
    assert record.request_id == v2.request_id and record.size == "2x4"
    assert record.node_ids == ["heading_2_4"]
    raw = restarted.read_artifact(record.request_id, layout_ref.artifact_id, layout_ref.revision)
    assert hashlib.sha256(raw).hexdigest() == layout_ref.sha256 == v2_layout.sha256
    layout = LayoutSpec.model_validate_json(raw)
    wide = next(variant for variant in layout.variants if variant.size == record.size)
    assert wide.root.id == "root_2_4"
    assert "两周计划" in wide.model_dump_json()


def test_work_detail_opens_an_older_version_and_continues_it(tmp_path):
    from opencard.work_detail import make_work_server

    service, first = baseline(tmp_path)
    second = service.modify(
        first.request_id, ModifyCommand(description="两周学习", idempotency_key="older-page")
    )
    service, _ = make_service(tmp_path)
    final = asyncio.run(service.advance(second.request_id))
    service, _ = make_service(tmp_path)
    with make_work_server(service, 0) as server:
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        origin = f"http://127.0.0.1:{server.server_port}"
        try:
            with httpx.Client(base_url=origin, headers={"Origin": origin}, timeout=30) as client:
                assert "作品详情" in client.get("/").text
                assert client.get("/app.js").status_code == 200
                index = client.get("/api/works").raise_for_status().json()
                assert [work["requestId"] for work in index] == [first.request_id]
                older = f"/api/versions/{first.request_id}"
                detail = client.get(older).raise_for_status().json()
                assert detail["task"]["requestId"] == first.request_id
                assert [v["requestId"] for v in detail["versions"]] == [
                    first.request_id, second.request_id,
                ]
                assert detail["layout"]["variants"][0]["size"] == "2x2"
                assert detail["sourceText"]["2x2"]
                assert client.get(f"/api/versions/{second.request_id}").json()["description"] == (
                    "两周学习"
                )
                payload = {"size": "2x2", "category": "other", "description": "在旧版提交反馈"}
                assert client.post(
                    older + "/feedback", json=payload, headers={"Origin": "https://example.com"}
                ).status_code == 403
                saved = client.post(older + "/feedback", json=payload).raise_for_status().json()
                assert saved["requestId"] == first.request_id
                assert saved["artifactRefs"][0]["sha256"] == accepted(first, "layout_spec").sha256
                wrong = client.post(older + "/feedback", json=payload | {"size": "2x4"})
                assert wrong.json()["code"] == "FEEDBACK_SIZE_NOT_IN_LAYOUT"
                revised = client.post(
                    older + "/modify",
                    json={"description": "三周计划", "idempotencyKey": "via-work-page"},
                ).raise_for_status().json()
                assert revised["version"] == 2 and revised["modifyOfRequestId"] == first.request_id
                new_path = f"/api/versions/{revised['requestId']}"
                generated = client.post(new_path + "/advance", json={}).raise_for_status().json()
                assert any(ref["kind"] == "layout_spec" for ref in generated["latestArtifacts"])
                assert service.get(second.request_id) == final
                assert len(service.feedback(first.request_id)) == 1
                assert not service.feedback(second.request_id)
        finally:
            server.shutdown()
            worker.join()


def test_feedback_is_published_immutably_and_anchored_to_accepted_artifacts(tmp_path):
    service, parent = baseline(tmp_path)
    card = accepted(parent, "card_spec")

    ref = service.add_feedback(
        parent.request_id,
        draft(information_ids=["task"], node_ids=["task_text"], artifact_refs=[card]),
    )
    assert ref.kind == "feedback" and ref.schema_version == "0.1.0"
    stored = CardFeedback.model_validate_json(
        service.read_artifact(parent.request_id, "feedback", ref.revision)
    )
    assert stored.request_id == parent.request_id and stored.task_id == parent.task_id
    assert stored.feedback_id.startswith("fb_")
    assert stored.artifact_refs == [card, accepted(parent, "layout_spec")]
    assert stored.information_ids == ["task"] and stored.node_ids == ["task_text"]

    # Repeating the identical draft is idempotent: no second revision.
    assert (
        service.add_feedback(
            parent.request_id,
            draft(information_ids=["task"], node_ids=["task_text"], artifact_refs=[card]),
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
    ref = service.add_feedback(parent.request_id, draft(size=None))
    stored = CardFeedback.model_validate_json(
        service.read_artifact(parent.request_id, "feedback", ref.revision)
    )
    assert stored.artifact_refs == [] and stored.request_id == parent.request_id


def test_feedback_rejects_size_missing_from_accepted_layout(tmp_path):
    service, parent = baseline(tmp_path)
    with pytest.raises(PortError) as error:
        service.add_feedback(parent.request_id, draft(size="2x4"))
    assert error.value.code == "FEEDBACK_SIZE_NOT_IN_LAYOUT"
    assert service.feedback(parent.request_id) == []


def test_feedback_infers_size_from_node_when_omitted(tmp_path):
    service, parent = baseline(tmp_path)
    service.add_feedback(parent.request_id, draft(size=None, node_ids=["task_text"]))
    [stored] = service.feedback(parent.request_id)
    assert stored.size == "2x2" and stored.artifact_refs == [accepted(parent, "layout_spec")]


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
                "description": "2x2 用了时间轴，应该是进度条",
                "expected": "显示进度条",
                "actual": "显示了时间轴",
                "size": "2x2",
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
    assert items[0]["size"] == "2x2"
    assert items[0]["artifactRefs"] == [
        accepted(parent, "layout_spec").model_dump(mode="json", by_alias=True)
    ]

