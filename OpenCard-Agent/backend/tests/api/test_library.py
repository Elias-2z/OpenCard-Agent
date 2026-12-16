"""Offline library boundaries. Fabricated build payloads test gates, never certify SDK builds."""

import hashlib
import io
import json
import sqlite3
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from opencard.api.app import create_app
from opencard.api.gateway import UserTaskGateway
from opencard.auth import AuthService
from opencard.auth.types import Credentials
from opencard.contracts.tasks import TaskCheck
from opencard.library.types import LibraryError

ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture
def system(tmp_path):
    auth = AuthService(tmp_path / "auth.sqlite3")

    def forbidden():
        pytest.fail("Library must never call a model")

    gateway = UserTaskGateway(tmp_path, ROOT, forbidden, enabled=True)
    auth.register(Credentials(username="alice", password="correct horse battery staple"), "local")
    reply = auth.login(
        Credentials(username="alice", password="correct horse battery staple"), "local"
    )
    user = auth.authenticate(reply["accessToken"])
    library = gateway.library(user)
    with TestClient(create_app(auth, gateway)) as client:
        yield (
            client,
            gateway,
            library,
            user,
            {"Authorization": "Bearer " + reply["accessToken"]},
            auth,
        )


def seed(
    system,
    *,
    key="fixture",
    title="Offline title",
    description="  原始需求 %_  ",
    proof="tool",
    reading=False,
    card_payload=None,
    layout_payload=None,
    revision=None,
):
    _, gateway, library, user, _, _ = system
    if revision is None:
        view, _ = gateway.submit(user, description, key)
    else:
        view = library.tasks.get(revision)
    tasks, pub = library.tasks, library.tasks.publications
    ctx = tasks._context(view)
    card = json.loads((ROOT / "schemas/examples/v0.1/card-spec.json").read_bytes())
    card["title"] = title
    if card_payload is not None:
        card.update(card_payload)
    if reading:
        card["data"]["fields"] = [
            {"id": "completed", "label": "书名", "type": "string", "nullable": False},
            {"id": "target", "label": "阅读进度", "type": "string", "nullable": False},
        ]
        card["data"]["sample"] = {"completed": "《离线书名》", "target": "80/200页"}
    card_ref = pub.publish(ctx, "card_spec", json.dumps(card).encode())
    layout = json.loads((ROOT / "schemas/examples/v0.1/layout-spec.json").read_bytes())
    if layout_payload is not None:
        layout.update(layout_payload)
    layout["cardSpecRef"] = card_ref.model_dump(mode="json", by_alias=True)
    pub.publish(ctx, "layout_spec", json.dumps(layout).encode())
    payload = b"Offline source fixture, not an SDK build"
    manifest = json.loads((ROOT / "schemas/examples/v0.1/source-manifest.json").read_bytes())
    manifest["cardId"] = card["cardId"]
    manifest["files"] = [
        {
            "path": "entry/source.ets",
            "sha256": hashlib.sha256(payload).hexdigest(),
            "bytes": len(payload),
            "owner": "generator",
        }
    ]
    manifest_ref = pub.publish(ctx, "source_manifest", json.dumps(manifest).encode())
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as zip_file:
        zip_file.writestr("entry/source.ets", payload)
    source = pub.publish(ctx, "source_archive", archive.getvalue())
    hap = pub.publish(ctx, "hap", b"Offline HAP stand-in, not a package")
    report = {
        "runId": "fixture",
        "status": "PASS",
        "compilerExecuted": True,
        "executionKind": proof,
        "exitCode": 0,
        "sourceManifestSha256": manifest_ref.sha256,
        "toolchainVersions": {},
        "startedAt": "2026-12-10T00:00:00Z",
        "finishedAt": "2026-12-10T00:00:01Z",
        "durationMs": 1000,
        "command": ["fixture-only"],
        "logPath": "deleted/build.log",
        "logSha256": "f" * 64,
        "workspace": "deleted",
        "hapPath": "deleted/entry.hap",
        "hapSha256": hap.sha256,
        "issues": [],
    }
    pub.publish(
        ctx,
        "raw_log",
        json.dumps(
            {
                "schemaVersion": "0.1.0",
                "kind": "execution_evidence",
                "flow": {"status": "PASS", "buildStatus": "PASS"},
                "buildObservation": report,
                "buildLog": "Decoded text intentionally does not hash to original log bytes",
            }
        ).encode(),
    )
    with tasks._db() as db:
        view.state = "COMPLETED"
        view.checks = [TaskCheck(check_id="build", status="PASS", summary="Fixture only")]
        tasks._save(db, view)
    return view, source


def test_completion_repair_stable_identity_original_and_binary(system):
    client, gateway, library, user, headers, _ = system
    view, source = seed(system)
    # Repair after completion-before-index crash, with deleted build workspace.
    page = client.get("/v1/me/works", headers=headers)
    assert page.status_code == 200
    assert page.json()["syncStatus"]["state"] == "READY"
    item = page.json()["items"][0]
    work_id = item["workId"]
    assert item["descriptionSummary"] == "  原始需求 %_  "
    assert item["previewKind"] == "UNKNOWN"
    assert "refs" not in item and "description" not in item
    detail = client.get(f"/v1/works/{work_id}", headers=headers).json()
    assert detail["descriptionSource"] == "CAPTURED"
    assert detail["description"] == "  原始需求 %_  "
    assert detail["sourceBundle"]["sha256"] == source.sha256
    raw = client.get(f"/v1/works/{work_id}/source", headers=headers)
    assert raw.status_code == 200 and raw.headers["content-type"] == "application/zip"
    assert hashlib.sha256(raw.content).hexdigest() == raw.headers["x-content-sha256"]
    assert raw.headers["cache-control"] == "no-store"
    for _ in range(2):
        gateway.run(user, view.request_id)
        assert library.page()["items"][0]["workId"] == work_id
    assert library.tasks.get(view.request_id).model_calls_reserved == 0


def test_concurrent_indexes_have_one_identity(system):
    view, _ = seed(system)
    library = system[2]
    with ThreadPoolExecutor(max_workers=3) as pool:
        ids = list(pool.map(lambda _: library.index(view.request_id).work_id, range(3)))
    assert len(set(ids)) == 1
    assert len(library.page()["items"]) == 1


@pytest.mark.parametrize(
    "state", ["RECEIVED", "FAILED", "CANCELLED", "WAITING_INPUT", "BLOCKED_ENVIRONMENT"]
)
def test_noncompleted_tasks_not_admitted(system, state):
    _, gateway, library, user, _, _ = system
    view, _ = gateway.submit(user, "still a task", "state-fixture")
    with library.tasks._db() as db:
        view.state = state
        library.tasks._save(db, view)
    assert library.index(view.request_id) is None
    assert library.page()["items"] == []


def test_fake_build_stays_completed_with_persistent_retry_and_other_candidates_progress(system):
    bad, _ = seed(system, proof="test")
    library = system[2]
    now = [1000.0]
    library.clock = lambda: now[0]
    assert library.page()["syncStatus"] == {"state": "ERROR", "pending": 1, "errors": 1}
    with sqlite3.connect(library.path) as db:
        assert db.execute("SELECT attempts,retry_at FROM library_index_issues").fetchone() == (
            1,
            1030,
        )
    library.page()
    with sqlite3.connect(library.path) as db:
        assert db.execute("SELECT attempts FROM library_index_issues").fetchone()[0] == 1
    seed(system, key="valid")
    assert len(library.page()["items"]) == 1
    now[0] += 31
    library.page()
    with sqlite3.connect(library.path) as db:
        assert db.execute("SELECT attempts FROM library_index_issues").fetchone()[0] == 2
    assert library.tasks.get(bad.request_id).state == "COMPLETED"


def test_snapshot_cursor_literal_search_and_validation(system):
    client, _, library, _, headers, _ = system
    for n in range(3):
        seed(system, key=f"item-{n}", title=f"Title {n}")
    first = library.page("%_", 1)
    seen = {first["items"][0]["workId"]}
    seed(system, key="late", title="Late arrival")
    cursor = first["nextCursor"]
    while cursor:
        page = library.page("%_", 1, cursor)
        assert page["hasNewWorks"] is True
        seen.update(i["workId"] for i in page["items"])
        cursor = page["nextCursor"]
    assert len(seen) == 3
    assert len(library.page("TITLE")["items"]) == 3
    assert library.page("nonexistent")["items"] == []
    with pytest.raises(LibraryError):
        library.page("different", 1, first["nextCursor"])
    for query in ("limit=0", "limit=51", "cursor=%", "q=a&q=b", "token=leak", "q=" + "a" * 101):
        assert client.get("/v1/me/works?" + query, headers=headers).status_code == 422


def test_all_resources_auth_owner_and_session_revocation(system):
    client, _, library, _, owner, auth = system
    view, _ = seed(system)
    work_id = library.index(view.request_id).work_id
    credentials = Credentials(username="bobby", password="correct horse battery staple")
    auth.register(credentials, "other")
    token = auth.login(credentials, "other")["accessToken"]
    for suffix in ("", "/source", "/previews", "/previews/pv_missing/content"):
        path = f"/v1/works/{work_id}" + suffix
        assert client.get(path).status_code == 401
        assert client.get(path, headers={"Authorization": "Bearer " + token}).status_code == 404
    assert client.post("/v1/auth/logout", headers=owner).status_code == 204
    assert client.get(f"/v1/works/{work_id}/source", headers=owner).status_code == 401


def test_corrupt_source_is_unavailable_and_preview_can_be_none(system):
    client, _, library, _, headers, _ = system
    view, _ = seed(system)
    work = library.index(view.request_id)
    ctx = library.context(work)
    # Resolve via store API only; mutation simulates disk corruption.
    root = library.tasks.publications.files._request_root(ctx)
    target = root / work.refs["source_archive"].path
    target.write_bytes(b"corrupted")
    assert client.get(f"/v1/works/{work.work_id}/source", headers=headers).status_code == 409
    detail = client.get(f"/v1/works/{work.work_id}", headers=headers).json()
    assert detail["sourceBundle"]["status"] == "UNAVAILABLE"
    preview = client.get(f"/v1/works/{work.work_id}/previews", headers=headers)
    assert preview.status_code == 200
    assert preview.json()["kind"] == "NONE"
    assert (
        client.get(f"/v1/works/{work.work_id}/previews?size=1x1", headers=headers).status_code
        == 422
    )


def test_original_input_atomic_replay_and_legacy(system):
    _, gateway, library, user, _, _ = system
    first, _ = gateway.submit(user, " raw ", "first-input")
    replay, created = gateway.submit(user, "raw", "first-input")
    assert not created and replay.request_id == first.request_id
    with sqlite3.connect(library.path) as db:
        assert (
            db.execute("SELECT original_description FROM request_inputs").fetchone()[0] == " raw "
        )
        db.execute(
            "CREATE TRIGGER fail_input BEFORE INSERT ON request_inputs "
            "BEGIN SELECT RAISE(ABORT,'test'); END"
        )
    with pytest.raises(sqlite3.Error):
        gateway.submit(user, "must rollback", "rollback")
    assert library.tasks.find_submission("rollback") is None
    with sqlite3.connect(library.path) as db:
        db.execute("DROP TRIGGER fail_input")
    view, _ = seed(system)
    with sqlite3.connect(library.path) as db:
        db.execute("DELETE FROM request_inputs WHERE request_id=?", (view.request_id,))
    assert library.index(view.request_id).description_source == "LEGACY_NORMALIZED"


def test_library_failure_never_changes_completed_response_and_retry_requires_no_model(
    system, monkeypatch
):
    _, gateway, library, user, _, _ = system
    view, _ = seed(system)

    def failed_index(_):
        raise RuntimeError("deliberate index failure")

    with monkeypatch.context() as fault:
        fault.setattr(gateway, "library", failed_index)
        assert gateway.run(user, view.request_id).state == "COMPLETED"
    assert library.page()["items"]
    assert library.tasks.get(view.request_id).model_calls_reserved == 0


def test_sync_batch_cap_does_not_starve_older_valid_work(system):
    _, gateway, library, user, _, _ = system
    valid, _ = seed(system, key="old-valid")
    # More recent invalid completions have no accepted build proof.
    for n in range(101):
        view, _ = gateway.submit(user, "invalid completion", f"invalid-{n}")
        with library.tasks._db() as db:
            view.state = "COMPLETED"
            library.tasks._save(db, view)
    first = library.page()
    assert first["syncStatus"]["pending"] == 102
    with sqlite3.connect(library.path) as db:
        assert db.execute("SELECT COUNT(*) FROM library_index_issues").fetchone()[0] == 100
    following = library.page()
    assert len(following["items"]) == 1
    assert library.get(following["items"][0]["workId"]).request_id == valid.request_id
    assert following["syncStatus"]["pending"] == 101


def test_unknown_legacy_description_size_errors_and_schema_failure(system, monkeypatch):
    client, _, library, _, headers, _ = system
    view, _ = seed(system)
    with sqlite3.connect(library.path) as db:
        db.execute("DELETE FROM request_inputs WHERE request_id=?", (view.request_id,))
        body = json.loads(
            db.execute("SELECT body FROM tasks WHERE request_id=?", (view.request_id,)).fetchone()[
                0
            ]
        )
        body["description"] = "unknown historical system text"
        db.execute(
            "UPDATE tasks SET body=? WHERE request_id=?", (json.dumps(body), view.request_id)
        )
    work = library.index(view.request_id)
    assert work.description is None and work.description_source == "UNAVAILABLE"
    original = library.tasks.publications.files.read_verified

    def oversized(ctx, ref, *, max_bytes=None):
        from opencard.contracts.internal import PortError

        if ref.kind == "source_archive":
            raise PortError("ARTIFACT_TOO_LARGE", "fixture cap")
        return original(ctx, ref, max_bytes=max_bytes)

    monkeypatch.setattr(library.tasks.publications.files, "read_verified", oversized)
    with pytest.raises(LibraryError) as error:
        library.source(work)
    assert error.value.status == 413
    assert library.detail(work)["sourceBundle"]["code"] == "RESOURCE_TOO_LARGE"
    with sqlite3.connect(library.path) as db:
        db.execute("UPDATE library_meta SET version=99")
    assert client.get("/v1/me/works", headers=headers).status_code == 503
