import hashlib
import json
import struct
import zlib
from pathlib import Path

import pytest

from opencard.contracts import serialize_contract
from opencard.contracts.adaptation import AdaptationCase, PreviewObservation
from opencard.contracts.display import TargetDisplayProfile
from opencard.generation import generate_project
from opencard.orchestration.manual_preview import (
    ManualReview,
    register_manual_preview,
    validate_png,
)
from opencard.orchestration.publication import RequestArtifacts
from opencard.validation.adaptation import summarize_adaptation

ROOT = Path(__file__).resolve().parents[3]
FIXTURE = ROOT / "backend/tests/fixtures/smoke_static_2x2"


def png():
    def chunk(kind, data):
        return (
            struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
        )

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(b"\x00\xff\xff\xff"))
        + chunk(b"IEND", b"")
    )


def setup(tmp_path):
    snapshot = generate_project(
        FIXTURE / "card-spec.json",
        FIXTURE / "layout-spec.json",
        ROOT / "examples/baseline-card",
        ROOT / "schemas/examples/v0.1/source-manifest.json",
        tmp_path / "source",
    )
    raw = (FIXTURE / "card-spec.json").read_bytes()
    case = AdaptationCase(
        case_id="normal-min",
        data_case_id="normal",
        target=TargetDisplayProfile(
            profile_id="minimum",
            revision=1,
            runtime_os="OpenHarmony",
            api_version=20,
            host="Previewer",
            size="2x2",
            width_vp=132.0,
            height_vp=132.0,
            provenance="sdk_previewer",
            evidence="test-only profile",
        ),
        source_sha256=hashlib.sha256(serialize_contract(snapshot.manifest)).hexdigest(),
        input_sha256=hashlib.sha256(raw).hexdigest(),
    )
    review = ManualReview(
        renderer="fixture-only",
        reviewer="test-reviewer",
        captured_at="2026-11-16T12:00:00+08:00",
        note="Fixture not real rendering",
    )
    pub = RequestArtifacts(tmp_path / "artifacts")
    ctx = pub.context("task_test", "req_test")
    return snapshot, raw, case, review, pub, ctx


def test_registered_capture_has_atomic_receipts_and_no_visual_pass(tmp_path):
    snapshot, raw, case, review, pub, ctx = setup(tmp_path)
    image, record = register_manual_preview(pub, ctx, case, snapshot, raw, png(), review)
    refs = pub.list_refs(ctx)
    assert image in refs and record in refs and len(refs) == 4
    assert pub.files.read_verified(ctx, image) == png()
    observation = PreviewObservation.model_validate_json(pub.files.read_verified(ctx, record))
    result = summarize_adaptation(
        [case], [observation], lambda ref: pub.files.read_verified(ctx, ref)
    )
    assert result.status == "NOT_RUN" and result.passed == 0
    assert register_manual_preview(pub, ctx, case, snapshot, raw, png(), review) == (image, record)
    assert len(pub.list_refs(ctx)) == 4
    assert json.loads(pub.files.read_verified(ctx, record))["executionKind"] == "manual"


@pytest.mark.parametrize("change", ["source", "input", "png", "synthetic"])
def test_invalid_capture_leaves_no_accepted_evidence(tmp_path, change):
    snapshot, raw, case, review, pub, ctx = setup(tmp_path)
    image = png()
    if change == "source":
        case = case.model_copy(update={"source_sha256": "0" * 64})
    elif change == "input":
        raw = b"different input"
    elif change == "png":
        image = b"\x89PNG\r\n\x1a\ntruncated"
    else:
        case = case.model_copy(
            update={"target": case.target.model_copy(update={"provenance": "synthetic"})}
        )
    with pytest.raises(ValueError):
        register_manual_preview(pub, ctx, case, snapshot, raw, image, review)
    assert pub.list_refs(ctx) == []


@pytest.mark.parametrize("content", [b"", png()[:-1], png() + b"extra", b"\x89PNG\r\n\x1a\n"])
def test_truncated_or_trailing_png_rejected(content):
    with pytest.raises(ValueError):
        validate_png(content)


@pytest.mark.parametrize("valid", [True, False])
def test_capture_cli(tmp_path, valid):
    import subprocess
    import sys

    snapshot, raw, case, review, pub, ctx = setup(tmp_path)
    if not valid:
        case = case.model_copy(update={"input_sha256": "0" * 64})
    files = {
        "case": case.model_dump_json(by_alias=True).encode(),
        "review": review.model_dump_json(by_alias=True).encode(),
        "manifest": serialize_contract(snapshot.manifest),
        "input": raw,
        "screenshot": png(),
    }
    args = []
    for name, content in files.items():
        path = tmp_path / (name + ".data")
        path.write_bytes(content)
        args += ["--" + name, str(path)]
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "opencard.orchestration.preview_cli",
            "--root",
            str(pub.root),
            "--task-id",
            ctx.task_id,
            "--request-id",
            ctx.request_id,
            "--source",
            str(snapshot.path),
            *args,
        ],
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert result.returncode == (0 if valid else 2)
    output = json.loads(result.stdout)
    if valid:
        assert output["screenshot"]["kind"] == "screenshot"
        assert output["observation"]["kind"] == "raw_log"
        assert len(pub.list_refs(ctx)) == 4
    else:
        assert "error" in output and not pub.list_refs(ctx)


def test_registered_report_rechecks_receipts_and_counts_rendering(tmp_path):
    from opencard.orchestration.adaptation_report import report_registered_cases

    snapshot, raw, case, review, pub, ctx = setup(tmp_path)
    _, record = register_manual_preview(pub, ctx, case, snapshot, raw, png(), review)
    report = report_registered_cases(pub, ctx, [case], [record])
    assert report.rendered == 1 and report.passed == 0 and report.status == "NOT_RUN"
    wrong_request = pub.context("task_test", "req_other")
    with pytest.raises(ValueError, match="receipt"):
        report_registered_cases(pub, wrong_request, [case], [record])


def test_report_rejects_unaccepted_records(tmp_path):
    from opencard.contracts.internal import ArtifactDraft
    from opencard.orchestration.adaptation_report import report_registered_cases

    _, _, case, _, pub, ctx = setup(tmp_path)
    item = PreviewObservation(
        case=case,
        execution_kind="manual",
        renderer="test",
        reviewer="test",
        recorded_at="2026-11-16T12:00:00+08:00",
        render_status="NOT_RUN",
        visual_status="NOT_RUN",
        note="No capture performed",
    )
    ref = pub.files.put_proposed(
        ctx, ArtifactDraft("raw_log", "0.1.0", serialize_contract(item), "application/json")
    ).ref
    with pytest.raises(ValueError, match="receipt"):
        report_registered_cases(pub, ctx, [case], [ref])


def test_report_cli_empty_evidence_remains_not_run(tmp_path):
    import subprocess
    import sys

    _, _, case, _, pub, ctx = setup(tmp_path)
    matrix, refs = tmp_path / "matrix.json", tmp_path / "refs.json"
    matrix.write_text(json.dumps({"cases": [case.model_dump(mode="json", by_alias=True)]}))
    refs.write_text("[]")
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "opencard.orchestration.report_cli",
            "--root",
            str(pub.root),
            "--task-id",
            ctx.task_id,
            "--request-id",
            ctx.request_id,
            "--matrix",
            str(matrix),
            "--observations",
            str(refs),
        ],
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert result.returncode == 2
    value = json.loads(result.stdout)
    assert value["status"] == "NOT_RUN" and value["rendered"] == 0 and value["notRun"] == 1


def test_report_rejects_source_or_input_without_matching_receipt(tmp_path):
    from opencard.orchestration.adaptation_report import report_registered_cases

    snapshot, raw, case, review, pub, ctx = setup(tmp_path)
    _, record = register_manual_preview(pub, ctx, case, snapshot, raw, png(), review)
    original = PreviewObservation.model_validate_json(pub.files.read_verified(ctx, record))
    forged = original.model_copy(
        update={"case": case.model_copy(update={"input_sha256": "f" * 64})}
    )
    forged_ref = pub.publish(ctx, "raw_log", serialize_contract(forged))
    with pytest.raises(ValueError, match="source/input"):
        report_registered_cases(pub, ctx, [forged.case], [forged_ref])
