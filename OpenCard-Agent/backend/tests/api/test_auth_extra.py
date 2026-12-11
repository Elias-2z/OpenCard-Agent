"""Offline boundary tests; seeded completion is not model, SDK or device evidence."""

import json
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from opencard.api.app import create_app
from opencard.api.gateway import UserTaskGateway
from opencard.auth import AuthError, AuthService
from opencard.auth.types import Credentials

ROOT = Path(__file__).resolve().parents[3]
PASSWORD = "correct horse battery staple"


@pytest.fixture
def boundary(tmp_path):
    now = [1800000000.0]
    auth = AuthService(tmp_path / "auth.sqlite3", clock=lambda: now[0])

    def no_model():
        raise AssertionError("These tests must not instantiate a model client")

    gateway = UserTaskGateway(tmp_path, ROOT, no_model, enabled=True)
    with TestClient(create_app(auth, gateway)) as client:
        yield client, auth, gateway, now


def credentials(username):
    return {"username": username, "password": PASSWORD}


def account(client, username):
    assert client.post("/v1/auth/register", json=credentials(username)).status_code == 201
    reply = client.post("/v1/auth/login", json=credentials(username))
    assert reply.status_code == 200
    token = reply.json()["accessToken"]
    return {"Authorization": "Bearer " + token}, token


def test_registration_ip_limit_ignores_forwarded_address_and_expires(boundary):
    client, auth, _, now = boundary
    for index in range(10):
        reply = client.post(
            "/v1/auth/register",
            json=credentials(f"user_{index}"),
            headers={"X-Forwarded-For": f"198.51.100.{index + 1}"},
        )
        assert reply.status_code == 201
    rejected = client.post("/v1/auth/register", json=credentials("user_extra"))
    assert rejected.status_code == 429
    assert rejected.json()["error"]["code"] == "RATE_LIMITED"
    assert 0 < int(rejected.headers["Retry-After"]) <= 3600
    with sqlite3.connect(auth.path) as db:
        assert db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 10
    assert auth.register(Credentials(**credentials("other_ip")), "198.51.100.99").username
    now[0] += 3601
    assert client.post("/v1/auth/register", json=credentials("user_extra")).status_code == 201


def test_login_ip_budget_spans_usernames_and_expires(boundary):
    client, auth, _, now = boundary
    for index in range(30):
        reply = client.post("/v1/auth/login", json=credentials(f"missing_{index}"))
        assert reply.status_code == 401
    rejected = client.post("/v1/auth/login", json=credentials("missing_extra"))
    assert rejected.status_code == 429
    assert 0 < int(rejected.headers["Retry-After"]) <= 300
    with pytest.raises(AuthError) as error:
        auth.login(Credentials(**credentials("missing_other")), "198.51.100.99")
    assert error.value.code == "INVALID_CREDENTIALS"
    now[0] += 301
    assert client.post("/v1/auth/login", json=credentials("missing_extra")).status_code == 401


def test_successful_logins_consume_normalized_username_budget(boundary):
    client, _, _, now = boundary
    assert client.post("/v1/auth/register", json=credentials("Alice")).status_code == 201
    tokens = set()
    for index in range(10):
        reply = client.post("/v1/auth/login", json=credentials(" ALICE " if index % 2 else "alice"))
        assert reply.status_code == 200
        tokens.add(reply.json()["accessToken"])
    assert len(tokens) == 10
    rejected = client.post("/v1/auth/login", json=credentials("Alice"))
    assert rejected.status_code == 429
    assert 0 < int(rejected.headers["Retry-After"]) <= 300
    now[0] += 301
    assert client.post("/v1/auth/login", json=credentials("alice")).status_code == 200


def test_hash_saturation_rejects_extra_work_without_partial_account(boundary, monkeypatch):
    client, auth, _, _ = boundary
    original_hash = auth.passwords.hash
    entered = 0
    count_lock = threading.Lock()
    both_entered, release = threading.Event(), threading.Event()

    def held_real_hash(password):
        nonlocal entered
        with count_lock:
            entered += 1
            if entered == 2:
                both_entered.set()
        assert release.wait(5), "Test did not release occupied hashing slots"
        return original_hash(password)

    monkeypatch.setattr(auth.passwords, "hash", held_real_hash)
    with ThreadPoolExecutor(max_workers=2) as pool:
        workers = [
            pool.submit(client.post, "/v1/auth/register", json=credentials(name))
            for name in ("first_user", "second_user")
        ]
        try:
            assert both_entered.wait(5)
            rejected = client.post("/v1/auth/register", json=credentials("third_user"))
            assert rejected.status_code == 429
            assert rejected.json()["error"]["code"] == "AUTH_BUSY"
            assert rejected.headers["Retry-After"] == "1"
            with sqlite3.connect(auth.path) as db:
                assert db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0
            assert entered == 2
        finally:
            release.set()
        assert [worker.result(timeout=5).status_code for worker in workers] == [201, 201]
    monkeypatch.setattr(auth.passwords, "hash", original_hash)
    assert client.post("/v1/auth/register", json=credentials("third_user")).status_code == 201
    assert client.post("/v1/auth/login", json=credentials("first_user")).status_code == 200
    with sqlite3.connect(auth.path) as db:
        assert db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 3


def test_completed_preview_reads_accepted_card_only_for_owner(boundary):
    client, auth, gateway, _ = boundary
    owner, token = account(client, "alice")
    other, _ = account(client, "bobby")
    submitted = client.post(
        "/v1/tasks",
        json={"description": "阅读卡《离线示例》80/200页"},
        headers=owner | {"Idempotency-Key": "completed-preview-fixture"},
    )
    assert submitted.status_code == 201
    request_id = submitted.json()["task"]["requestId"]
    path = f"/v1/tasks/{request_id}"
    assert client.get(path + "/reading-preview", headers=owner).status_code == 409
    service = gateway.service(auth.authenticate(token))
    view = service.get(request_id)
    card = json.loads((ROOT / "schemas/examples/v0.1/card-spec.json").read_bytes())
    card["data"]["fields"] = [
        {"id": "completed", "label": "书名", "type": "string", "nullable": False},
        {"id": "target", "label": "阅读进度", "type": "string", "nullable": False},
    ]
    card["data"]["sample"] = {"completed": "《离线示例》", "target": "80/200页"}
    raw = json.dumps(card, ensure_ascii=False).encode("utf-8")
    context = service._context(view)
    # Use the real schema validation, immutable store, and atomic acceptance journal.
    reference = service.publications.publish(context, "card_spec", raw)
    assert reference in service.publications.list_refs(context)
    assert service.publications.decisions.committed_message_ids(context)
    assert client.get(path + "/reading-preview", headers=owner).status_code == 409
    # Seed a historical completed projection solely to exercise the HTTP adapter.
    # This does not execute or certify generation, builds, SDKs, or rendering.
    with service._db() as db:
        view.state = "COMPLETED"
        service._save(db, view)
    reply = client.get(path + "/reading-preview", headers=owner)
    assert reply.status_code == 200
    assert reply.json() == {
        "requestId": request_id,
        "card": {"title": "离线示例", "completed": 80, "total": 200},
    }
    assert reply.headers["Cache-Control"] == "no-store"
    assert client.get(path + "/artifacts/card_spec", headers=owner).content == raw
    assert client.get(path + "/reading-preview", headers=other).status_code == 404
    assert client.get(path + "/artifacts/card_spec", headers=other).status_code == 404
    assert service.get(request_id).model_calls_reserved == 0
