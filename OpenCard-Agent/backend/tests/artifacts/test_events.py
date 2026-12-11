import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import pytest

from opencard.artifacts import FileEventStore
from opencard.contracts import Message, parse_contract
from opencard.contracts.internal import NewEvent, PortError, RuntimeContext
from opencard.contracts.ports import EventStore

EXAMPLES = Path(__file__).resolve().parents[3] / "schemas/examples/v0.1"


def event(number=1):
    data = json.loads((EXAMPLES / "message-result.json").read_text())
    data["messageId"] = f"message_{number}"
    data["idempotencyKey"] = f"event:{number}"
    message = parse_contract("message", json.dumps(data).encode())
    assert isinstance(message, Message)
    return NewEvent(event_type="result", message=message)


@pytest.fixture
def setup(tmp_path):
    root = tmp_path / "store"
    store: EventStore = FileEventStore(root)
    return store, RuntimeContext(
        "task_reading", "request_reading_1", 1, root / "task_reading/request_reading_1"
    )


def test_append_read_and_jsonl(setup):
    store, context = setup
    first = store.append_event(context, event())
    second = store.append_event(context, event(2))
    assert [first.sequence, second.sequence] == [1, 2]
    lines = (context.task_root / "events.jsonl").read_text().splitlines()
    assert [json.loads(line)["sequence"] for line in lines] == [1, 2]
    assert store.read_events(context, 0, 100).items == [first, second]
    reopened = FileEventStore(context.task_root.parents[1])
    assert reopened.read_events(context, 0, 100).items == [first, second]


def test_pagination_and_empty_future_cursor(setup):
    store, context = setup
    assert store.read_events(context, 0, 1).next_cursor == 0
    for n in range(1, 4):
        store.append_event(context, event(n))
    page = store.read_events(context, 0, 2)
    assert page.next_cursor == 2 and page.has_more
    tail = store.read_events(context, page.next_cursor, 2)
    assert [x.sequence for x in tail.items] == [3]
    assert not tail.has_more
    assert store.read_events(context, 99, 1).next_cursor == 99


def test_duplicate_and_conflicts(setup):
    store, context = setup
    first = store.append_event(context, event())
    assert store.append_event(context, event()) == first
    changed = event()
    changed.message.root.payload.summary = "different"
    with pytest.raises(PortError) as exc:
        store.append_event(context, changed)
    assert exc.value.code == "PROTOCOL_IDEMPOTENCY_CONFLICT"
    assert len(store.read_events(context, 0, 100).items) == 1


def test_two_existing_identity_keys_cannot_be_combined(setup):
    store, context = setup
    store.append_event(context, event())
    store.append_event(context, event(2))
    combined = event()
    combined.message.root.idempotency_key = "event:2"
    with pytest.raises(PortError) as exc:
        store.append_event(context, combined)
    assert exc.value.code == "PROTOCOL_IDEMPOTENCY_CONFLICT"


@pytest.mark.parametrize("tail", [b'{"interrupted":', b"\xffpartial"])
def test_partial_tail_is_preserved_then_rebuilt(setup, tail):
    store, context = setup
    store.append_event(context, event())
    log = context.task_root / "events.jsonl"
    original = log.read_bytes()
    log.write_bytes(original + tail)
    assert len(store.read_events(context, 0, 100).items) == 1
    assert log.read_bytes() == original
    backups = list(context.task_root.glob("events-recovery-*.bin"))
    assert len(backups) == 1
    assert backups[0].read_bytes() == original + tail


def test_complete_corruption_is_not_silently_repaired(setup):
    store, context = setup
    store.append_event(context, event())
    log = context.task_root / "events.jsonl"
    log.write_bytes(b'{"forged":true}\n')
    with pytest.raises(PortError) as exc:
        store.append_event(context, event(2))
    assert exc.value.code == "EVENT_LOG_CORRUPT"
    assert log.read_bytes() == b'{"forged":true}\n'


def test_committed_event_survives_projection_failure(setup):
    store, context = setup
    # _refresh runs after the SQLite insert has committed.
    with patch.object(FileEventStore, "_refresh", side_effect=PortError("INJECTED", "stop")):
        with pytest.raises(PortError):
            store.append_event(context, event())
    recovered = store.append_event(context, event())
    assert recovered.sequence == 1
    assert len(store.read_events(context, 0, 100).items) == 1


def test_concurrent_append_is_sequential(setup):
    store, context = setup
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda n: store.append_event(context, event(n)), range(1, 9)))
    assert sorted(x.sequence for x in results) == list(range(1, 9))
    assert len(store.read_events(context, 0, 100).items) == 8


@pytest.mark.parametrize("cursor,limit", [(-1, 1), (True, 1), (0, 0), (0, 1001), (0, True)])
def test_invalid_page_parameters(setup, cursor, limit):
    store, context = setup
    with pytest.raises(PortError):
        store.read_events(context, cursor, limit)


def test_context_and_event_type(setup):
    store, context = setup
    with pytest.raises(PortError):
        store.append_event(replace(context, input_revision=2), event())
    invalid = event().model_copy(update={"event_type": "cancel"})
    with pytest.raises(PortError) as exc:
        store.append_event(context, invalid)
    assert exc.value.code == "EVENT_TYPE_MISMATCH"


def test_symlinked_log_cannot_overwrite_outside(setup, tmp_path):
    store, context = setup
    store.append_event(context, event())
    log = context.task_root / "events.jsonl"
    outside = tmp_path / "outside"
    outside.write_bytes(b"private")
    log.unlink()
    log.symlink_to(outside)
    with pytest.raises(PortError) as exc:
        store.read_events(context, 0, 1)
    assert exc.value.code == "UNSAFE_PATH"
    assert outside.read_bytes() == b"private"


def test_size_limit_prevents_commit(setup):
    _, context = setup
    store = FileEventStore(context.task_root.parents[1], max_log_bytes=10)
    with pytest.raises(PortError) as exc:
        store.append_event(context, event())
    assert exc.value.code == "EVENT_LOG_TOO_LARGE"
    assert not store.read_events(context, 0, 1).items


def test_concurrent_duplicate_has_one_event(setup):
    store, context = setup
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: store.append_event(context, event()), range(8)))
    assert all(record == results[0] for record in results)
    assert len(store.read_events(context, 0, 100).items) == 1


def test_missing_projection_is_rebuilt(setup):
    store, context = setup
    first = store.append_event(context, event())
    (context.task_root / "events.jsonl").unlink()
    assert store.read_events(context, 0, 100).items == [first]
    assert json.loads((context.task_root / "events.jsonl").read_text())["sequence"] == 1


def test_failed_projection_install_preserves_old_log(setup):
    store, context = setup
    first = store.append_event(context, event())
    log = context.task_root / "events.jsonl"
    original = log.read_bytes()
    with patch("opencard.artifacts.event_store.os.replace", side_effect=OSError("disk full")):
        with pytest.raises(PortError):
            store.append_event(context, event(2))
    assert log.read_bytes() == original
    assert not list(context.task_root.glob(".events-*"))
    page = store.read_events(context, 0, 100)
    assert page.items[0] == first
    assert len(page.items) == 2
    assert len(log.read_text().splitlines()) == 2
