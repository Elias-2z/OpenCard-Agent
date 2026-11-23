import asyncio
import json
import zipfile
from pathlib import Path
from typing import Literal

import pytest

from opencard.contracts.internal import (
    RunContext,
    ToolchainConfig,
    ToolchainProbe,
)
from opencard.execution import HvigorBuildRunner
from opencard.execution.types import ProcessOutcome
from opencard.generation import generate_project, verify_snapshot

ROOT = Path(__file__).resolve().parents[3]
FIXTURE = ROOT / "backend/tests/fixtures/smoke_static_2x2"


@pytest.fixture
def snapshot(tmp_path):
    return generate_project(
        FIXTURE / "card-spec.json",
        FIXTURE / "layout-spec.json",
        ROOT / "examples/baseline-card",
        ROOT / "schemas/examples/v0.1/source-manifest.json",
        tmp_path / "source",
    )


def write_hap(workspace, mode):
    hap = workspace / "entry/build/default/outputs/default/entry-default-unsigned.hap"
    hap.parent.mkdir(parents=True)
    forms = (workspace / "entry/src/main/resources/base/profile/form_config.json").read_bytes()
    bundle = json.loads((workspace / "AppScope/app.json5").read_text())["app"]["bundleName"]
    app = dict(
        compileSdkType="OpenHarmony",
        compileSdkVersion="6.0.0.47",
        minAPIVersion=20,
        targetAPIVersion=20,
        bundleName=bundle,
    )
    if mode == "wrong_sdk":
        app["compileSdkType"] = "HarmonyOS"
    module = {
        "extensionAbilities": [
            {
                "type": "form",
                "metadata": [{"name": "ohos.extension.form", "resource": "$profile:form_config"}],
            }
        ]
    }
    if mode == "no_form":
        module["extensionAbilities"] = []
    if mode == "bad_zip":
        hap.write_bytes(b"not zip")
        return
    with zipfile.ZipFile(hap, "w") as z:
        z.writestr("module.json", json.dumps({"app": app, "module": module}))
        z.writestr("resources/base/profile/form_config.json", forms)
        if mode != "no_bytecode":
            z.writestr("ets/widgets.abc", b"fake-test-bytecode")
    if mode == "source_mutation":
        (workspace / "entry/src/main/ets/pages/Index.ets").write_text("changed")


class FakeProcess:
    execution_kind: Literal["tool", "test"] = "test"

    def __init__(self, mode):
        self.mode = mode
        self.calls = []

    async def run(self, command, cwd, env, log, timeout, cancellation):
        self.calls.append((command, cwd, env, timeout))
        with log.open("a") as f:
            f.write("TEST adapter output\n")
        if self.mode == "timeout":
            return ProcessOutcome(-15, True, "BUILD_TIMEOUT")
        if self.mode == "start_failure":
            return ProcessOutcome(None, False, "TOOL_START_FAILED")
        if self.mode == "exit_failure":
            return ProcessOutcome(1, True)
        if self.mode != "no_hap":
            write_hap(cwd, self.mode)
        return ProcessOutcome(0, True)


class TestRunner(HvigorBuildRunner):
    __test__ = False

    def probe(self, config):
        return ToolchainProbe(available=True, versions={}, issues=[])


def invoke(snapshot, tmp_path, mode="valid", run=None):
    fake = FakeProcess(mode)
    runner = TestRunner(verify_snapshot, fake)
    obs = asyncio.run(
        runner.build(
            snapshot,
            ToolchainConfig(tmp_path / "deveco", tmp_path / "sdk"),
            run or RunContext("test_build", tmp_path / "run"),
        )
    )
    return obs, fake


def test_valid_build_is_explicitly_a_test(snapshot, tmp_path, monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-only-parent-key")
    obs, fake = invoke(snapshot, tmp_path)
    assert obs.status == "PASS" and obs.execution_kind == "test"
    assert obs.compiler_executed and obs.exit_code == 0
    assert obs.hap_sha256 and obs.log_sha256
    assert "--no-daemon" in fake.calls[0][0]
    assert "--no-incremental" in fake.calls[0][0]
    assert fake.calls[0][1] != snapshot.path
    assert "DEEPSEEK_API_KEY" not in fake.calls[0][2]
    verify_snapshot(snapshot)
    assert not (snapshot.path / "local.properties").exists()
    assert (tmp_path / "run/build-report.json").is_file()


@pytest.mark.parametrize(
    "mode,code",
    [
        ("no_hap", "HAP_MISSING"),
        ("bad_zip", "INVALID_HAP"),
        ("wrong_sdk", "INVALID_HAP"),
        ("no_form", "INVALID_HAP"),
        ("no_bytecode", "INVALID_HAP"),
        ("source_mutation", "SOURCE_HASH_MISMATCH"),
        ("exit_failure", "BUILD_FAILED"),
    ],
)
def test_exit_zero_is_not_enough(snapshot, tmp_path, mode, code):
    obs, _ = invoke(snapshot, tmp_path, mode)
    assert obs.status == "FAIL" and obs.hap_path is None
    assert code in {i.code for i in obs.issues}


@pytest.mark.parametrize("mode", ["timeout", "start_failure"])
def test_environment_blocks(snapshot, tmp_path, mode):
    obs, _ = invoke(snapshot, tmp_path, mode)
    assert obs.status == "BLOCKED"


def test_old_source_output_is_not_reused(snapshot, tmp_path):
    write_hap(snapshot.path, "valid")
    obs, _ = invoke(snapshot, tmp_path, "no_hap")
    assert obs.status == "FAIL"
    assert not (
        obs.workspace / "entry/build/default/outputs/default/entry-default-unsigned.hap"
    ).exists()


def test_missing_toolchain_never_invokes_compiler(snapshot, tmp_path):
    fake = FakeProcess("valid")
    obs = asyncio.run(
        HvigorBuildRunner(verify_snapshot, fake).build(
            snapshot,
            ToolchainConfig(tmp_path / "missing", tmp_path / "missing-sdk"),
            RunContext("blocked_build", tmp_path / "run"),
        )
    )
    assert obs.status == "BLOCKED" and not obs.compiler_executed
    assert not fake.calls


def test_cancelled_and_expired_requests_do_not_start(snapshot, tmp_path):
    class Cancelled:
        def is_cancelled(self):
            return True

    for _number, run in enumerate(
        [
            RunContext("cancelled", tmp_path / "cancel", Cancelled()),
            RunContext("expired", tmp_path / "expired", deadline_monotonic=0),
        ]
    ):
        obs, fake = invoke(snapshot, tmp_path, run=run)
        assert obs.status == "BLOCKED" and not fake.calls


def test_source_mutation_before_build_is_rejected(snapshot, tmp_path):
    (snapshot.path / "entry/src/main/ets/pages/Index.ets").write_text("tamper")
    obs, fake = invoke(snapshot, tmp_path)
    assert obs.status == "FAIL" and not fake.calls


def test_probe_accepts_only_pinned_versions(tmp_path, monkeypatch):
    from subprocess import CompletedProcess

    contents = tmp_path / "deveco"
    hvigor = contents / "tools/hvigor/hvigor/package.json"
    hvigor.parent.mkdir(parents=True)
    hvigor.write_text('{"version":"6.23.7"}')
    entry = contents / "tools/hvigor/bin/hvigorw.js"
    entry.parent.mkdir(parents=True)
    entry.write_text("test")
    sdk = tmp_path / "sdk"
    for component in ("ets", "js", "native", "previewer", "toolchains"):
        p = sdk / "20" / component / "oh-uni-package.json"
        p.parent.mkdir(parents=True)
        p.write_text('{"apiVersion":20,"version":"6.0.0.47","releaseType":"Beta1"}')
    monkeypatch.setattr(
        "opencard.execution.hvigor.subprocess.run",
        lambda *a, **k: CompletedProcess(
            [],
            0,
            "v18.20.1"
            if Path(a[0][0]).name in ("node", "node.exe")
            else 'openjdk version "21.0.8"',
            "",
        ),
    )
    monkeypatch.setattr("opencard.execution.hvigor.windows_job_available", lambda env: True)
    runner = HvigorBuildRunner(verify_snapshot)
    assert runner.probe(ToolchainConfig(contents, sdk)).available
    (sdk / "20/ets/oh-uni-package.json").write_text('{"apiVersion":23,"version":"other"}')
    assert not runner.probe(ToolchainConfig(contents, sdk)).available


def test_output_directory_cannot_overwrite_user_files(snapshot, tmp_path):
    from opencard.contracts import serialize_contract
    from opencard.contracts.internal import PortError

    marker = tmp_path / "run/user.txt"
    marker.parent.mkdir()
    marker.write_text("keep")
    with pytest.raises(PortError):
        invoke(snapshot, tmp_path)
    assert marker.read_text() == "keep"
    assert serialize_contract(snapshot.manifest)


def test_output_cannot_be_within_source(snapshot, tmp_path):
    from opencard.contracts.internal import PortError

    with pytest.raises(PortError):
        invoke(snapshot, tmp_path, run=RunContext("unsafe", snapshot.path / "build-run"))
    assert not (snapshot.path / "build-run").exists()
