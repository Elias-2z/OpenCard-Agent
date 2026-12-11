"""Exercise both public startup commands over actual loopback HTTP, without a model or SDK."""

import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.parametrize(
    "module,incomplete",
    [
        ("opencard.api", False),
        ("opencard.mobile_preview", False),
        ("opencard.api", True),
    ],
)
def test_auth_only_process_startup(tmp_path, module, incomplete):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    environment = os.environ.copy()
    for key in ("DEEPSEEK_API_KEY", "OPENCARD_SDK_ROOT", "OPENCARD_DEVECO_CONTENTS"):
        environment.pop(key, None)
    if incomplete:
        sdk, contents = tmp_path / "incomplete-sdk", tmp_path / "incomplete-ide"
        sdk.mkdir()
        contents.mkdir()
        environment.update(
            {
                "DEEPSEEK_API_KEY": "offline-test-no-valid-credential",
                "OPENCARD_SDK_ROOT": str(sdk),
                "OPENCARD_DEVECO_CONTENTS": str(contents),
            }
        )
    process = subprocess.Popen(
        [
            sys.executable,
            "-X",
            "utf8",
            "-m",
            module,
            "--project-root",
            str(ROOT),
            "--state-root",
            str(tmp_path),
            "--port",
            str(port),
        ],
        env=environment,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    try:
        with httpx.Client(
            base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=1
        ) as client:
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                assert process.poll() is None
                try:
                    if client.get("/healthz").status_code == 200:
                        break
                except httpx.TransportError:
                    pass
                time.sleep(0.05)
            else:
                pytest.fail("Loopback service did not become ready")
            credentials = {"username": "process_user", "password": "test-only password phrase"}
            assert client.post("/v1/auth/register", json=credentials).status_code == 201
            reply = client.post("/v1/auth/login", json=credentials)
            assert reply.status_code == 200
            headers = {"Authorization": "Bearer " + reply.json()["accessToken"]}
            assert client.get("/v1/auth/me", headers=headers).status_code == 200
            result = client.post(
                "/v1/tasks",
                json={"description": "reading"},
                headers=headers | {"Idempotency-Key": "process"},
            )
            assert result.status_code == 503
            assert (
                client.post("/v1/reading-preview", json={"description": "reading"}).status_code
                == 410
            )
            assert client.post("/v1/auth/logout", headers=headers).status_code == 204
            assert client.get("/v1/auth/me", headers=headers).status_code == 401
    finally:
        process.terminate()
        try:
            process.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.communicate(timeout=5)
