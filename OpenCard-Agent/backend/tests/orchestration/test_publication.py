import json
from unittest.mock import patch

import pytest

from opencard.artifacts import FileDecisionJournal, FileEventStore
from opencard.contracts.internal import ArtifactDraft, PortError
from opencard.orchestration.publication import RequestArtifacts


@pytest.fixture
def registry(tmp_path):
    store = RequestArtifacts(tmp_path / "registry")
    context = store.context("task_demo", "req_demo")
    return store, context


def test_payload_acceptance_and_audit_are_idempotent_across_reopen(registry):
    store, context = registry
    payload = b'{"status":"FAIL","execution_kind":"test"}'
    ref = store.publish(context, "raw_log", payload)
    assert store.list_refs(context) == [ref]
    assert store.read(context, ref.artifact_id, ref.revision) == payload
    page = store.event_page(context)
    assert [record.event_type for record in page.items] == ["result", "decision"]
    result, decision = (record.message.root for record in page.items)
    assert result.payload.outputs == decision.payload.output_refs == [ref]
    assert decision.causation_id == result.message_id
    assert decision.correlation_id == result.correlation_id
    assert decision.sender == "orchestrator" and decision.payload.decision == "accept"
    assert store.publish(context, "raw_log", payload) == ref
    reopened = RequestArtifacts(store.root)
    assert reopened.publish(context, "raw_log", payload) == ref
    assert reopened.event_page(context).items == page.items


def test_proposed_payload_is_not_readable_and_cannot_be_exported(registry):
    store, context = registry
    draft = ArtifactDraft("raw_log", "0.1.0", b"{}", "application/json")
    ref = store.files.put_proposed(context, draft).ref
    assert store.list_refs(context) == []
    with pytest.raises(PortError) as error:
        store.read(context, ref.artifact_id, ref.revision)
    assert error.value.code == "ARTIFACT_NOT_FOUND"


def test_unaudited_low_level_acceptance_is_not_exposed(registry):
    store, context = registry
    draft = ArtifactDraft("raw_log", "0.1.0", b"{}", "application/json")
    ref = store.files.put_proposed(context, draft).ref
    store.files.set_decision(context, ref, "accept")
    with pytest.raises(PortError) as error:
        store.list_refs(context)
    assert error.value.code == "ARTIFACT_ACCEPTANCE_MISSING"


def test_legacy_decision_without_atomic_marker_is_not_exposed(registry):
    store, context = registry
    store.publish(context, "raw_log", b"{}")
    # A historical acceptance event plus state is insufficient without receipt.
    with store.files._transaction(context) as (_, db):
        db.execute("DELETE FROM decision_commits")
    with pytest.raises(PortError) as error:
        store.list_refs(context)
    assert error.value.code == "ARTIFACT_ACCEPTANCE_MISSING"


def test_result_without_accept_receipt_is_not_a_delivery(registry):
    store, context = registry
    with patch.object(
        FileDecisionJournal, "commit_decision", side_effect=PortError("INJECTED", "test")
    ):
        with pytest.raises(PortError):
            store.publish(context, "raw_log", b"{}")
    assert store.list_refs(context) == []
    assert [r.event_type for r in store.event_page(context).items] == ["result"]
    # Local publication can be retried without re-running a model or compiler.
    ref = store.publish(context, "raw_log", b"{}")
    assert store.list_refs(context) == [ref]
    assert len(store.event_page(context).items) == 2


def test_projection_failure_after_atomic_commit_can_be_repaired_without_new_event(registry):
    store, context = registry
    original = FileEventStore._refresh
    calls = 0

    def fail_second(self, ctx):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise PortError("INJECTED", "JSONL write interrupted after accept")
        return original(self, ctx)

    with patch.object(FileEventStore, "_refresh", fail_second):
        with pytest.raises(PortError):
            store.publish(context, "raw_log", b"{}")
    ref = store.list_refs(context)[0]
    assert store.publish(context, "raw_log", b"{}") == ref
    assert len(store.event_page(context).items) == 2
    assert len((context.task_root / "events.jsonl").read_text().splitlines()) == 2


def test_tampered_bytes_fail_verification_and_cross_request_paths_are_rejected(registry):
    store, context = registry
    ref = store.publish(context, "raw_log", b'{"status":"PASS"}')
    other = store.context("task_other", "req_other")
    with pytest.raises(PortError) as error:
        store.read(other, ref.artifact_id, ref.revision)
    assert error.value.code == "ARTIFACT_NOT_FOUND"
    for value in ("../private", "/etc/passwd", ref.path):
        with pytest.raises(PortError):
            store.read(context, value, 1)
    (context.task_root / ref.path).write_bytes(b"changed")
    with pytest.raises(PortError) as error:
        store.read(context, ref.artifact_id, ref.revision)
    assert error.value.code == "ARTIFACT_HASH_MISMATCH"


def test_schema_validation_precedes_registration(registry):
    store, context = registry
    with pytest.raises(ValueError):
        store.publish(context, "card_spec", json.dumps({"title": "incomplete"}).encode())
    assert store.list_refs(context) == []
    assert store.event_page(context).items == []
