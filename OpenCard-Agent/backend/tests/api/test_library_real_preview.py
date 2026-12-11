"""Real attachment/registry integration with synthetic evidence, never SDK certification."""

import hashlib
import importlib.util
import json
import struct
import zlib
from pathlib import Path

import pytest

from opencard.contracts import serialize_contract
from opencard.contracts.adaptation import PreviewObservation
from opencard.contracts.base import ArtifactRef
from opencard.contracts.tasks import TaskCheck
from opencard.library import previews
from opencard.library.service import LibraryService
from opencard.library.types import PNG_LIMIT, LibraryError
from opencard.orchestration.service import LocalTaskService

ROOT = Path(__file__).resolve().parents[3]
SPEC = importlib.util.spec_from_file_location(
    "library_preview_fixture", ROOT / "backend/tests/orchestration/test_preview_link.py"
)
assert SPEC is not None and SPEC.loader is not None
FIXTURES = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(FIXTURES)


def completed_library(tmp_path, *, count=2, index=True, change=None):
    service, request, source, source_ctx, selection = FIXTURES.setup(tmp_path, count=count)
    view = service.get(request)
    pub, ctx = service.publications, service._context(view)
    accepted = pub.list_refs(ctx)
    card = next(ref for ref in accepted if ref.kind == "card_spec")
    manifest = next(ref for ref in accepted if ref.kind == "source_manifest")
    layout = json.loads((FIXTURES.FIXTURE / "layout-spec.json").read_bytes())
    layout["cardSpecRef"] = card.model_dump(mode="json", by_alias=True)
    pub.publish(ctx, "layout_spec", json.dumps(layout).encode())
    hap = pub.publish(ctx, "hap", b"Synthetic fixture only, not an SDK-built HAP")
    report = {
        "runId": "offline-fixture",
        "status": "PASS",
        "compilerExecuted": True,
        "executionKind": "tool",
        "exitCode": 0,
        "sourceManifestSha256": manifest.sha256,
        "toolchainVersions": {},
        "startedAt": "2026-12-10T00:00:00Z",
        "finishedAt": "2026-12-10T00:00:01Z",
        "durationMs": 1000,
        "command": ["synthetic-fixture-only"],
        "logPath": "deleted/build.log",
        "logSha256": "f" * 64,
        "workspace": "deleted",
        "hapPath": "deleted/entry.hap",
        "hapSha256": hap.sha256,
        "issues": [],
    }
    if change:
        report.update(change)
    pub.publish(
        ctx,
        "raw_log",
        json.dumps(
            {
                "schemaVersion": "0.1.0",
                "kind": "execution_evidence",
                "flow": {"status": "PASS", "buildStatus": "PASS"},
                "buildObservation": report,
                "buildLog": "Synthetic fixture, original workspace intentionally unavailable",
            }
        ).encode(),
    )
    with service._db() as db:
        view.checks = [TaskCheck(check_id="build", status="PASS", summary="Fixture only")]
        service._save(db, view)
    library = LibraryService(service, "fixture-owner")
    work = library.index(request) if index else None
    return library, work, source, source_ctx, selection, request


def test_real_late_attachment_discovers_both_viewports_and_keeps_work_identity(tmp_path):
    library, work, source, _, selection, request = completed_library(tmp_path)
    assert work is not None
    assert previews.preview(library, work, "2x2")["kind"] == "NONE"
    before = library.source(work)
    library.tasks.attach_preview(request, source.root, selection)
    data = previews.preview(library, work, "2x2")
    assert data["kind"] == "SDK_CAPTURE" and data["resourceStatus"] == "AVAILABLE"
    assert {(item["widthVp"], item["heightVp"]) for item in data["items"]} == {
        (132.0, 132.0), (140.0, 140.0)
    }
    assert len({item["previewId"] for item in data["items"]}) == 2
    assert {previews.image(library, work, item["previewId"]) for item in data["items"]} == {
        FIXTURES.png(0), FIXTURES.png(1)
    }
    assert library.index(request) == work
    assert library.source(work) == before
    assert library.tasks.get(request).model_calls_reserved == 0


def test_reopened_library_preserves_identity_and_fixed_refs_after_later_publication(tmp_path):
    library, work, _, _, _, request = completed_library(tmp_path)
    assert work is not None
    original = library.source(work)
    pub, ctx = library.tasks.publications, library.context(work)
    card = json.loads(pub.files.read_verified(ctx, work.refs["card_spec"]))
    card["title"] = "Later publication must not replace the saved work"
    pub.publish(ctx, "card_spec", json.dumps(card).encode())
    later = pub.publish(ctx, "source_archive", b"Later source bytes, not the indexed archive")
    assert later != work.refs["source_archive"]
    service = library.tasks
    reopened = LocalTaskService(
        service.root,
        profile=service.profile,
        template=service.template,
        template_manifest=service.template_manifest,
        client_factory=service.client_factory,
    )
    restored = LibraryService(reopened, library.owner)
    assert restored.get(work.work_id) == work
    assert restored.index(request) == work
    assert restored.page()["items"][0]["workId"] == work.work_id
    assert restored.source(restored.get(work.work_id)) == original


def oversized_png():
    # A valid ancillary PNG chunk keeps the fixture accepted by the legacy 8 MiB
    # manual-capture importer while exceeding the library's tighter 5 MiB cap.
    raw = FIXTURES.png(0)
    payload = b"x" * PNG_LIMIT
    kind = b"tEXt"
    chunk = (
        struct.pack(">I", len(payload))
        + kind
        + payload
        + struct.pack(">I", zlib.crc32(kind + payload))
    )
    return raw[:-12] + chunk + raw[-12:]


def test_real_oversized_attachment_is_rejected_before_opening_screenshot(tmp_path, monkeypatch):
    library, work, source, source_ctx, selection, request = completed_library(tmp_path, count=1)
    assert work is not None
    observation = PreviewObservation.model_validate_json(
        source.files.read_verified(source_ctx, selection.observations[0])
    )
    shot = source.publish(source_ctx, "screenshot", oversized_png())
    observed = source.publish(
        source_ctx,
        "raw_log",
        serialize_contract(observation.model_copy(update={"screenshot": shot})),
    )
    attachment_ref = library.tasks.attach_preview(
        request, source.root, selection.model_copy(update={"observations": [observed]})
    )
    pub, ctx = library.tasks.publications, library.context(work)
    attachment = json.loads(pub.files.read_verified(ctx, attachment_ref))
    local_observed = attachment["observations"][0]
    local_record = json.loads(
        pub.files.read_verified(ctx, ArtifactRef.model_validate(local_observed))
    )
    local_shot = local_record["screenshot"]
    preview_id = "pv_" + hashlib.sha256(
        (attachment_ref.sha256 + local_observed["sha256"] + local_shot["sha256"]).encode()
    ).hexdigest()
    target = pub.files._request_root(ctx) / local_shot["path"]
    original_open = Path.open
    opened = []

    def observe_open(path, *args, **kwargs):
        if path == target:
            opened.append(path)
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", observe_open)
    data = previews.preview(library, work, "2x2")
    assert data == {"kind": "NONE", "size": "2x2", "resourceStatus": "UNAVAILABLE"}
    assert opened == [], "The PNG cap must be checked before opening the oversized payload"
    with pytest.raises(LibraryError) as error:
        previews.image(library, work, preview_id)
    assert error.value.status == 413
    assert opened == []


def test_damaged_later_attachment_does_not_block_an_existing_valid_capture(tmp_path):
    library, work, source, source_ctx, selection, request = completed_library(tmp_path, count=1)
    assert work is not None
    library.tasks.attach_preview(request, source.root, selection)
    valid = previews.preview(library, work, "2x2")["items"][0]["previewId"]
    observation = PreviewObservation.model_validate_json(
        source.files.read_verified(source_ctx, selection.observations[0])
    )
    shot = source.publish(source_ctx, "screenshot", oversized_png())
    observed = source.publish(
        source_ctx,
        "raw_log",
        serialize_contract(observation.model_copy(update={"screenshot": shot})),
    )
    library.tasks.attach_preview(
        request, source.root, selection.model_copy(update={"observations": [observed]})
    )
    data = previews.preview(library, work, "2x2")
    assert data["kind"] == "SDK_CAPTURE" and data["resourceStatus"] == "PARTIAL"
    assert previews.image(library, work, valid) == FIXTURES.png(0)


@pytest.mark.parametrize(
    "change",
    [
        {"compilerExecuted": False},
        {"exitCode": 1},
        {"status": "FAIL"},
        {"executionKind": "test"},
        {"sourceManifestSha256": "0" * 64},
        {"hapSha256": "0" * 64},
    ],
)
def test_delivery_gate_rejects_invalid_execution_evidence(tmp_path, change):
    library, _, _, _, _, request = completed_library(tmp_path, count=1, index=False, change=change)
    with pytest.raises(LibraryError, match="BUILD_EVIDENCE_INVALID"):
        library.index(request)
    assert library.tasks.get(request).state == "COMPLETED"
    assert library.tasks.get(request).model_calls_reserved == 0
