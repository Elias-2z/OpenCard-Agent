import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import pytest

from opencard.artifacts import FileArtifactStore, FileDecisionJournal, FileEventStore
from opencard.contracts import Message, parse_contract
from opencard.contracts.internal import ArtifactDraft, NewEvent, PortError, RuntimeContext
from opencard.contracts.ports import DecisionJournal

EXAMPLES = Path(__file__).resolve().parents[3] / "schemas/examples/v0.1"


def decision(context, refs, action="accept", number=1, sender="orchestrator"):
    data = json.loads((EXAMPLES / "message-decision.json").read_text())
    data.update(
        taskId=context.task_id,
        requestId=context.request_id,
        inputRevision=context.input_revision,
        messageId=f"decision_{number}",
        idempotencyKey=f"decision:{number}",
        sender=sender,
    )
    data["payload"] = {
        "decision": action,
        "outputRefs": [r.model_dump(by_alias=True) for r in refs],
        "reason": "test decision",
    }
    message = parse_contract("message", json.dumps(data).encode())
    assert isinstance(message, Message)
    return NewEvent(event_type="decision", message=message)


@pytest.fixture
def setup(tmp_path):
    root = tmp_path / "store"
    files = FileArtifactStore(root)
    events = FileEventStore(root)
    journal: DecisionJournal = FileDecisionJournal(root)
    context = RuntimeContext("task_one", "request_one", 1, root / "task_one/request_one")
    draft = ArtifactDraft("raw_log", "0.1.0", b"test", "text/plain")
    ref = files.put_proposed(context, draft).ref
    return files, events, journal, context, draft, ref


def test_atomic_accept_and_receipt(setup):
    files, events, journal, context, draft, ref = setup
    receipt = journal.commit_decision(context, decision(context, [ref]))
    assert files.put_proposed(context, draft).state == "accepted"
    assert events.read_events(context, 0, 10).items == [receipt]
    assert journal.commit_decision(context, decision(context, [ref])) == receipt


def test_multi_target_failure_rolls_back_everything(setup):
    files, events, journal, context, draft, ref = setup
    second = files.put_proposed(context, replace(draft, content=b"second")).ref
    bad = second.model_copy(update={"sha256": "0" * 64})
    with pytest.raises(PortError):
        journal.commit_decision(context, decision(context, [ref, bad]))
    assert files.put_proposed(context, draft).state == "proposed"
    assert files.put_proposed(context, replace(draft, content=b"second")).state == "proposed"
    assert not events.read_events(context, 0, 10).items


def test_failure_after_state_update_rolls_back_event_and_state(setup):
    files, events, journal, context, draft, ref = setup
    original = FileArtifactStore._decide_in_transaction

    def fail(*args, **kwargs):
        original(*args, **kwargs)
        raise PortError("INJECTED", "simulated interruption")

    with patch.object(FileArtifactStore, "_decide_in_transaction", side_effect=fail, autospec=True):
        with pytest.raises(PortError):
            journal.commit_decision(context, decision(context, [ref]))
    assert files.put_proposed(context, draft).state == "proposed"
    assert not events.read_events(context, 0, 10).items


def test_failure_after_event_insert_rolls_back(setup):
    files, events, journal, context, draft, ref = setup
    original = FileEventStore._append_in_transaction

    def fail(*args, **kwargs):
        original(*args, **kwargs)
        raise PortError("INJECTED", "simulated interruption")

    with patch.object(FileEventStore, "_append_in_transaction", side_effect=fail, autospec=True):
        with pytest.raises(PortError):
            journal.commit_decision(context, decision(context, [ref]))
    assert files.put_proposed(context, draft).state == "proposed"
    assert not events.read_events(context, 0, 10).items


def test_projection_failure_after_commit_and_retry(setup):
    files, events, journal, context, draft, ref = setup
    message = decision(context, [ref])
    with patch.object(FileEventStore, "_refresh", side_effect=PortError("INJECTED", "stop")):
        with pytest.raises(PortError):
            journal.commit_decision(context, message)
    assert files.put_proposed(context, draft).state == "accepted"
    receipt = journal.commit_decision(context, message)
    assert events.read_events(context, 0, 10).items == [receipt]


def test_historical_replay_does_not_resurrect_superseded_artifact(setup):
    files, events, journal, context, draft, ref = setup
    first = journal.commit_decision(context, decision(context, [ref]))
    journal.commit_decision(context, decision(context, [ref], action="supersede", number=2))
    assert journal.commit_decision(context, decision(context, [ref])) == first
    assert files.put_proposed(context, draft).state == "superseded"
    assert len(events.read_events(context, 0, 10).items) == 2


def test_conflicting_identity_cannot_change_state(setup):
    files, events, journal, context, draft, ref = setup
    journal.commit_decision(context, decision(context, [ref]))
    with pytest.raises(PortError) as exc:
        journal.commit_decision(context, decision(context, [ref], action="reject"))
    assert exc.value.code == "PROTOCOL_IDEMPOTENCY_CONFLICT"
    assert files.put_proposed(context, draft).state == "accepted"
    assert len(events.read_events(context, 0, 10).items) == 1


@pytest.mark.parametrize("targets", ["empty", "duplicate"])
def test_invalid_targets(setup, targets):
    files, events, journal, context, draft, ref = setup
    with pytest.raises(PortError):
        journal.commit_decision(
            context, decision(context, [] if targets == "empty" else [ref, ref])
        )
    assert files.put_proposed(context, draft).state == "proposed"
    assert not events.read_events(context, 0, 10).items


def test_stale_target_and_unauthorized_sender(setup):
    files, events, journal, context, draft, ref = setup
    newer = replace(context, input_revision=2)
    with pytest.raises(PortError) as exc:
        journal.commit_decision(newer, decision(newer, [ref]))
    assert exc.value.code == "STALE_RESULT"
    with pytest.raises(PortError):
        journal.commit_decision(context, decision(context, [ref], sender="code_agent"))
    assert files.put_proposed(context, draft).state == "proposed"
    assert not events.read_events(context, 0, 10).items


def test_plain_event_append_cannot_bypass_atomic_decision(setup):
    _, events, _, context, _, ref = setup
    with pytest.raises(PortError) as exc:
        events.append_event(context, decision(context, [ref]))
    assert exc.value.code == "ATOMIC_DECISION_REQUIRED"


def test_concurrent_conflicting_decisions_have_one_winner(setup):
    files, events, journal, context, draft, ref = setup

    def commit(action, number):
        try:
            return journal.commit_decision(context, decision(context, [ref], action, number))
        except PortError:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(commit, "accept", 1), pool.submit(commit, "reject", 2)]
        results = [f.result() for f in futures]
    assert sum(x is not None for x in results) == 1
    assert len(events.read_events(context, 0, 10).items) == 1
    assert files.put_proposed(context, draft).state in ("accepted", "rejected")


def test_legacy_decision_event_is_not_an_atomic_receipt(setup):
    files, events, journal, context, draft, ref = setup
    message = decision(context, [ref])
    # Simulate a decision logged by the old independent event-only API.
    with events._files._transaction(context) as (_, db):
        events._table(db)
        events._append_in_transaction(db, message)
    with pytest.raises(PortError) as exc:
        journal.commit_decision(context, message)
    assert exc.value.code == "UNCOUPLED_DECISION_EVENT"
    assert files.put_proposed(context, draft).state == "proposed"


def test_event_limit_rolls_back_decision(setup):
    files, events, _, context, draft, ref = setup
    journal = FileDecisionJournal(context.task_root.parents[1], max_log_bytes=10)
    with pytest.raises(PortError) as exc:
        journal.commit_decision(context, decision(context, [ref]))
    assert exc.value.code == "EVENT_LOG_TOO_LARGE"
    assert files.put_proposed(context, draft).state == "proposed"
    assert not events.read_events(context, 0, 10).items
