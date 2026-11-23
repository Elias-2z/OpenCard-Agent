import asyncio
import errno
import hashlib
import io
import json
import os
import sqlite3
import subprocess
import sys
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from pydantic import ValidationError

from opencard.agents import DeepSeekClient
from opencard.contracts.internal import BuildObservation, PortError, ToolchainConfig
from opencard.contracts.tasks import SubmitCommand
from opencard.model_flow import FlowResult
from opencard.orchestration import LocalTaskService
from opencard.orchestration import service as service_module

ROOT = Path(__file__).resolve().parents[3]
FIXTURE = ROOT / "backend/tests/fixtures/smoke_static_2x2"
EXAMPLES = ROOT / "backend/src/opencard/agents/examples"


def candidate(kind):
    return {"status": "candidate", "payload": json.loads((EXAMPLES / f"{kind}.json").read_text())}


QUESTION = {
    "status": "clarification",
    "questions": [
        {
            "questionId": "data",
            "reason": "需要静态数据",
            "question": "使用示例数据吗？",
            "blocking": True,
            "choices": [],
        }
    ],
}


def make_service(tmp_path, bodies=None, factory=None):
    requests = []
    bodies = [candidate("card-spec"), candidate("layout-spec")] if bodies is None else bodies

    def handler(req):
        requests.append(json.loads(req.content))
        body = bodies[len(requests) - 1]
        if isinstance(body, int):
            return httpx.Response(body, json={"error": {"message": "secret provider detail"}})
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
        client_factory=factory
        or (
            lambda: DeepSeekClient(
                "test-credential-do-not-persist", transport=httpx.MockTransport(handler)
            )
        ),
    )
    return service, requests


def command(**changes):
    return SubmitCommand(
        description="本周学习，完成数据库实验，周五20:00截止", idempotency_key="demo", **changes
    )


def test_submit_is_durable_and_side_effect_free(tmp_path):
    service, calls = make_service(tmp_path)
    first = service.submit(command())
    assert first.state == "RECEIVED" and first.model_calls_reserved == 0
    assert not calls and not list((service.root / "requests").iterdir())
    assert all(c.status == "NOT_RUN" for c in first.checks)
    again, _ = make_service(tmp_path)
    assert again.get(first.request_id) == first
    assert again.submit(command()) == first
    assert len(again.history(first.request_id)) == 1


def test_same_key_different_body_conflicts(tmp_path):
    service, _ = make_service(tmp_path)
    first = service.submit(command())
    with pytest.raises(PortError, match="different input") as error:
        service.submit(command().model_copy(update={"description": "另一个任务"}))
    assert error.value.code == "IDEMPOTENCY_CONFLICT"
    assert service.get(first.request_id) == first


def test_concurrent_submissions_get_one_identity(tmp_path):
    service, _ = make_service(tmp_path)
    with ThreadPoolExecutor(max_workers=4) as pool:
        views = list(pool.map(lambda _: service.submit(command()), range(12)))
    assert len({v.request_id for v in views}) == 1
    assert len(service.history(views[0].request_id)) == 1


def test_real_generation_without_sdk_is_blocked_not_completed(tmp_path):
    service, requests = make_service(tmp_path)
    request = service.submit(command())
    final = asyncio.run(service.advance(request.request_id))
    assert final.state == "BLOCKED_ENVIRONMENT"
    assert final.error_code == "TOOLCHAIN_NOT_CONFIGURED"
    assert final.model_calls_reserved == 2 and len(requests) == 2
    assert all(c.status == "NOT_RUN" for c in final.checks)
    assert {ref.kind for ref in final.latest_artifacts} == {
        "user_input",
        "capability_profile",
        "card_spec",
        "layout_spec",
        "source_manifest",
        "source_archive",
        "raw_log",
    }
    flow = service.root / "requests" / request.request_id / "flow"
    assert (flow / "source/entry/src/main/resources/base/profile/form_config.json").exists()
    assert (flow / "source-manifest.json").exists()
    phases = {view.state for view in service.history(request.request_id)}
    assert {"RECEIVED", "SPECIFYING", "PLANNING", "GENERATING"} <= phases
    assert "COMPLETED" not in phases
    assert asyncio.run(service.advance(request.request_id)) == final
    assert len(requests) == 2
    with sqlite3.connect(service.root / "tasks.sqlite3") as db:
        rows = db.execute("SELECT state,summary FROM model_calls ORDER BY ordinal").fetchall()
    assert len(rows) == 2 and all(state == "SUCCEEDED" for state, _ in rows)
    assert all(json.loads(summary)["execution_kind"] == "test" for _, summary in rows)
    assert all("content" not in json.loads(summary) for _, summary in rows)
    assert b"test-credential-do-not-persist" not in (service.root / "tasks.sqlite3").read_bytes()


def test_registered_refs_are_used_by_downstream_specs_and_source_download(tmp_path):
    service, _ = make_service(tmp_path)
    request = service.submit(command())
    final = asyncio.run(service.advance(request.request_id))
    refs = {ref.kind: ref for ref in final.latest_artifacts}
    card_bytes = service.read_artifact(request.request_id, "card_spec")
    card = json.loads(card_bytes)
    layout = json.loads(service.read_artifact(request.request_id, "layout_spec"))
    assert card["capabilityProfileRef"] == refs["capability_profile"].model_dump(by_alias=True)
    assert layout["cardSpecRef"] == refs["card_spec"].model_dump(by_alias=True)
    assert hashlib.sha256(card_bytes).hexdigest() == refs["card_spec"].sha256
    manifest = json.loads(service.read_artifact(request.request_id, "source_manifest"))
    archive = service.read_artifact(request.request_id, "source_archive")
    with zipfile.ZipFile(io.BytesIO(archive)) as zip_source:
        assert set(zip_source.namelist()) == {f["path"] for f in manifest["files"]}
    evidence = json.loads(service.read_artifact(request.request_id, "raw_log"))
    assert evidence["flow"]["buildStatus"] == "NOT_RUN"
    assert all(c["executionKind"] == "test" for c in evidence["flow"]["modelCalls"])
    page = service.events(request.request_id, limit=100)
    assert len(page.items) == 2 * len(refs)
    for index in range(0, len(page.items), 2):
        result, decision = (r.message.root for r in page.items[index : index + 2])
        assert result.kind == "result" and decision.kind == "decision"
        assert decision.causation_id == result.message_id
    # TaskView projection may lag a committed M03 receipt after process death.
    with service._db() as db:
        stale = final.model_copy(update={"latest_artifacts": []})
        db.execute(
            "UPDATE tasks SET view=? WHERE request_id=?",
            (stale.model_dump_json(), request.request_id),
        )
    assert service.get(request.request_id).latest_artifacts == final.latest_artifacts
    assert (
        asyncio.run(service.advance(request.request_id)).latest_artifacts == final.latest_artifacts
    )
    assert service.submit(command()).latest_artifacts == final.latest_artifacts
    assert service.events(request.request_id, after=page.next_cursor).items == []


def test_invalid_layout_has_no_accepted_layout_or_source_archive(tmp_path):
    layout = candidate("layout-spec")
    layout["payload"]["variants"][0]["root"]["children"][1]["value"]["field"] = "missing"
    service, _ = make_service(tmp_path, [candidate("card-spec"), layout])
    request = service.submit(command())
    final = asyncio.run(service.advance(request.request_id))
    assert final.state == "FAILED"
    assert {r.kind for r in final.latest_artifacts} == {
        "user_input",
        "capability_profile",
        "card_spec",
        "raw_log",
    }
    with pytest.raises(PortError):
        service.read_artifact(request.request_id, "source_archive")


def test_hap_read_requires_completed_task_even_if_bytes_are_registered(tmp_path):
    service, _ = make_service(tmp_path)
    request = service.submit(command())
    context = service.publications.context(request.task_id, request.request_id)
    service.publications.publish(context, "hap", b"test-not-a-real-hap")
    with pytest.raises(PortError) as error:
        service.read_artifact(request.request_id, "hap")
    assert error.value.code == "ARTIFACT_NOT_DELIVERABLE"


@pytest.mark.parametrize("at_layout", [False, True])
def test_clarification_is_queryable_and_not_automatically_rerun(tmp_path, at_layout):
    service, requests = make_service(
        tmp_path, [candidate("card-spec"), QUESTION] if at_layout else [QUESTION]
    )
    first = service.submit(command())
    final = asyncio.run(service.advance(first.request_id))
    assert final.state == "WAITING_INPUT" and final.pending_questions[0].question_id == "data"
    assert final.stage == ("layout" if at_layout else "requirements")
    assert asyncio.run(service.advance(first.request_id)) == final
    assert len(requests) == (2 if at_layout else 1)


def test_budget_persisted_before_call_and_not_reset_by_new_service(tmp_path):
    service, calls = make_service(tmp_path)
    first = service.submit(command(max_model_calls=1))
    final = asyncio.run(service.advance(first.request_id))
    assert final.state == "BLOCKED_ENVIRONMENT" and final.error_code == "MODEL_BUDGET_EXHAUSTED"
    assert final.model_calls_reserved == 1 and len(calls) == 1
    restarted, calls2 = make_service(tmp_path)
    assert asyncio.run(restarted.advance(first.request_id)) == final
    assert not calls2


def test_server_error_is_not_retried_by_orchestrator(tmp_path):
    service, calls = make_service(tmp_path, [503])
    first = service.submit(command())
    final = asyncio.run(service.advance(first.request_id))
    assert final.state == "BLOCKED_ENVIRONMENT"
    assert final.error_code == "MODEL_OVERLOADED"
    assert final.model_calls_reserved == 1 and len(calls) == 1
    assert b"secret provider detail" not in (service.root / "tasks.sqlite3").read_bytes()


def test_invalid_model_output_fails_without_layout(tmp_path):
    service, calls = make_service(tmp_path, [{"status": "candidate", "payload": {}}])
    first = service.submit(command())
    final = asyncio.run(service.advance(first.request_id))
    assert final.state == "FAILED" and final.error_code == "INVALID_AGENT_OUTPUT"
    assert len(calls) == 1
    assert final.model_calls_reserved == 1
    flow = service.root / "requests" / first.request_id / "flow"
    diagnostic = json.loads((flow / "agent-output-diagnostics.json").read_text())
    report = json.loads((flow / "model-flow-report.json").read_text())
    assert report["model_calls"][0]["total_tokens"] == 30
    accepted = [
        json.loads(service.read_artifact(first.request_id, ref.artifact_id, ref.revision))
        for ref in final.latest_artifacts
        if ref.kind == "raw_log"
    ]
    assert diagnostic in accepted
    assert not {ref.kind for ref in final.latest_artifacts} & {
        "card_spec",
        "layout_spec",
        "source_manifest",
        "source_archive",
        "hap",
    }
    assert asyncio.run(service.advance(first.request_id)) == final and len(calls) == 1


def test_cancel_before_execution_never_creates_client(tmp_path):
    def forbidden():
        pytest.fail("Cancelled task must not create client")

    service, _ = make_service(tmp_path, factory=forbidden)
    first = service.submit(command())
    cancelled = service.cancel(first.request_id, "用户取消")
    assert cancelled.state == "CANCELLED"
    assert asyncio.run(service.advance(first.request_id)) == cancelled
    assert service.cancel(first.request_id, "重复取消") == cancelled


class WaitingClient:
    def __init__(self):
        self.started = asyncio.Event()
        self.cleaned = False

    async def generate(self, request, cancellation=None):
        self.started.set()
        try:
            while not cancellation.is_cancelled():
                await asyncio.sleep(0.005)
            raise PortError("CANCELLED", "Cancelled")
        finally:
            self.cleaned = True


def test_running_cancel_is_terminal_only_after_cleanup_and_worker_is_exclusive(tmp_path):
    async def scenario():
        client = WaitingClient()
        service, _ = make_service(tmp_path, factory=lambda: client)
        first = service.submit(command())
        other = service.submit(command().model_copy(update={"idempotency_key": "other"}))
        work = asyncio.create_task(service.advance(first.request_id))
        await asyncio.wait_for(client.started.wait(), 2)
        with pytest.raises(PortError) as error:
            await service.advance(first.request_id)
        assert error.value.code == "TASK_WORKER_BUSY"
        with pytest.raises(PortError):
            service.recover_interrupted(first.request_id)
        cancelling = service.cancel(first.request_id, "停止")
        assert cancelling.cancel_requested and cancelling.state == "SPECIFYING"
        assert not client.cleaned
        final = await asyncio.wait_for(work, 2)
        assert final.state == "CANCELLED" and client.cleaned
        assert service.get(other.request_id).state == "RECEIVED"
        assert final.model_calls_reserved == 1

    asyncio.run(scenario())


def test_windows_worker_locks_byte_zero_and_distinguishes_contention(tmp_path, monkeypatch):
    service, _ = make_service(tmp_path)
    lock_path = service.root / ".worker.lock"
    lock_path.write_bytes(b"existing file")
    calls = []
    error = None

    def locking(fd, mode, count):
        calls.append((mode, os.lseek(fd, 0, os.SEEK_CUR), count))
        if error is not None:
            raise OSError(error, "locking error")

    monkeypatch.setattr(service_module, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setattr(
        service_module,
        "msvcrt",
        SimpleNamespace(locking=locking, LK_NBLCK=2, LK_UNLCK=0),
        raising=False,
    )
    with pytest.raises(RuntimeError, match="worker interrupted"), service._worker():
        raise RuntimeError("worker interrupted")
    assert calls == [(2, 0, 1), (0, 0, 1)]
    assert lock_path.read_bytes() == b"existing file"

    error = errno.EACCES
    with pytest.raises(PortError) as busy, service._worker():
        pytest.fail("Contended lock was acquired")
    assert busy.value.code == "TASK_WORKER_BUSY"

    error = errno.EINVAL
    with pytest.raises(OSError) as invalid, service._worker():
        pytest.fail("Invalid lock was acquired")
    assert invalid.value.errno == errno.EINVAL
    assert calls[2:] == [(2, 0, 1), (2, 0, 1)]


def test_deadline_cancels_inflight_client_without_resetting_reservation(tmp_path):
    async def scenario():
        client = WaitingClient()
        service, _ = make_service(tmp_path, factory=lambda: client)
        first = service.submit(command(max_active_seconds=1))
        final = await service.advance(first.request_id)
        assert final.state == "BLOCKED_ENVIRONMENT" and final.error_code == "TASK_DEADLINE_EXCEEDED"
        assert client.cleaned and final.model_calls_reserved == 1
        assert (await service.advance(first.request_id)) == final

    asyncio.run(scenario())


def test_external_worker_cancellation_cleans_up_and_propagates(tmp_path):
    async def scenario():
        client = WaitingClient()
        service, _ = make_service(tmp_path, factory=lambda: client)
        first = service.submit(command())
        work = asyncio.create_task(service.advance(first.request_id))
        await client.started.wait()
        work.cancel()
        with pytest.raises(asyncio.CancelledError):
            await work
        assert service.get(first.request_id).state == "CANCELLED" and client.cleaned

    asyncio.run(scenario())


def test_interrupted_claim_can_be_inspected_but_never_reexecuted(tmp_path):
    service, calls = make_service(tmp_path)
    first = service.submit(command())
    # Simulate persistent state immediately after a process dies after claiming.
    with service._db() as db:
        view = service._get(db, first.request_id)
        view.state, view.stage, view.model_calls_reserved = "SPECIFYING", "requirements", 1
        db.execute("UPDATE tasks SET claimed=1 WHERE request_id=?", (first.request_id,))
        service._save(db, view)
    restarted, _ = make_service(tmp_path)
    final = restarted.recover_interrupted(first.request_id)
    assert final.state == "BLOCKED_ENVIRONMENT" and final.model_calls_reserved == 1
    assert final.error_code == "INTERRUPTED_REVIEW_REQUIRED"
    assert asyncio.run(restarted.advance(first.request_id)) == final
    assert not calls


def test_real_process_death_keeps_reservation_and_releases_worker_lock(tmp_path):
    service, _ = make_service(tmp_path)
    first = service.submit(command())
    # Exit inside generate after M07 committed the claim and call reservation.
    script = """
import asyncio, os, sys
from pathlib import Path
from opencard.orchestration import LocalTaskService
class CrashClient:
    async def generate(self, request, cancellation=None):
        os._exit(73)
root, repo, request_id = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
profile = repo/'backend/tests/fixtures/smoke_static_2x2/profile.json'
service = LocalTaskService(root, profile=profile,
    template=repo/'examples/baseline-card',
    template_manifest=repo/'schemas/examples/v0.1/source-manifest.json', client_factory=CrashClient)
asyncio.run(service.advance(request_id))
"""
    process = subprocess.run(
        [sys.executable, "-c", script, str(service.root), str(ROOT), first.request_id],
        capture_output=True,
        timeout=5,
    )
    assert process.returncode == 73
    assert service.get(first.request_id).state == "SPECIFYING"
    assert service.get(first.request_id).model_calls_reserved == 1
    assert service.recover_interrupted(first.request_id).error_code == "INTERRUPTED_REVIEW_REQUIRED"
    assert asyncio.run(service.advance(first.request_id)).state == "BLOCKED_ENVIRONMENT"


@pytest.mark.parametrize("status", ["PASS", "FAIL", "BLOCKED"])
def test_simulated_build_status_keeps_evidence_without_real_delivery(tmp_path, monkeypatch, status):
    async def simulated_build(self, snapshot, config, run):
        run.output_dir.mkdir()
        log = run.output_dir / "build.log"
        log.write_text("SIMULATED BUILD - NOT REAL")
        report = BuildObservation(
            run_id=run.run_id,
            status=status,
            compiler_executed=False,
            toolchain_versions={},
            execution_kind="test",
            exit_code=0,
            source_manifest_sha256="0" * 64,
            started_at="test",
            finished_at="test",
            duration_ms=0,
            command=[],
            log_path=log,
            log_sha256="0" * 64,
            workspace=run.output_dir / "workspace",
            hap_path=None,
            hap_sha256=None,
            issues=[],
        )
        (run.output_dir / "build-report.json").write_text(report.model_dump_json())
        return report

    monkeypatch.setattr("opencard.model_flow.HvigorBuildRunner.build", simulated_build)
    service, calls = make_service(tmp_path)
    service.config = ToolchainConfig(Path("/not-used"), Path("/not-used"))
    first = service.submit(command())
    final = asyncio.run(service.advance(first.request_id))
    assert len(calls) == 2
    assert "hap" not in {ref.kind for ref in final.latest_artifacts}
    if status == "PASS":
        assert final.state == "BLOCKED_ENVIRONMENT" and final.error_code == "BUILD_EVIDENCE_INVALID"
        assert all(c.status == "NOT_RUN" for c in final.checks)
    else:
        assert final.state == ("FAILED" if status == "FAIL" else "BLOCKED_ENVIRONMENT")
        assert final.checks[0].status == status
        evidence = json.loads(service.read_artifact(first.request_id, "raw_log"))
        assert evidence["buildObservation"]["execution_kind"] == "test"
        assert evidence["buildObservation"]["status"] == status
        assert evidence["buildLog"] == "SIMULATED BUILD - NOT REAL"


def test_capability_profile_is_snapshotted_and_deadline_cannot_exceed_limit(tmp_path):
    service, _ = make_service(tmp_path)
    local_profile = tmp_path / "profile.json"
    local_profile.write_bytes((FIXTURE / "profile.json").read_bytes())
    service.profile = local_profile
    with pytest.raises(PortError) as error:
        service.submit(command(max_active_seconds=900))
    assert error.value.code == "TASK_BUDGET_INVALID"
    first = service.submit(command())
    local_profile.write_text("invalid changed profile")
    assert service.submit(command()) == first
    final = asyncio.run(service.advance(first.request_id))
    assert final.error_code == "TOOLCHAIN_NOT_CONFIGURED"


def test_symlinked_control_paths_are_rejected(tmp_path):
    root = tmp_path / "tasks"
    root.mkdir()
    (root / "requests").symlink_to(tmp_path, target_is_directory=True)
    with pytest.raises(PortError) as error:
        make_service(tmp_path)
    assert error.value.code == "UNSAFE_PATH"


def test_factory_errors_are_sanitized_and_never_retried(tmp_path):
    def broken():
        raise RuntimeError("very secret credential")

    service, _ = make_service(tmp_path, factory=broken)
    first = service.submit(command())
    final = asyncio.run(service.advance(first.request_id))
    assert final.state == "FAILED" and final.error_code == "TASK_INTERNAL_ERROR"
    assert final.model_calls_reserved == 0
    assert b"very secret credential" not in (service.root / "tasks.sqlite3").read_bytes()


def test_fake_pass_cannot_complete_without_real_build_evidence(tmp_path, monkeypatch):
    async def fake(*args, **kwargs):
        return FlowResult(status="PASS", build_status="PASS")

    monkeypatch.setattr("opencard.orchestration.service.run_model_flow", fake)
    service, _ = make_service(tmp_path)
    first = service.submit(command())
    final = asyncio.run(service.advance(first.request_id))
    assert final.state == "FAILED" and all(c.status == "NOT_RUN" for c in final.checks)


@pytest.mark.parametrize(
    "changes",
    [
        {"description": " "},
        {"sizes": ["4x4"]},
        {"max_model_calls": True},
        {"max_model_calls": 0},
        {"delivery_level": "preview_verified"},
    ],
)
def test_unsupported_submit_commands_are_rejected(changes):
    with pytest.raises(ValidationError):
        SubmitCommand.model_validate(
            {"description": "学习卡片", "idempotency_key": "key", **changes}
        )


def test_unknown_request_and_path_traversal_are_not_found(tmp_path):
    service, _ = make_service(tmp_path)
    for value in ("../private", "req_" + "f" * 32):
        with pytest.raises(PortError) as error:
            service.get(value)
        assert error.value.code == "TASK_NOT_FOUND"


def display_targets(width=132.0, **changes):
    from opencard.contracts.display import DisplayTargets, TargetDisplayProfile

    values = dict(
        profile_id="minimum",
        revision=1,
        runtime_os="OpenHarmony",
        api_version=20,
        host="Previewer",
        size="2x2",
        width_vp=width,
        height_vp=132.0,
        provenance="sdk_previewer",
        evidence="docs/preview-report.md",
    )
    values.update(changes)
    return DisplayTargets(
        sizes=("2x2",),
        profiles=(TargetDisplayProfile(**values),),
        data_case_ids=("normal",),
    )


def test_display_targets_persist_and_reach_both_roles(tmp_path):
    service, calls = make_service(tmp_path)
    targets = display_targets()
    first = service.submit(command(display_targets=targets))
    restored, _ = make_service(tmp_path)
    assert restored.submit(command(display_targets=targets)).request_id == first.request_id
    # Execute using the original mock transport, not a paid provider.
    asyncio.run(service.advance(first.request_id))
    assert len(calls) == 2
    expected = targets.model_dump(mode="json", by_alias=True)
    for call in calls:
        assert json.loads(call["messages"][1]["content"])["displayTargets"] == expected
    user_input = json.loads(
        (service.root / "requests" / first.request_id / "flow/user-input.json").read_text()
    )
    assert user_input["displayTargets"] == expected
    with pytest.raises(PortError) as exc:
        restored.submit(command(display_targets=display_targets(width=140.0)))
    assert exc.value.code == "IDEMPOTENCY_CONFLICT"


@pytest.mark.parametrize(
    "changes",
    [
        {"provenance": "synthetic"},
        {"runtime_os": "HarmonyOS"},
        {"api_version": 23},
    ],
)
def test_unsupported_display_rejected_before_task_or_calls(tmp_path, changes):
    service, calls = make_service(tmp_path)
    with pytest.raises(PortError) as exc:
        service.submit(command(display_targets=display_targets(**changes)))
    assert exc.value.code == "UNSUPPORTED_DISPLAY_TARGET"
    assert not calls
    with service._db() as db:
        assert db.execute("SELECT COUNT(*) FROM tasks").fetchone()[0] == 0


def test_legacy_idempotency_body_has_no_new_null_field(tmp_path):
    service, _ = make_service(tmp_path)
    first = service.submit(command())
    with service._db() as db:
        body = db.execute(
            "SELECT body FROM tasks WHERE request_id=?", (first.request_id,)
        ).fetchone()[0]
    assert "displayTargets" not in json.loads(body)
    assert service.submit(SubmitCommand.model_validate_json(body)).request_id == first.request_id


@pytest.mark.parametrize("valid", [True, False])
def test_cli_display_target_input(tmp_path, valid):
    path = tmp_path / "targets.json"
    raw = display_targets().model_dump_json(by_alias=True)
    if not valid:
        raw = raw.replace("{", '{"sizes":["2x2"],', 1)  # Duplicate key is rejected.
    path.write_text(raw)
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "opencard.orchestration.cli",
            "--root",
            str(tmp_path / "tasks"),
            "--profile",
            str(FIXTURE / "profile.json"),
            "--template",
            str(ROOT / "examples/baseline-card"),
            "--template-manifest",
            str(ROOT / "schemas/examples/v0.1/source-manifest.json"),
            "submit",
            "--description",
            "学习卡片",
            "--idempotency-key",
            "cli",
            "--display-targets",
            str(path),
        ],
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert result.returncode == (0 if valid else 2)
    output = json.loads(result.stdout)
    if valid:
        assert output["state"] == "RECEIVED" and output["modelCallsReserved"] == 0
    else:
        assert "error" in output


def test_declared_small_target_stops_oversized_text_before_generation(tmp_path):
    card, layout = candidate("card-spec"), candidate("layout-spec")
    card["payload"]["data"]["sample"]["task"] = "需要完整保留的重要任务说明" * 20
    service, calls = make_service(tmp_path, [card, layout])
    first = service.submit(command(display_targets=display_targets()))
    final = asyncio.run(service.advance(first.request_id))
    assert final.state == "WAITING_INPUT"
    assert final.error_code == "TEXT_LAYOUT_NEEDS_CLARIFICATION"
    assert len(calls) == 2 and final.model_calls_reserved == 2
    assert final.pending_questions[0].question_id == "text_capacity"
    assert "132×132 vp" in final.pending_questions[0].reason
    assert "最多允许 4 行" in final.pending_questions[0].reason
    flow = service.root / "requests" / first.request_id / "flow"
    assert not (flow / "source").exists() and not (flow / "build").exists()
    assert not any(
        ref.kind in ("hap", "source_manifest", "layout_spec") for ref in final.latest_artifacts
    )
    assert json.loads((flow / "text-capacity.json").read_text())["status"] == "NEEDS_INPUT"
    restarted, _ = make_service(tmp_path)
    assert restarted.get(first.request_id).pending_questions == final.pending_questions
    assert asyncio.run(service.advance(first.request_id)).state == "WAITING_INPUT"
    assert len(calls) == 2


def test_declared_target_applies_feasible_repair_with_audit(tmp_path):
    card, layout = candidate("card-spec"), candidate("layout-spec")
    card["payload"]["data"]["sample"]["task"] = "学习数据库事务并完成实验测试与记录"
    service, calls = make_service(tmp_path, [card, layout])
    first = service.submit(command(display_targets=display_targets()))
    final = asyncio.run(service.advance(first.request_id))
    assert len(calls) == 2
    flow = service.root / "requests" / first.request_id / "flow"
    audit = json.loads((flow / "text-capacity.json").read_text())
    assert audit["status"] == "WITHIN_ESTIMATE" and audit["visualVerified"] is False
    assert (flow / "source").is_dir()
    original = json.loads((flow / "layout-agent-candidate.json").read_text())
    applied = json.loads((flow / "layout-spec.json").read_text())
    assert applied["revision"] == original["revision"] + 1
    assert applied["cardSpecRef"] == original["cardSpecRef"]
    assert final.state != "COMPLETED"  # No SDK configured in this offline test.


def test_2x2_wraps_whole_characters_using_compact_padding(tmp_path):
    card, layout = candidate("card-spec"), candidate("layout-spec")
    text = "完成软件工程课程项目需求分析模块设计数据库实现集成测试及提交"
    card["payload"]["data"]["sample"]["task"] = text
    layout["payload"]["variants"][0]["padding"] = "md"
    service, calls = make_service(tmp_path, [card, layout])
    first = service.submit(command(display_targets=display_targets()))
    final = asyncio.run(service.advance(first.request_id))
    assert len(calls) == 2 and final.state == "BLOCKED_ENVIRONMENT"
    flow = service.root / "requests" / first.request_id / "flow"
    applied = json.loads((flow / "layout-spec.json").read_text())["variants"][0]
    assert applied["padding"] == applied["root"]["gap"] == "sm"
    task = next(n for n in applied["root"]["children"] if n.get("informationId") == "task")
    assert task["maxLines"] == 4 and task["overflow"] == "wrap"
    source = (flow / "source/entry/src/main/ets/widget/pages/WidgetCard.ets").read_text()
    assert json.dumps(text) in source


def test_unknown_capacity_structure_requests_review_instead_of_false_fit(tmp_path):
    layout = candidate("layout-spec")
    previous = layout["payload"]["variants"][0]["root"]
    layout["payload"]["variants"][0]["root"] = {
        "id": "outer",
        "type": "column",
        "gap": "sm",
        "children": [previous],
    }
    service, calls = make_service(tmp_path, [candidate("card-spec"), layout])
    first = service.submit(command(display_targets=display_targets()))
    final = asyncio.run(service.advance(first.request_id))
    assert final.state == "WAITING_INPUT" and final.error_code == "TEXT_LAYOUT_REVIEW_REQUIRED"
    assert len(calls) == 2 and "人工核验" in final.pending_questions[0].reason


def capacity_waiting(tmp_path):
    card = candidate("card-spec")
    card["payload"]["data"]["sample"]["task"] = "需要完整保留的重要任务说明" * 20
    service, calls = make_service(tmp_path, [card, candidate("layout-spec")])
    first = service.submit(command(display_targets=display_targets(), max_active_seconds=240))
    waiting = asyncio.run(service.advance(first.request_id))
    assert waiting.error_code == "TEXT_LAYOUT_NEEDS_CLARIFICATION"
    return service, calls, waiting


def test_capacity_retry_preserves_constraints_and_parent_without_execution(tmp_path):
    service, calls, parent = capacity_waiting(tmp_path)
    history = service.history(parent.request_id)
    refs = service.publications.list_refs(service._context(parent))
    for ref in refs:
        service.read_artifact(parent.request_id, ref.artifact_id, ref.revision)
    service.profile = tmp_path / "unavailable-profile.json"  # Use the stored snapshot.
    child = service.retry_capacity(
        parent.request_id,
        description="本周学习：完成数据库实验，周五20:00截止",
        idempotency_key="short",
    )
    assert child.request_id != parent.request_id and child.task_id != parent.task_id
    assert child.retry_of_request_id == parent.request_id and child.input_revision == 1
    assert child.state == "RECEIVED" and child.model_calls_reserved == 0
    assert child.max_model_calls == parent.max_model_calls
    assert not child.latest_artifacts and not child.pending_questions
    assert all(check.status == "NOT_RUN" for check in child.checks)
    assert not (service.root / "requests" / child.request_id).exists()
    assert service.get(parent.request_id) == parent and len(calls) == 2
    assert service.history(parent.request_id) == history
    with service._db() as db:
        rows = db.execute("SELECT body,profile FROM tasks ORDER BY rowid").fetchall()
    original, revised = (SubmitCommand.model_validate_json(row[0]) for row in rows)
    assert revised.display_targets == original.display_targets
    assert revised.sizes == original.sizes and revised.delivery_level == original.delivery_level
    assert revised.max_active_seconds == original.max_active_seconds == 240
    assert rows[0][1] == rows[1][1]
    restarted, child_calls = make_service(tmp_path)
    assert restarted.get(child.request_id) == child
    final = asyncio.run(restarted.advance(child.request_id))
    assert len(child_calls) == 2 and final.model_calls_reserved == 2
    assert final.state == "BLOCKED_ENVIRONMENT"  # Still requires a real SDK build.
    assert final.retry_of_request_id == parent.request_id
    assert restarted.get(parent.request_id) == parent
    for ref in refs:
        restarted.read_artifact(parent.request_id, ref.artifact_id, ref.revision)


def test_capacity_retry_idempotency_is_atomic_and_origin_scoped(tmp_path):
    service, calls, parent = capacity_waiting(tmp_path)
    args = {"description": "完成实验，周五截止", "idempotency_key": "concise"}
    with ThreadPoolExecutor(max_workers=4) as pool:
        children = list(
            pool.map(lambda _: service.retry_capacity(parent.request_id, **args), range(8))
        )
    child = children[0]
    assert len({v.request_id for v in children}) == 1
    assert len(service.history(child.request_id)) == 1 and len(calls) == 2
    with pytest.raises(PortError) as error:
        service.retry_capacity(parent.request_id, **(args | {"description": "另一段精简描述"}))
    assert error.value.code == "IDEMPOTENCY_CONFLICT"
    with service._db() as db:
        raw = db.execute(
            "SELECT body FROM tasks WHERE request_id=?", (child.request_id,)
        ).fetchone()[0]
    with pytest.raises(PortError) as error:
        service.submit(SubmitCommand.model_validate_json(raw))
    assert error.value.code == "IDEMPOTENCY_CONFLICT"  # Same body, different origin.


@pytest.mark.parametrize("description", ["", "  ", "x" * 8001])
def test_capacity_retry_rejects_invalid_description_without_new_task(tmp_path, description):
    service, calls, parent = capacity_waiting(tmp_path)
    with pytest.raises(ValidationError):
        service.retry_capacity(
            parent.request_id, description=description, idempotency_key="invalid"
        )
    with service._db() as db:
        assert db.execute("SELECT COUNT(*) FROM tasks").fetchone()[0] == 1
    assert len(calls) == 2


def test_capacity_retry_rejects_unchanged_and_reused_parent_key(tmp_path):
    service, _, parent = capacity_waiting(tmp_path)
    with pytest.raises(PortError) as error:
        service.retry_capacity(
            parent.request_id, description=" " + command().description + " ", idempotency_key="new"
        )
    assert error.value.code == "CAPACITY_INPUT_UNCHANGED"
    with pytest.raises(PortError) as error:
        service.retry_capacity(parent.request_id, description="精简任务", idempotency_key="demo")
    assert error.value.code == "IDEMPOTENCY_CONFLICT"


@pytest.mark.parametrize(
    "state,code",
    [
        ("RECEIVED", None),
        ("COMPLETED", None),
        ("CANCELLED", None),
        ("WAITING_INPUT", None),
        ("WAITING_INPUT", "TEXT_LAYOUT_REVIEW_REQUIRED"),
    ],
)
def test_capacity_retry_is_not_generic_resume(tmp_path, state, code):
    service, calls = make_service(tmp_path)
    parent = service.submit(command(display_targets=display_targets()))
    with service._db() as db:
        parent.state, parent.error_code = state, code
        service._save(db, parent)
    with pytest.raises(PortError) as error:
        service.retry_capacity(parent.request_id, description="精简任务", idempotency_key="new")
    assert error.value.code == "CAPACITY_RETRY_NOT_ALLOWED" and not calls


def test_capacity_retry_cli_is_side_effect_free_without_credentials(tmp_path, monkeypatch):
    service, calls, parent = capacity_waiting(tmp_path)
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    args = [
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
        "retry-capacity",
        parent.request_id,
        "--description",
        "完成实验，周五截止",
        "--idempotency-key",
        "cli-concise",
    ]
    result = subprocess.run(args, capture_output=True, text=True, timeout=15)
    assert result.returncode == 0
    child = json.loads(result.stdout)
    assert child["state"] == "RECEIVED" and child["retryOfRequestId"] == parent.request_id
    assert child["modelCallsReserved"] == 0 and len(calls) == 2
    again = subprocess.run(args, capture_output=True, text=True, timeout=15)
    assert again.returncode == 0 and json.loads(again.stdout) == child
    assert service.get(parent.request_id) == parent


def test_capacity_retry_still_stops_if_new_candidate_exceeds_capacity(tmp_path):
    service, _, parent = capacity_waiting(tmp_path)
    child = service.retry_capacity(
        parent.request_id, description="保留全部细节，请再试一次", idempotency_key="still-long"
    )
    card = candidate("card-spec")
    card["payload"]["data"]["sample"]["task"] = "需要完整保留的重要任务说明" * 20
    restarted, calls = make_service(tmp_path, [card, candidate("layout-spec")])
    final = asyncio.run(restarted.advance(child.request_id))
    assert final.state == "WAITING_INPUT"
    assert final.error_code == "TEXT_LAYOUT_NEEDS_CLARIFICATION"
    assert len(calls) == 2 and final.model_calls_reserved == 2
    assert not any(ref.kind in ("hap", "source_manifest") for ref in final.latest_artifacts)
    assert restarted.get(parent.request_id) == parent
    assert asyncio.run(restarted.advance(child.request_id)) == final
    assert len(calls) == 2


def test_legacy_view_without_retry_origin_remains_readable_and_idempotent(tmp_path):
    service, calls = make_service(tmp_path)
    first = service.submit(command())
    with service._db() as db:
        raw = json.loads(first.model_dump_json())
        raw.pop("retry_of_request_id")
        db.execute(
            "UPDATE tasks SET view=? WHERE request_id=?", (json.dumps(raw), first.request_id)
        )
    restarted, _ = make_service(tmp_path)
    assert restarted.get(first.request_id).retry_of_request_id is None
    assert restarted.submit(command()).request_id == first.request_id
    assert len(restarted.history(first.request_id)) == 1 and not calls
