"""Synthetic tool metadata/process replies; these are not real SDK build evidence."""

import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from opencard.contracts.internal import ToolchainConfig
from opencard.execution.doctor import inspect_environment, main


@pytest.fixture
def tools(tmp_path, monkeypatch):
    contents, sdk = tmp_path / "deveco", tmp_path / "sdk"
    for relative, value in (
        ("tools/hvigor/hvigor/package.json", '{"version":"6.23.7"}'),
        ("tools/hvigor/bin/hvigorw.js", "fixture-only"),
    ):
        path = contents / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value)
    for component in ("ets", "js", "native", "previewer", "toolchains"):
        path = sdk / "20" / component / "oh-uni-package.json"
        path.parent.mkdir(parents=True)
        path.write_text('{"apiVersion":20,"version":"6.0.0.47","releaseType":"Beta1"}')
    calls = []

    def version(command, **kwargs):
        calls.append((command, kwargs))
        return subprocess.CompletedProcess(
            command,
            0,
            "v18.20.1"
            if Path(command[0]).name in ("node", "node.exe")
            else 'openjdk version "21.0.8"',
            "",
        )

    monkeypatch.setattr("opencard.execution.hvigor.subprocess.run", version)
    monkeypatch.setattr("opencard.execution.hvigor.windows_job_available", lambda env: True)
    return ToolchainConfig(contents, sdk), calls


def test_doctor_reuses_probe_without_build_model_or_filesystem_changes(tools, monkeypatch):
    from opencard.agents import DeepSeekClient
    from opencard.execution import HvigorBuildRunner

    config, calls = tools

    def forbidden(*args, **kwargs):
        raise AssertionError("Must not start a build or construct a model client")

    monkeypatch.setattr(HvigorBuildRunner, "build", forbidden)
    monkeypatch.setattr(DeepSeekClient, "from_env", forbidden)
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    root = config.sdk_root.parent
    before = {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}
    report = inspect_environment(config)
    assert report.status == "PASS" and report.model_key_status == "NOT_CHECKED"
    assert report.toolchain.available and report.toolchain.versions["ets"] == "6.0.0.47"
    assert report.scope == "locked_source_build_prerequisites"
    assert {p: p.read_bytes() for p in root.rglob("*") if p.is_file()} == before
    assert len(calls) == 2
    assert [c[0][1:] for c in calls] == [["--version"], ["-version"]]
    assert all(c[1]["timeout"] == 5 for c in calls)
    assert all(
        getattr(report, name) == "NOT_RUN"
        for name in ("build_status", "model_request_status", "preview_status", "device_status")
    )


@pytest.mark.parametrize("node_path", ["tools/node/node.exe", "tools/node/bin/node.exe"])
@pytest.mark.parametrize("job_available", [True, False])
def test_doctor_checks_windows_runtimes_and_job_support(
    tools, monkeypatch, node_path, job_available
):
    config, calls = tools
    contents = config.deveco_contents
    for relative in (node_path, "jbr/bin/java.exe"):
        executable = contents / relative
        executable.parent.mkdir(parents=True, exist_ok=True)
        executable.touch()
    monkeypatch.setattr("opencard.execution.hvigor.sys", SimpleNamespace(platform="win32"))
    monkeypatch.setattr(
        "opencard.execution.hvigor.windows_job_available", lambda env: job_available
    )

    report = inspect_environment(config)

    assert report.status == ("PASS" if job_available else "BLOCKED")
    assert [issue.code for issue in report.issues] == (
        [] if job_available else ["WINDOWS_JOB_UNAVAILABLE"]
    )
    assert report.toolchain.versions["node"] == "v18.20.1"
    assert report.toolchain.versions["java"] == "21.0.8"
    assert [call[0] for call in calls] == [
        [str(contents / node_path), "--version"],
        [str(contents / "jbr/bin/java.exe"), "-version"],
    ]
    assert report.build_status == "NOT_RUN"


@pytest.mark.parametrize("key", ["", " \t\n"])
def test_explicit_required_key_blocks_missing_or_blank_without_spend(tools, monkeypatch, key):
    config, _ = tools
    monkeypatch.setenv("DEEPSEEK_API_KEY", key)
    report = inspect_environment(config, require_model_key=True)
    assert report.status == "BLOCKED" and report.model_key_status == "MISSING"
    assert [i.code for i in report.issues] == ["MISSING_API_KEY"]
    assert report.model_request_status == "NOT_RUN"


def test_present_key_is_never_printed_or_forwarded_to_runtime_probes(tools, monkeypatch):
    config, calls = tools
    stripped = {
        "DEEPSEEK_API_KEY": "fixture-secret-never-print",
        "NODE_OPTIONS": "fixture-startup-hook",
        "NODE_PATH": "fixture-search-path",
        "JAVA_TOOL_OPTIONS": "fixture-java-hook",
        "JDK_JAVA_OPTIONS": "fixture-jdk-hook",
    }
    for key, value in stripped.items():
        monkeypatch.setenv(key, value)
    report = inspect_environment(config, require_model_key=True)
    assert report.status == "PASS" and report.model_key_status == "PRESENT"
    raw = report.model_dump_json()
    assert all(value not in raw for value in stripped.values())
    assert all(not (set(kwargs["env"]) & set(stripped)) for _, kwargs in calls)
    assert all(os.environ[key] == value for key, value in stripped.items())
    assert report.model_request_status == "NOT_RUN"


@pytest.mark.parametrize("mutation", ["api", "sdk", "release", "hvigor", "entry", "json"])
def test_pinned_metadata_mismatch_or_missing_entry_blocks(tools, mutation):
    config, _ = tools
    path = config.sdk_root / "20/ets/oh-uni-package.json"
    data = json.loads(path.read_text())
    if mutation == "api":
        data["apiVersion"] = 23
    elif mutation == "sdk":
        data["version"] = "another SDK"
    elif mutation == "release":
        data["releaseType"] = "Release"
    elif mutation == "hvigor":
        (config.deveco_contents / "tools/hvigor/hvigor/package.json").write_text("{}")
    elif mutation == "entry":
        (config.deveco_contents / "tools/hvigor/bin/hvigorw.js").unlink()
    else:
        path.write_text("not JSON containing private details")
    if mutation in ("api", "sdk", "release"):
        path.write_text(json.dumps(data))
    report = inspect_environment(config)
    assert report.status == "BLOCKED" and not report.toolchain.available
    assert report.issues and "private details" not in report.model_dump_json()


@pytest.mark.parametrize("failure", ["version", "timeout", "unavailable"])
def test_runtime_failure_is_bounded_and_sanitized(tools, monkeypatch, failure):
    config, _ = tools

    def bad_runtime(command, **kwargs):
        if failure == "timeout":
            raise subprocess.TimeoutExpired(command, 5, output="private runtime output")
        if failure == "unavailable":
            raise OSError("private runtime error")
        return subprocess.CompletedProcess(command, 0, "wrong version private runtime output", "")

    monkeypatch.setattr("opencard.execution.hvigor.subprocess.run", bad_runtime)
    report = inspect_environment(config)
    assert report.status == "BLOCKED"
    assert [i.code for i in report.issues] == ["TOOL_UNAVAILABLE", "TOOL_UNAVAILABLE"]
    assert "private runtime" not in report.model_dump_json()


def test_unsupported_python_is_reported(tools, monkeypatch):
    config, _ = tools
    monkeypatch.setattr(sys, "version_info", (3, 13, 0))
    report = inspect_environment(config)
    assert report.status == "BLOCKED"
    assert "PYTHON_VERSION_UNSUPPORTED" in [i.code for i in report.issues]


def test_cli_missing_paths_returns_blocked_without_creating_any_files(
    tmp_path, monkeypatch, capsys
):
    contents, sdk = tmp_path / "missing-deveco", tmp_path / "missing-sdk"
    monkeypatch.setattr(
        sys, "argv", ["doctor", "--deveco-contents", str(contents), "--sdk-root", str(sdk)]
    )
    assert main() == 2
    report = json.loads(capsys.readouterr().out)
    assert report["status"] == "BLOCKED" and report["buildStatus"] == "NOT_RUN"
    assert report["modelKeyStatus"] == "NOT_CHECKED"
    assert not list(tmp_path.iterdir())


def test_cli_checks_key_only_when_explicitly_requested(tools, monkeypatch, capsys):
    config, _ = tools
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    argv = [
        "doctor",
        "--deveco-contents",
        str(config.deveco_contents),
        "--sdk-root",
        str(config.sdk_root),
    ]
    monkeypatch.setattr(sys, "argv", argv)
    assert main() == 0
    assert json.loads(capsys.readouterr().out)["modelKeyStatus"] == "NOT_CHECKED"
    monkeypatch.setattr(sys, "argv", [*argv, "--require-model-key"])
    assert main() == 2
    report = json.loads(capsys.readouterr().out)
    assert report["modelKeyStatus"] == "MISSING" and report["modelRequestStatus"] == "NOT_RUN"
