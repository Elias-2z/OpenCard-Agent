import sqlite3
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from unittest.mock import patch

import pytest

from opencard.artifacts import FileArtifactStore
from opencard.contracts.internal import ArtifactDraft, PortError, RuntimeContext
from opencard.contracts.ports import ArtifactStore


@pytest.fixture
def setup(tmp_path):
    root = tmp_path / "store"
    store: ArtifactStore = FileArtifactStore(root)
    context = RuntimeContext("task_one", "request_one", 1, root / "task_one/request_one")
    return store, context


def draft(content=b"hello"):
    return ArtifactDraft("raw_log", "0.1.0", content, "text/plain")


def test_roundtrip_reopen_and_idempotence(setup):
    store, context = setup
    first = store.put_proposed(context, draft())
    assert first.state == "proposed"
    assert store.read_verified(context, first.ref) == b"hello"
    assert store.put_proposed(context, draft()) == first
    reopened = FileArtifactStore(context.task_root.parents[1])
    assert reopened.read_verified(context, first.ref) == b"hello"
    assert (context.task_root / first.ref.path).read_bytes() == b"hello"


def test_per_read_limit_preserves_default_and_cannot_raise_store_limit(setup):
    store, context = setup
    ref = store.put_proposed(context, draft(b"hello")).ref
    assert store.read_verified(context, ref, max_bytes=5) == b"hello"
    with pytest.raises(PortError) as error:
        store.read_verified(context, ref, max_bytes=4)
    assert error.value.code == "ARTIFACT_TOO_LARGE"
    assert store.read_verified(context, ref) == b"hello"
    small = FileArtifactStore(context.task_root.parents[1], max_bytes=4)
    with pytest.raises(PortError) as error:
        small.read_verified(context, ref, max_bytes=100)
    assert error.value.code == "ARTIFACT_TOO_LARGE"


def test_revisions_preserve_old_payload(setup):
    store, context = setup
    first = store.put_proposed(context, draft())
    second = store.put_proposed(context, draft(b"new"))
    assert second.ref.revision == 2
    assert store.read_verified(context, first.ref) == b"hello"


def test_decisions_and_terminal_states(setup):
    store, context = setup
    ref = store.put_proposed(context, draft()).ref
    accepted = store.set_decision(context, ref, "accept")
    assert accepted.state == "accepted"
    assert store.set_decision(context, ref, "accept") == accepted
    with pytest.raises(PortError, match="conflicts"):
        store.set_decision(context, ref, "reject")
    assert store.set_decision(context, ref, "supersede").state == "superseded"
    with pytest.raises(PortError):
        store.set_decision(context, ref, "accept")


def test_stale_decision(setup):
    store, context = setup
    first = store.put_proposed(context, draft())
    newer = replace(context, input_revision=2)
    with pytest.raises(PortError) as exc:
        store.set_decision(newer, first.ref, "accept")
    assert exc.value.code == "STALE_RESULT"
    assert store.put_proposed(newer, draft()).ref.revision == 2


def test_accepted_listing_is_revision_scoped_and_excludes_proposed_or_superseded(setup):
    store, context = setup
    first = store.put_proposed(context, draft())
    assert store.list_accepted(context) == []
    store.set_decision(context, first.ref, "accept")
    newer = replace(context, input_revision=2)
    second = store.put_proposed(newer, draft(b"next"))
    store.set_decision(newer, second.ref, "accept")
    assert [item.ref for item in store.list_accepted(context)] == [first.ref]
    assert [item.ref for item in store.list_accepted(newer)] == [second.ref]
    store.set_decision(context, first.ref, "supersede")
    assert store.list_accepted(context) == []


def test_corruption_is_not_accepted(setup):
    store, context = setup
    ref = store.put_proposed(context, draft()).ref
    (context.task_root / ref.path).write_bytes(b"changed")
    for operation in [
        lambda: store.read_verified(context, ref),
        lambda: store.set_decision(context, ref, "accept"),
        lambda: store.put_proposed(context, draft()),
    ]:
        with pytest.raises(PortError) as exc:
            operation()
        assert exc.value.code == "ARTIFACT_HASH_MISMATCH"


@pytest.mark.parametrize(
    "path", ["../escape", "/tmp/file", "a/../../file", "a\\file", "C:/file", "a//file"]
)
def test_forged_paths(setup, path):
    store, context = setup
    ref = store.put_proposed(context, draft()).ref.model_copy(update={"path": path})
    with pytest.raises(PortError) as exc:
        store.read_verified(context, ref)
    assert exc.value.code == "UNSAFE_PATH"


def test_forged_metadata_and_cross_request(setup):
    store, context = setup
    ref = store.put_proposed(context, draft()).ref
    with pytest.raises(PortError) as exc:
        store.read_verified(context, ref.model_copy(update={"sha256": "0" * 64}))
    assert exc.value.code == "ARTIFACT_REFERENCE_MISMATCH"
    other = replace(
        context, request_id="request_two", task_root=context.task_root.parent / "request_two"
    )
    with pytest.raises(PortError) as exc:
        store.read_verified(other, ref)
    assert exc.value.code == "ARTIFACT_NOT_FOUND"


def test_symlink_payload_rejected(setup, tmp_path):
    store, context = setup
    ref = store.put_proposed(context, draft()).ref
    target = context.task_root / ref.path
    outside = tmp_path / "outside"
    outside.write_bytes(b"hello")
    target.unlink()
    target.symlink_to(outside)
    with pytest.raises(PortError) as exc:
        store.read_verified(context, ref)
    assert exc.value.code == "UNSAFE_PATH"


def test_symlink_registry_rejected(setup, tmp_path):
    store, context = setup
    context.task_root.mkdir(parents=True)
    (context.task_root / "registry.sqlite3").symlink_to(tmp_path / "outside.db")
    with pytest.raises(PortError) as exc:
        store.put_proposed(context, draft())
    assert exc.value.code == "UNSAFE_PATH"
    assert not (tmp_path / "outside.db").exists()


def test_write_failure_rolls_back_registry(setup):
    store, context = setup
    with patch("opencard.artifacts.file_store.os.link", side_effect=OSError("disk full")):
        with pytest.raises(PortError) as exc:
            store.put_proposed(context, draft())
    assert exc.value.code == "STORAGE_IO_ERROR"
    assert not list(context.task_root.rglob(".pending-*"))
    with sqlite3.connect(context.task_root / "registry.sqlite3") as db:
        exists = db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='artifacts'"
        ).fetchone()
        assert exists is None or db.execute("SELECT COUNT(*) FROM artifacts").fetchone()[0] == 0
    assert store.put_proposed(context, draft()).ref.revision == 1


def test_concurrent_duplicate_only_one_record(setup):
    store, context = setup
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: store.put_proposed(context, draft()), range(8)))
    assert all(x == results[0] for x in results)
    with sqlite3.connect(context.task_root / "registry.sqlite3") as db:
        assert db.execute("SELECT COUNT(*) FROM artifacts").fetchone()[0] == 1


def test_size_and_context_limits(setup):
    _, context = setup
    store = FileArtifactStore(context.task_root.parents[1], max_bytes=2)
    with pytest.raises(PortError) as exc:
        store.put_proposed(context, draft())
    assert exc.value.code == "ARTIFACT_TOO_LARGE"
    with pytest.raises(PortError) as exc:
        store.put_proposed(replace(context, task_id="../escape"), draft(b"a"))
    assert exc.value.code == "INVALID_CONTEXT"


def test_uncommitted_payload_is_recovered_without_overwrite(setup):
    store, context = setup
    with patch.object(FileArtifactStore, "_stored", side_effect=PortError("INJECTED", "stop")):
        with pytest.raises(PortError):
            store.put_proposed(context, draft())
    payloads = list(context.task_root.rglob("*.data"))
    assert len(payloads) == 1
    assert payloads[0].read_bytes() == b"hello"
    recovered = store.put_proposed(context, draft())
    assert recovered.state == "proposed"
    assert recovered.ref.revision == 1
    assert store.read_verified(context, recovered.ref) == b"hello"


def test_reject_is_terminal_and_idempotent(setup):
    store, context = setup
    ref = store.put_proposed(context, draft()).ref
    rejected = store.set_decision(context, ref, "reject")
    assert rejected.state == "rejected"
    assert store.set_decision(context, ref, "reject") == rejected
    with pytest.raises(PortError):
        store.set_decision(context, ref, "accept")


def test_symlink_request_directory_cannot_write_outside(setup, tmp_path):
    store, context = setup
    context.task_root.parent.mkdir(parents=True)
    outside = tmp_path / "outside"
    outside.mkdir()
    context.task_root.symlink_to(outside, target_is_directory=True)
    with pytest.raises(PortError) as exc:
        store.put_proposed(context, draft())
    assert exc.value.code == "UNSAFE_PATH"
    assert not list(outside.iterdir())
