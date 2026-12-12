import asyncio
import hashlib
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from opencard.agents import DeepSeekClient
from opencard.api.app import create_app
from opencard.api.gateway import UserTaskGateway
from opencard.api.locking import exclusive
from opencard.auth import AuthError, AuthService
from opencard.auth.types import Credentials
from opencard.contracts.internal import PortError

ROOT = Path(__file__).resolve().parents[3]
PASSWORD = "correct horse battery staple"


def test_trend_task_route_preserves_budget_and_user_isolation(environment):
    client, auth, gateway, now, calls = environment
    headers, token = account(client)
    description = "睡眠时长折线：周一6.5、周二7.2、周三6.8、周四7.6、周五8小时"
    response = client.post('/v1/trend-tasks', json={"description": description},
                           headers=headers | {"Idempotency-Key": "trend-1"})
    assert response.status_code == 201
    request_id = response.json()["task"]["requestId"]
    view = gateway.service(auth.authenticate(token)).get(request_id)
    assert view.max_model_calls == 2
    assert client.get(f'/v1/tasks/{request_id}/trend-preview', headers=headers).status_code == 409
    other, _ = account(client, "bobby")
    assert client.get(f'/v1/tasks/{request_id}/trend-preview', headers=other).status_code == 404
    again = client.post('/v1/trend-tasks', json={"description": description},
                        headers=headers | {"Idempotency-Key": "trend-1"})
    assert again.status_code == 200 and again.json()["task"]["requestId"] == request_id
    assert not calls


@pytest.fixture
def environment(tmp_path):
    now = [1800000000.0]
    auth = AuthService(tmp_path / "auth.sqlite3", clock=lambda: now[0])
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(500)

    gateway = UserTaskGateway(
        tmp_path,
        ROOT,
        lambda: DeepSeekClient("offline-only", transport=httpx.MockTransport(handler)),
        enabled=True,
    )
    with TestClient(create_app(auth, gateway)) as client:
        yield client, auth, gateway, now, calls


def account(client, username="alice"):
    value = {"username": username, "password": PASSWORD}
    assert client.post("/v1/auth/register", json=value).status_code == 201
    result = client.post("/v1/auth/login", json=value)
    assert result.status_code == 200
    token = result.json()["accessToken"]
    return {"Authorization": "Bearer " + token}, token


def submit(client, headers, key="same-key", description="阅读卡《测试》80/200页"):
    return client.post(
        "/v1/tasks", json={"description": description}, headers=headers | {"Idempotency-Key": key}
    )


def test_register_login_hashes_and_restart(environment):
    client, auth, gateway, now, calls = environment
    headers, token = account(client)
    assert client.get("/v1/auth/me", headers=headers).json()["user"]["username"] == "alice"
    assert client.get("/v1/auth/me", headers=headers).headers["Cache-Control"] == "no-store"
    restarted = AuthService(auth.path, clock=lambda: now[0])
    assert restarted.authenticate(token).username == "alice"
    with sqlite3.connect(auth.path) as db:
        password_hash = db.execute("SELECT password_hash FROM users").fetchone()[0]
        token_hash = db.execute("SELECT token_hash FROM sessions").fetchone()[0]
    assert password_hash.startswith("$argon2id$") and PASSWORD not in password_hash
    assert token_hash == hashlib.sha256(token.encode()).hexdigest()
    raw = auth.path.read_bytes()
    assert PASSWORD.encode() not in raw and token.encode() not in raw and not calls


def test_username_collision_and_uniform_login_failure(environment):
    client, *_ = environment
    account(client)
    assert (
        client.post(
            "/v1/auth/register", json={"username": " ALICE ", "password": PASSWORD}
        ).status_code
        == 409
    )
    bad = client.post("/v1/auth/login", json={"username": "alice", "password": PASSWORD + "wrong"})
    missing = client.post("/v1/auth/login", json={"username": "nobody", "password": PASSWORD})
    assert bad.status_code == missing.status_code == 401
    assert bad.json() == missing.json()


@pytest.mark.parametrize(
    "value",
    [
        {"username": "a", "password": PASSWORD},
        {"username": "中文用户", "password": PASSWORD},
        {"username": "alice", "password": "short"},
        {"username": "alice", "password": "x" * 129},
        {"username": "alice", "password": "secret\npassword"},
        {"username": "alice", "password": PASSWORD, "userId": "forged"},
    ],
)
def test_invalid_fields_do_not_echo_credentials(environment, value):
    client, *_ = environment
    result = client.post("/v1/auth/register", json=value)
    assert result.status_code == 422
    assert value["password"] not in result.text


@pytest.mark.parametrize(
    "raw,status",
    [
        ('{"username":"alice","username":"bob","password":"secret"}', 422),
        ('{"username":NaN}', 422),
        ("x" * 16385, 413),
        ('{"password":', 422),
    ],
)
def test_strict_json_boundary(environment, raw, status):
    client, *_ = environment
    result = client.post(
        "/v1/auth/register", content=raw, headers={"Content-Type": "application/json"}
    )
    assert result.status_code == status and "secret" not in result.text


def test_logout_expiry_and_independent_sessions(environment):
    client, auth, _, now, _ = environment
    headers, token = account(client)
    second = client.post("/v1/auth/login", json={"username": "alice", "password": PASSWORD}).json()[
        "accessToken"
    ]
    assert client.post("/v1/auth/logout", headers=headers).status_code == 204
    assert client.get("/v1/auth/me", headers=headers).status_code == 401
    assert auth.authenticate(second).username == "alice"
    now[0] += 86401
    with pytest.raises(AuthError):
        auth.authenticate(second)
    assert client.get("/v1/auth/me", headers={"Authorization": "Bearer altered"}).status_code == 401


def test_rate_limits_survive_restart(environment):
    client, auth, _, now, _ = environment
    for _ in range(10):
        result = client.post("/v1/auth/login", json={"username": "nobody", "password": PASSWORD})
        assert result.status_code == 401
    assert (
        client.post("/v1/auth/login", json={"username": "nobody", "password": PASSWORD}).status_code
        == 429
    )
    restarted = AuthService(auth.path, clock=lambda: now[0])
    with pytest.raises(AuthError) as error:
        restarted.login(Credentials(username="nobody", password=PASSWORD), "testclient")
    assert error.value.status == 429 and error.value.retry_after > 0
    now[0] += 301
    with pytest.raises(AuthError) as error:
        restarted.login(Credentials(username="nobody", password=PASSWORD), "testclient")
    assert error.value.status == 401


def test_two_users_isolate_tasks_idempotency_and_artifacts(environment):
    client, auth, gateway, _, calls = environment
    a, token = account(client)
    b, _ = account(client, "bobby")
    first = submit(client, a)
    assert first.status_code == 201
    request_id = first.json()["task"]["requestId"]
    assert submit(client, a).status_code == 200
    assert submit(client, a, description="其他需求").status_code == 409
    second = submit(client, b)
    assert second.status_code == 201 and second.json()["task"]["requestId"] != request_id
    for method, path, kwargs in [
        ("get", "", {}),
        ("post", "/run", {}),
        ("post", "/cancel", {"json": {"reason": "cancel"}}),
        ("get", "/reading-preview", {}),
        ("get", "/artifacts/user_input", {}),
    ]:
        result = getattr(client, method)(f"/v1/tasks/{request_id}{path}", headers=b, **kwargs)
        assert result.status_code == 404, result.text
    assert [v["requestId"] for v in client.get("/v1/me/tasks", headers=a).json()["items"]] == [
        request_id
    ]
    service = gateway.service(auth.authenticate(token))
    assert service.get(request_id).model_calls_reserved == 0 and not calls
    assert client.get(f"/v1/tasks/{request_id}/artifacts/user_input", headers=a).status_code == 404


def test_anonymous_and_auth_only_do_not_execute(environment):
    client, _, gateway, _, calls = environment
    assert client.post("/v1/reading-preview", json={"description": "reading"}).status_code == 410
    assert client.post("/v1/tasks", json={"description": "reading"}).status_code == 401
    headers, _ = account(client)
    gateway.enabled = False
    assert submit(client, headers).status_code == 503
    assert client.get("/v1/me/tasks", headers=headers).json()["items"] == []
    assert not calls


def test_registered_artifacts_stay_private_and_failed_run_is_not_replayed(environment):
    client, auth, gateway, _, calls = environment
    a, _ = account(client)
    b, _ = account(client, "bobby")
    request_id = submit(client, a).json()["task"]["requestId"]
    path = f"/v1/tasks/{request_id}"
    first = client.post(path + "/run", headers=a)
    assert first.status_code == 200
    assert first.json()["task"]["state"] != "COMPLETED"
    assert len(calls) == 1
    assert client.post(path + "/run", headers=a).status_code == 200
    assert len(calls) == 1
    own = client.get(path + "/artifacts/user_input", headers=a)
    assert own.status_code == 200
    assert client.get(path + "/artifacts/user_input", headers=b).status_code == 404
    assert client.get("/v1/me/tasks?userId=forged", headers=a).status_code == 422


def test_task_pages_have_stable_creation_cursor(environment):
    client, *_ = environment
    headers, _ = account(client)
    ids = [submit(client, headers, key=str(i)).json()["task"]["requestId"] for i in range(3)]
    page = client.get("/v1/me/tasks?limit=2", headers=headers).json()
    assert [v["requestId"] for v in page["items"]] == ids[:0:-1]
    next_page = client.get(
        f"/v1/me/tasks?limit=2&before={page['nextCursor']}", headers=headers
    ).json()
    assert [v["requestId"] for v in next_page["items"]] == ids[:1]
    assert next_page["nextCursor"] is None


def test_global_lock_and_claimed_replay(environment):
    client, auth, gateway, _, calls = environment
    headers, token = account(client)
    request_id = submit(client, headers).json()["task"]["requestId"]
    with exclusive(gateway.root / ".api-generation.lock"):
        assert client.post(f"/v1/tasks/{request_id}/run", headers=headers).status_code == 429
        service = gateway.service(auth.authenticate(token))
        with service._db() as db:
            db.execute("UPDATE tasks SET claimed=1 WHERE request_id=?", (request_id,))
        assert client.post(f"/v1/tasks/{request_id}/run", headers=headers).status_code == 200
    assert not calls


def test_simultaneous_replay_returns_one_created_identity(environment):
    client, *_ = environment
    headers, _ = account(client)
    with ThreadPoolExecutor(max_workers=4) as pool:
        replies = list(pool.map(lambda _: submit(client, headers), range(8)))
    assert sum(r.status_code == 201 for r in replies) == 1
    assert sum(r.status_code == 200 for r in replies) == 7
    assert len({r.json()["task"]["requestId"] for r in replies}) == 1


def test_same_task_replay_before_persistent_claim_does_not_report_busy(environment, monkeypatch):
    client, _, gateway, _, _ = environment
    headers, _ = account(client)
    request_id = submit(client, headers).json()["task"]["requestId"]
    entered, release = threading.Event(), threading.Event()

    async def not_claimed_yet(service, identity):
        entered.set()
        await asyncio.to_thread(release.wait, 5)
        return service.get(identity)

    from opencard.orchestration.service import LocalTaskService

    monkeypatch.setattr(LocalTaskService, "advance", not_claimed_yet)
    with ThreadPoolExecutor(max_workers=1) as pool:
        first = pool.submit(client.post, f"/v1/tasks/{request_id}/run", headers=headers)
        try:
            assert entered.wait(5)
            assert client.post(f"/v1/tasks/{request_id}/run", headers=headers).status_code == 200
        finally:
            release.set()
        assert first.result(timeout=5).status_code == 200


def test_concurrent_registration_unique(tmp_path):
    auth = AuthService(tmp_path / "auth.sqlite3")
    credentials = Credentials(username="alice", password=PASSWORD)

    def register(index):
        try:
            return auth.register(credentials, str(index)).id
        except AuthError as error:
            return error.code

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(register, range(2)))
    assert sum(value.startswith("usr_") for value in results) == 1
    assert results.count("USERNAME_TAKEN") == 1


def test_slow_execution_does_not_block_auth_or_logout(environment, monkeypatch):
    client, auth, gateway, _, calls = environment
    headers, token = account(client)
    request_id = submit(client, headers).json()["task"]["requestId"]
    ready, release = threading.Event(), threading.Event()

    async def slow_advance(service, identity):
        with service._db() as db:
            db.execute("UPDATE tasks SET claimed=1 WHERE request_id=?", (identity,))
        ready.set()
        await asyncio.to_thread(release.wait, 5)
        return service.get(identity)

    from opencard.orchestration.service import LocalTaskService

    monkeypatch.setattr(LocalTaskService, "advance", slow_advance)
    with ThreadPoolExecutor(max_workers=1) as pool:
        running = pool.submit(client.post, f"/v1/tasks/{request_id}/run", headers=headers)
        try:
            assert ready.wait(5)
            assert client.get("/v1/auth/me", headers=headers).status_code == 200
            assert client.post(f"/v1/tasks/{request_id}/run", headers=headers).status_code == 200
            assert client.post("/v1/auth/logout", headers=headers).status_code == 204
            assert client.get(f"/v1/tasks/{request_id}", headers=headers).status_code == 401
        finally:
            release.set()
        assert running.result(timeout=5).status_code == 200
    assert gateway.service(
        auth.authenticate(
            client.post("/v1/auth/login", json={"username": "alice", "password": PASSWORD}).json()[
                "accessToken"
            ]
        )
    ).get(request_id)
    assert not calls


def test_service_restart_never_claims_or_executes_existing_tasks(environment):
    client, auth, gateway, _, calls = environment
    headers, token = account(client)
    request_id = submit(client, headers).json()["task"]["requestId"]
    user = auth.authenticate(token)
    restored = gateway.service(user)
    assert not restored.is_claimed(request_id)
    assert restored.get(request_id).state == "RECEIVED" and not calls
    with pytest.raises(PortError):
        restored.get("../another-user")


def test_storage_rejects_symlink(tmp_path):
    target = tmp_path / "target"
    target.mkdir()
    link = tmp_path / "link"
    try:
        link.symlink_to(target, target_is_directory=True)
    except OSError:
        pytest.skip("Symlink creation unavailable")
    with pytest.raises(ValueError):
        AuthService(link / "auth.sqlite3")
