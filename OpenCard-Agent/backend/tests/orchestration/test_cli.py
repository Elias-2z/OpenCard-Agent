import json
import sys
from pathlib import Path

from opencard.orchestration.cli import main

ROOT = Path(__file__).resolve().parents[3]


def invoke(tmp_path, monkeypatch, capsys, *command):
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "opencard-tasks",
            "--root",
            str(tmp_path / "tasks"),
            "--profile",
            str(ROOT / "backend/tests/fixtures/smoke_static_2x2/profile.json"),
            "--template",
            str(ROOT / "examples/baseline-card"),
            "--template-manifest",
            str(ROOT / "schemas/examples/v0.1/source-manifest.json"),
            *command,
        ],
    )
    code = main()
    return code, json.loads(capsys.readouterr().out)


def test_cli_submit_get_cancel_without_credentials(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    code, submitted = invoke(
        tmp_path,
        monkeypatch,
        capsys,
        "submit",
        "--description",
        "学习卡片",
        "--idempotency-key",
        "cli-test",
    )
    assert code == 0 and submitted["state"] == "RECEIVED"
    request = submitted["requestId"]
    code, queried = invoke(tmp_path, monkeypatch, capsys, "get", request)
    assert code == 0 and queried == submitted
    code, cancelled = invoke(
        tmp_path, monkeypatch, capsys, "cancel", request, "--reason", "测试结束"
    )
    assert code == 0 and cancelled["state"] == "CANCELLED"
    code, history = invoke(tmp_path, monkeypatch, capsys, "history", request)
    assert code == 0 and [v["state"] for v in history] == ["RECEIVED", "CANCELLED"]


def test_cli_missing_key_blocks_at_execution_without_spend(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    _, view = invoke(
        tmp_path,
        monkeypatch,
        capsys,
        "submit",
        "--description",
        "学习卡片",
        "--idempotency-key",
        "cli-blocked",
    )
    code, blocked = invoke(tmp_path, monkeypatch, capsys, "advance", view["requestId"])
    assert code == 2 and blocked["state"] == "BLOCKED_ENVIRONMENT"
    assert blocked["errorCode"] == "MISSING_API_KEY" and blocked["modelCallsReserved"] == 0
