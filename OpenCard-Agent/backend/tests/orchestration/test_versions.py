"""Offline acceptance for version continuation, lineage and comparison.

No SDK, no Previewer and no paid model: every workflow runs against the fixture
HTTP transport already used by ``test_service.py``.
"""

import asyncio
import hashlib
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import pytest

from opencard.agents import DeepSeekClient
from opencard.contracts.display import DisplayTargets
from opencard.contracts.internal import PortError
from opencard.contracts.tasks import ModifyCommand, SubmitCommand
from opencard.orchestration import LocalTaskService
from opencard.orchestration import service as service_module
from opencard.orchestration.versions import diff_json

ROOT = Path(__file__).resolve().parents[3]
FIXTURE = ROOT / "backend/tests/fixtures/smoke_static_2x2"
CANDIDATES = ROOT / "backend/tests/fixtures/adaptation_candidates"
TARGETS = ROOT / "backend/examples/display-targets-three-sizes.json"
EXAMPLES = ROOT / "backend/src/opencard/agents/examples"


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


def tweaked_layout():
    """Same shape as the fixture layout with one visible literal changed."""
    layout = candidate("layout-spec")
    layout["payload"]["variants"][0]["root"]["children"][0]["value"]["literal"] = "两周学习"
    return layout


def baseline(tmp_path, bodies=None):
    service, calls = make_service(tmp_path, bodies)
    request = service.submit(command())
    final = asyncio.run(service.advance(request.request_id))
    assert final.state == "BLOCKED_ENVIRONMENT", final.error_code  # No SDK in this offline test.
    assert {"card_spec", "layout_spec", "source_manifest"} <= {
        ref.kind for ref in final.latest_artifacts
    }
    return service, final, calls


def artifact_snapshot(service, request_id):
    view = service.get(request_id)
    return {
        (ref.kind, ref.revision): hashlib.sha256(
            service.read_artifact(request_id, ref.kind, ref.revision)
        ).hexdigest()
        for ref in view.latest_artifacts
    }


def test_modify_creates_next_version_without_touching_parent(tmp_path):
    service, parent, calls = baseline(tmp_path)
    before = artifact_snapshot(service, parent.request_id)

    child = service.modify(
        parent.request_id,
        ModifyCommand(description="改为两周学习计划", idempotency_key="v2"),
    )

    assert child.request_id != parent.request_id
    assert child.modify_of_request_id == parent.request_id
    assert child.version == 2
    assert child.state == "RECEIVED" and child.model_calls_reserved == 0
    assert child.latest_artifacts == [] and child.retry_of_request_id is None
    # Continuing a work never executes nor rewrites the parent.
    assert len(calls) == 2
    assert service.get(parent.request_id) == parent
    assert artifact_snapshot(service, parent.request_id) == before

    restarted, calls2 = make_service(
        tmp_path, [candidate("card-spec"), tweaked_layout()]
    )
    final = asyncio.run(restarted.advance(child.request_id))
    assert final.state == "BLOCKED_ENVIRONMENT" and final.version == 2
    assert len(calls2) == 2 and final.model_calls_reserved == 2
    assert {"card_spec", "layout_spec", "source_manifest"} <= {
        ref.kind for ref in final.latest_artifacts
    }
    assert artifact_snapshot(restarted, parent.request_id) == before


def test_modify_is_idempotent_and_scoped_to_parent(tmp_path):
    service, parent, _ = baseline(tmp_path)
    first = service.modify(
        parent.request_id, ModifyCommand(description="两周计划", idempotency_key="v2")
    )
    again = service.modify(
        parent.request_id, ModifyCommand(description="两周计划", idempotency_key="v2")
    )
    assert again.request_id == first.request_id and again.version == 2

    with pytest.raises(PortError) as error:
        service.modify(
            parent.request_id, ModifyCommand(description="另一个修改", idempotency_key="v2")
        )
    assert error.value.code == "IDEMPOTENCY_CONFLICT"
    assert service.get(parent.request_id) == parent


def test_modify_rejects_uneditable_or_baseless_parents(tmp_path):
    service, _ = make_service(tmp_path)
    fresh = service.submit(command())
    with pytest.raises(PortError) as error:
        service.modify(fresh.request_id, ModifyCommand(description="x", idempotency_key="v2"))
    assert error.value.code == "MODIFY_PARENT_NOT_EDITABLE"

    with pytest.raises(PortError) as error:
        service.modify(
            fresh.request_id, ModifyCommand(description="x", idempotency_key="v2-again")
        )
    assert error.value.code == "MODIFY_PARENT_NOT_EDITABLE"

    cancelled = service.cancel(fresh.request_id, "用户取消")
    assert cancelled.state == "CANCELLED"
    with pytest.raises(PortError) as error:
        service.modify(cancelled.request_id, ModifyCommand(description="x", idempotency_key="v3"))
    assert error.value.code == "MODIFY_PARENT_NOT_EDITABLE"

    with pytest.raises(PortError) as error:
        service.modify("req_" + "0" * 32, ModifyCommand(description="x", idempotency_key="v4"))
    assert error.value.code == "TASK_NOT_FOUND"


def test_modify_rejects_terminal_parent_without_accepted_baseline(tmp_path):
    service, _ = make_service(tmp_path)
    parent = service.submit(command())
    with service._db() as db:
        view = service._get(db, parent.request_id)
        view.state = "COMPLETED"
        service._save(db, view)
    with pytest.raises(PortError) as error:
        service.modify(parent.request_id, ModifyCommand(description="x", idempotency_key="v2"))
    assert error.value.code == "MODIFY_BASELINE_MISSING"


def test_lineage_orders_root_to_tip(tmp_path):
    service, parent, _ = baseline(tmp_path)
    second = service.modify(
        parent.request_id, ModifyCommand(description="两周计划", idempotency_key="v2")
    )
    restarted, _ = make_service(tmp_path, [candidate("card-spec"), tweaked_layout()])
    asyncio.run(restarted.advance(second.request_id))
    third = restarted.modify(
        second.request_id, ModifyCommand(description="两周计划，增加实验", idempotency_key="v3")
    )

    chain = restarted.lineage(third.request_id)
    assert [node.request_id for node in chain.nodes] == [
        parent.request_id,
        second.request_id,
        third.request_id,
    ]
    assert [node.version for node in chain.nodes] == [1, 2, 3]
    assert [node.relation for node in chain.nodes] == ["root", "modify", "modify"]
    assert chain.request_id == third.request_id
    # Each earlier node keeps its own accepted payloads; the tip has none yet.
    assert chain.nodes[0].artifacts and chain.nodes[1].artifacts
    assert chain.nodes[2].artifacts == []


def test_modify_accepts_completed_parent_and_keeps_it_untouched(tmp_path):
    service, parent, _ = baseline(tmp_path)
    # Fixture completion: the real build gate belongs to advance, not to versioning.
    with service._db() as db:
        view = service._get(db, parent.request_id)
        view.state = "COMPLETED"
        service._save(db, view)
    completed = service.get(parent.request_id)
    before = artifact_snapshot(service, parent.request_id)

    child = service.modify(
        completed.request_id, ModifyCommand(description="两周学习计划", idempotency_key="v2")
    )
    assert child.version == 2 and child.modify_of_request_id == completed.request_id
    assert child.state == "RECEIVED" and child.latest_artifacts == []
    assert service.get(parent.request_id) == completed
    assert artifact_snapshot(service, parent.request_id) == before


def test_modify_inherits_three_size_targets_from_parent_command(tmp_path):
    def scenario(name):
        return json.loads((CANDIDATES / f"normal-{name}.json").read_text())

    service, _ = make_service(tmp_path, [scenario("card"), scenario("layout")])
    service.profile = ROOT / "backend/examples/profile-static-three-sizes.json"
    targets = DisplayTargets.model_validate_json(TARGETS.read_bytes())
    first = service.submit(
        SubmitCommand(
            description="本周学习：完成数据库实验，周五20:00截止",
            idempotency_key="three-sizes",
            sizes=["2x2", "2x4", "4x4"],
            display_targets=targets,
        )
    )
    final = asyncio.run(service.advance(first.request_id))
    assert {"card_spec", "layout_spec", "source_manifest", "source_archive"} <= {
        ref.kind for ref in final.latest_artifacts
    }

    child = service.modify(
        final.request_id, ModifyCommand(description="两周计划", idempotency_key="three-sizes-v2")
    )
    with service._db() as db:
        row = db.execute(
            "SELECT body FROM tasks WHERE request_id=?", (child.request_id,)
        ).fetchone()
    assert row is not None
    body = json.loads(row[0])
    assert body["sizes"] == ["2x2", "2x4", "4x4"]
    assert body["displayTargets"] == json.loads(TARGETS.read_text())
    assert child.version == 2


def test_lineage_follows_retry_relation(tmp_path):
    service, parent, _ = baseline(tmp_path)
    child = service.submit(command().model_copy(update={"idempotency_key": "retry-child"}))
    with service._db() as db:
        view = service._get(db, child.request_id)
        view.retry_of_request_id = parent.request_id
        service._save(db, view)
    chain = service.lineage(child.request_id)
    assert [node.request_id for node in chain.nodes] == [parent.request_id, child.request_id]
    assert [node.relation for node in chain.nodes] == ["root", "retry"]


def test_lineage_reports_depth_separately_from_cycle(tmp_path, monkeypatch):
    service, parent, _ = baseline(tmp_path)
    child = service.modify(
        parent.request_id, ModifyCommand(description="两周计划", idempotency_key="v2")
    )
    # A one-node budget makes the second node overflow without a longer chain.
    monkeypatch.setattr(service_module, "MAX_VERSION_NODES", 1)
    with pytest.raises(PortError) as error:
        service.lineage(child.request_id)
    assert error.value.code == "VERSION_CHAIN_TOO_DEEP"

    monkeypatch.setattr(service_module, "MAX_VERSION_NODES", 100)
    with service._db() as db:
        view = service._get(db, parent.request_id)
        view.modify_of_request_id = child.request_id
        service._save(db, view)
    with pytest.raises(PortError) as error:
        service.lineage(child.request_id)
    assert error.value.code == "VERSION_CHAIN_CYCLE"


def test_concurrent_modify_same_key_creates_one_version(tmp_path):
    service, parent, _ = baseline(tmp_path)
    with ThreadPoolExecutor(max_workers=8) as pool:
        children = list(
            pool.map(
                lambda _: service.modify(
                    parent.request_id,
                    ModifyCommand(description="并发同一修改", idempotency_key="same-key"),
                ),
                range(12),
            )
        )
    assert len({child.request_id for child in children}) == 1
    with service._db() as db:
        assert db.execute("SELECT COUNT(*) FROM tasks").fetchone()[0] == 2
    assert service.get(parent.request_id) == parent


def test_concurrent_modify_distinct_keys_creates_one_version_each(tmp_path):
    service, parent, _ = baseline(tmp_path)
    with ThreadPoolExecutor(max_workers=8) as pool:
        children = list(
            pool.map(
                lambda index: service.modify(
                    parent.request_id,
                    ModifyCommand(description=f"并发修改 {index}", idempotency_key=f"key-{index}"),
                ),
                range(8),
            )
        )
    assert len({child.request_id for child in children}) == 8
    assert {child.version for child in children} == {2}
    with service._db() as db:
        assert db.execute("SELECT COUNT(*) FROM tasks").fetchone()[0] == 9
    assert service.get(parent.request_id) == parent


def test_compare_reports_same_changed_and_missing_kinds(tmp_path):
    service, parent, _ = baseline(tmp_path)
    same = service.compare_versions(parent.request_id, parent.request_id)
    assert {d.status for d in same.artifacts} == {"same"}
    assert [d.kind for d in same.artifacts] == sorted(ref.kind for ref in parent.latest_artifacts)

    child = service.modify(
        parent.request_id, ModifyCommand(description="两周计划", idempotency_key="v2")
    )
    restarted, _ = make_service(tmp_path, [candidate("card-spec"), tweaked_layout()])
    asyncio.run(restarted.advance(child.request_id))

    comparison = restarted.compare_versions(parent.request_id, child.request_id)
    by_kind = {difference.kind: difference for difference in comparison.artifacts}
    # Generated card identity derives from the requirement text, so a re-worded
    # version reports a new cardId; lineage remains the stable work identity.
    assert by_kind["card_spec"].status == "changed"
    assert [change.split(":")[0] for change in by_kind["card_spec"].changes] == ["~ /cardId"]
    assert by_kind["layout_spec"].status == "changed"
    assert any(
        change.startswith("~ /variants/0/root/children/0/value/literal")
        for change in by_kind["layout_spec"].changes
    )
    assert any(
        change.startswith("~ /cardSpecRef/sha256")
        for change in by_kind["layout_spec"].changes
    )
    assert comparison.left_state == "BLOCKED_ENVIRONMENT"
    assert comparison.right_state == "BLOCKED_ENVIRONMENT"

    reversed_comparison = restarted.compare_versions(child.request_id, parent.request_id)
    reversed_by_kind = {d.kind: d for d in reversed_comparison.artifacts}
    assert reversed_by_kind["layout_spec"].status == "changed"


def test_compare_unknown_request_is_not_found(tmp_path):
    service, parent, _ = baseline(tmp_path)
    with pytest.raises(PortError) as error:
        service.compare_versions(parent.request_id, "req_" + "0" * 32)
    assert error.value.code == "TASK_NOT_FOUND"


def test_diff_json_is_bounded_and_stable():
    left = {"a": 1, "b": [1, 2], "c": {"d": "x"}}
    right = {"a": 2, "b": [1], "c": {"e": "y"}}
    changes, truncated = diff_json(left, right)
    assert not truncated
    assert changes == [
        "~ /a: 1 -> 2",
        "- /b/1",
        "- /c/d",
        "+ /c/e",
    ]

    many_changes, truncated = diff_json({"k": list(range(100))}, {"k": []}, limit=5)
    assert truncated and len(many_changes) == 5


def test_cli_modify_lineage_and_compare(tmp_path, monkeypatch):
    service, parent, _ = baseline(tmp_path)
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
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
    modified = subprocess.run(
        [
            *base,
            "modify",
            parent.request_id,
            "--description",
            "改为两周学习计划",
            "--idempotency-key",
            "cli-v2",
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert modified.returncode == 0, modified.stdout + modified.stderr
    child = json.loads(modified.stdout)
    assert child["modifyOfRequestId"] == parent.request_id and child["version"] == 2

    chain = subprocess.run(
        [*base, "lineage", child["requestId"]], capture_output=True, text=True, timeout=30
    )
    assert chain.returncode == 0
    nodes = json.loads(chain.stdout)["nodes"]
    assert [node["requestId"] for node in nodes] == [parent.request_id, child["requestId"]]

    comparison = subprocess.run(
        [*base, "compare", parent.request_id, child["requestId"]],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert comparison.returncode == 0
    assert json.loads(comparison.stdout)["leftRequestId"] == parent.request_id

