"""Synthetic evidence tests only; no real renderer/build/model certification."""

import hashlib
import json
import shutil
import struct
import sys
import zlib
from pathlib import Path

import pytest

from opencard.contracts import serialize_contract
from opencard.contracts.adaptation import AdaptationCase
from opencard.contracts.display import DisplayTargets
from opencard.contracts.internal import PortError
from opencard.contracts.preview_link import PreviewSelection
from opencard.contracts.tasks import SubmitCommand
from opencard.generation import generate_project
from opencard.orchestration.cli import main
from opencard.orchestration.manual_preview import ManualReview, register_manual_preview
from opencard.orchestration.publication import RequestArtifacts
from opencard.orchestration.service import LocalTaskService

ROOT = Path(__file__).resolve().parents[3]
FIXTURE = ROOT / "backend/tests/fixtures/smoke_static_2x2"


def png(color):
    def chunk(kind, data):
        return (
            struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
        )

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(bytes([0, color, 255, 255])))
        + chunk(b"IEND", b"")
    )


def setup(tmp_path, count=1, mutation=None):
    def no_model():
        raise AssertionError("No model calls allowed")

    service = LocalTaskService(
        tmp_path / "tasks",
        profile=FIXTURE / "profile.json",
        template=ROOT / "examples/baseline-card",
        template_manifest=ROOT / "schemas/examples/v0.1/source-manifest.json",
        client_factory=no_model,
    )
    targets = DisplayTargets.model_validate_json(
        (ROOT / "backend/examples/display-targets-2x2.json").read_bytes()
    )
    targets = targets.model_copy(
        update={
            "profiles": targets.profiles
            + (
                targets.profiles[0].model_copy(
                    update={"profile_id": "fixture-default", "width_vp": 140.0, "height_vp": 140.0}
                ),
            )
        }
    )
    first = service.submit(
        SubmitCommand(description="本周学习", idempotency_key="task", display_targets=targets)
    )
    flow = service.root / "requests" / first.request_id / "flow"
    snapshot = generate_project(
        FIXTURE / "card-spec.json",
        FIXTURE / "layout-spec.json",
        ROOT / "examples/baseline-card",
        ROOT / "schemas/examples/v0.1/source-manifest.json",
        flow / "source",
    )
    raw = (FIXTURE / "card-spec.json").read_bytes()
    service._publish(first, flow, "card_spec", raw)
    service._publish(first, flow, "source_manifest", serialize_contract(snapshot.manifest))
    # Fixture completion only; real service completion still requires SDK evidence.
    with service._db() as db:
        first.state = "COMPLETED"
        service._save(db, first)
    source = RequestArtifacts(tmp_path / "evidence")
    ctx = source.context("task_evidence", "req_evidence")
    criteria = source.publish(ctx, "raw_log", b"Fixture-only review criteria, not actual rendering")
    refs = []
    for i, target in enumerate(targets.profiles[:count]):
        if mutation == "target":
            target = target.model_copy(update={"width_vp": target.width_vp + 1})
        input_bytes = b"other input" if mutation == "input" else raw
        candidate = snapshot
        if mutation == "source":
            from opencard.contracts.internal import WorkspaceSnapshot

            folder = tmp_path / "other-source"
            shutil.copytree(snapshot.path, folder)
            ui = "entry/src/main/ets/widget/pages/WidgetCard.ets"
            (folder / ui).write_text((folder / ui).read_text() + "// different source\n")
            files = [
                f.model_copy(
                    update={
                        "sha256": hashlib.sha256((folder / ui).read_bytes()).hexdigest(),
                        "bytes": (folder / ui).stat().st_size,
                    }
                )
                if f.path == ui
                else f
                for f in snapshot.manifest.files
            ]
            candidate = WorkspaceSnapshot(
                folder, snapshot.manifest.model_copy(update={"files": files})
            )
        case = AdaptationCase(
            case_id=f"normal-{i}",
            target=target,
            data_case_id="normal",
            source_sha256=hashlib.sha256(serialize_contract(candidate.manifest)).hexdigest(),
            input_sha256=hashlib.sha256(input_bytes).hexdigest(),
        )
        _, record = register_manual_preview(
            source,
            ctx,
            case,
            candidate,
            input_bytes,
            png(i),
            ManualReview(
                renderer="fixture-only",
                reviewer="test-only",
                captured_at="2026-11-16T12:00:00+08:00",
                visual_status="PASS",
                note="Synthetic test attestation, not actual rendering",
            ),
        )
        refs.append(record)
    selection = PreviewSelection(
        evidence_task_id=ctx.task_id,
        evidence_request_id=ctx.request_id,
        criteria_ref=criteria,
        observations=refs,
    )
    return service, first.request_id, source, ctx, selection


def test_partial_attachment_keeps_full_plan_and_survives_external_store_removal(tmp_path):
    service, request, source, _, selection = setup(tmp_path)
    original = service.get(request)
    history = service.history(request)
    archive = service.read_artifact(request, "source_archive")
    ref = service.attach_preview(request, source.root, selection)
    view = service.get(request)
    assert view.preview_reports == [ref] and view.state == original.state == "COMPLETED"
    assert (
        view.checks == original.checks
        and view.model_calls_reserved == original.model_calls_reserved == 0
    )
    assert (
        service.history(request) == history
    )  # This is evidence attachment, not a lifecycle transition.
    report = service.preview_reports(request)[0]
    assert (
        report.summary.planned == 2 and report.summary.passed == 1 and report.summary.not_run == 1
    )
    assert report.summary.status == "NOT_RUN"
    assert service.read_artifact(request, "source_archive") == archive
    events = service.events(request, limit=1000)
    assert service.attach_preview(request, source.root, selection) == ref
    assert service.events(request, limit=1000) == events
    shutil.rmtree(source.root)  # Isolated test fixture only.
    assert service.preview_reports(request) == [report]
    assert (
        json.loads(service.read_artifact(request, "raw_log", ref.revision))["summary"]["notRun"]
        == 1
    )


def test_full_attachment_does_not_upgrade_runtime_or_legacy_preview_checks(tmp_path):
    service, request, source, _, selection = setup(tmp_path, count=2)
    original = service.get(request)
    service.attach_preview(request, source.root, selection)
    report = service.preview_reports(request)[0]
    assert report.summary.status == "PASS" and report.summary.planned == 2
    assert service.get(request).checks == original.checks


@pytest.mark.parametrize("mutation", ["input", "source", "target"])
def test_wrong_input_source_or_viewport_cannot_be_attached(tmp_path, mutation):
    service, request, source, _, selection = setup(tmp_path, mutation=mutation)
    before = service.get(request)
    with pytest.raises(PortError) as error:
        service.attach_preview(request, source.root, selection)
    assert error.value.code == "PREVIEW_EVIDENCE_INVALID"
    assert service.get(request) == before


def test_duplicate_or_unaccepted_observation_has_no_task_side_effects(tmp_path):
    service, request, source, _, selection = setup(tmp_path)
    before = service.get(request)
    for refs in [
        selection.observations * 2,
        [selection.observations[0].model_copy(update={"sha256": "0" * 64})],
    ]:
        with pytest.raises(PortError):
            service.attach_preview(
                request, source.root, selection.model_copy(update={"observations": refs})
            )
        assert service.get(request) == before


def test_nonexistent_evidence_context_not_created(tmp_path):
    service, request, _, _, selection = setup(tmp_path)
    path = tmp_path / "does-not-exist"
    with pytest.raises(PortError):
        service.attach_preview(request, path, selection)
    assert not path.exists()


def test_incomplete_task_cannot_attach(tmp_path):
    service, request, source, _, selection = setup(tmp_path)
    with service._db() as db:
        view = service._get(db, request)
        view.state = "WAITING_INPUT"
        service._save(db, view)
    with pytest.raises(PortError) as error:
        service.attach_preview(request, source.root, selection)
    assert error.value.code == "PREVIEW_LINK_NOT_ALLOWED"


def test_cli_attach_and_query_without_credentials(tmp_path, monkeypatch, capsys):
    service, request, source, _, selection = setup(tmp_path)
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    path = tmp_path / "selection.json"
    path.write_bytes(serialize_contract(selection))
    base = [
        "opencard-task",
        "--root",
        str(service.root),
        "--profile",
        str(FIXTURE / "profile.json"),
        "--template",
        str(ROOT / "examples/baseline-card"),
        "--template-manifest",
        str(ROOT / "schemas/examples/v0.1/source-manifest.json"),
    ]
    monkeypatch.setattr(
        sys,
        "argv",
        base
        + [
            "attach-preview",
            request,
            "--evidence-root",
            str(source.root),
            "--selection",
            str(path),
        ],
    )
    assert main() == 0
    ref = json.loads(capsys.readouterr().out)
    assert ref["kind"] == "raw_log"
    monkeypatch.setattr(sys, "argv", base + ["preview-reports", request])
    assert main() == 0
    reports = json.loads(capsys.readouterr().out)
    assert len(reports) == 1 and reports[0]["summary"]["notRun"] == 1


@pytest.mark.parametrize(
    "change,expected",
    [({"visual_status": "FAIL"}, "FAIL"), ({"execution_kind": "test"}, "BLOCKED")],
)
def test_fail_or_test_evidence_never_becomes_pass(tmp_path, change, expected):
    from opencard.contracts.adaptation import PreviewObservation

    service, request, source, ctx, selection = setup(tmp_path)
    original = PreviewObservation.model_validate_json(
        source.files.read_verified(ctx, selection.observations[0])
    )
    ref = source.publish(ctx, "raw_log", serialize_contract(original.model_copy(update=change)))
    selection = selection.model_copy(update={"observations": [ref]})
    service.attach_preview(request, source.root, selection)
    assert service.preview_reports(request)[0].summary.status == expected
    assert service.get(request).state == "COMPLETED"


def test_missing_criteria_receipt_and_multidata_scope_are_rejected(tmp_path):
    service, request, source, _, selection = setup(tmp_path)
    before = service.get(request)
    invalid = selection.model_copy(
        update={"criteria_ref": selection.criteria_ref.model_copy(update={"sha256": "0" * 64})}
    )
    with pytest.raises(PortError):
        service.attach_preview(request, source.root, invalid)
    assert service.get(request) == before
    with service._db() as db:
        row = db.execute("SELECT body FROM tasks WHERE request_id=?", (request,)).fetchone()
        body = json.loads(row[0])
        body["displayTargets"]["dataCaseIds"] = ["normal", "long"]
        db.execute("UPDATE tasks SET body=? WHERE request_id=?", (json.dumps(body), request))
    with pytest.raises(PortError):
        service.attach_preview(request, source.root, selection)
    assert service.get(request) == before


def test_legacy_completed_task_without_original_artifacts_is_rejected(tmp_path):
    service, _, source, _, selection = setup(tmp_path)
    targets = DisplayTargets.model_validate_json(
        (ROOT / "backend/examples/display-targets-2x2.json").read_bytes()
    )
    view = service.submit(
        SubmitCommand(
            description="legacy fixture", idempotency_key="legacy", display_targets=targets
        )
    )
    with service._db() as db:
        view.state = "COMPLETED"
        service._save(db, view)
    with pytest.raises(PortError) as error:
        service.attach_preview(view.request_id, source.root, selection)
    assert error.value.code == "PREVIEW_LINK_NOT_ALLOWED"
