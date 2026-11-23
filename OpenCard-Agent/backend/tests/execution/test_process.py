import asyncio
import os
import sys
from types import SimpleNamespace

import pytest

from opencard.execution import process as process_module
from opencard.execution import windows_job
from opencard.execution.process import LocalProcessRunner

pytestmark = pytest.mark.skipif(
    os.name != "posix" and sys.platform != "win32", reason="No process tree adapter"
)


def test_real_subprocess_output_and_exit(tmp_path):
    log = tmp_path / "process.log"
    result = asyncio.run(
        LocalProcessRunner().run(
            [sys.executable, "-c", 'print("test-child"); raise SystemExit(7)'],
            tmp_path,
            dict(os.environ),
            log,
            5,
            None,
        )
    )
    assert result.executed and result.exit_code == 7
    assert "test-child" in log.read_text()


def test_real_timeout_stops_child(tmp_path):
    log = tmp_path / "timeout.log"
    result = asyncio.run(
        LocalProcessRunner().run(
            [sys.executable, "-c", 'import time; print("started", flush=True); time.sleep(10)'],
            tmp_path,
            dict(os.environ),
            log,
            1,
            None,
        )
    )
    assert result.executed and result.stop_reason == "BUILD_TIMEOUT"
    assert result.exit_code is not None


def test_token_cancellation_stops_running_child(tmp_path):
    class Token:
        cancelled = False

        def is_cancelled(self):
            return self.cancelled

    async def scenario():
        token = Token()
        log = tmp_path / "cancel.log"
        task = asyncio.create_task(
            LocalProcessRunner().run(
                [sys.executable, "-c", 'import time; print("started", flush=True); time.sleep(10)'],
                tmp_path,
                dict(os.environ),
                log,
                5,
                token,
            )
        )
        deadline = asyncio.get_running_loop().time() + 4
        while not log.is_file() or "started" not in log.read_text():
            assert not task.done() and asyncio.get_running_loop().time() < deadline
            await asyncio.sleep(0.02)
        token.cancelled = True
        return await task

    result = asyncio.run(scenario())
    assert result.executed and result.stop_reason == "CANCELLED"
    assert result.exit_code is not None


def test_start_failure_is_not_execution(tmp_path):
    result = asyncio.run(
        LocalProcessRunner().run(
            [str(tmp_path / "missing")],
            tmp_path,
            dict(os.environ),
            tmp_path / "missing.log",
            5,
            None,
        )
    )
    assert not result.executed and result.stop_reason == "TOOL_START_FAILED"


def test_timeout_stops_descendant_process(tmp_path):
    started = tmp_path / "grandchild-started"
    leaked = tmp_path / "should-not-exist"
    child = (
        f"import time; from pathlib import Path; Path({str(started)!r}).touch();"
        f"time.sleep(1.5); Path({str(leaked)!r}).touch()"
    )
    parent = (
        f"import subprocess,sys,time; subprocess.Popen([sys.executable,'-c',{child!r}]);"
        "time.sleep(10)"
    )

    async def scenario():
        result = await LocalProcessRunner().run(
            [sys.executable, "-c", parent],
            tmp_path,
            dict(os.environ),
            tmp_path / "group.log",
            1,
            None,
        )
        await asyncio.sleep(1.6)
        return result

    result = asyncio.run(scenario())
    assert result.stop_reason == "BUILD_TIMEOUT" and result.executed
    assert started.is_file() and not leaked.exists()


def test_windows_launcher_records_start_only_after_job_and_child_start(tmp_path, monkeypatch):
    def unavailable():
        raise OSError("Cannot create job")

    marker = tmp_path / "started"
    tool_output = tmp_path / "tool-output"
    command = [sys.executable, "-c", f"open({str(tool_output)!r},'w').close(); raise SystemExit(7)"]

    monkeypatch.setattr(windows_job, "_join_job", unavailable)
    assert windows_job.main([str(marker), *command]) == 1
    assert not marker.exists() and not tool_output.exists()

    monkeypatch.setattr(windows_job, "_join_job", lambda: None)
    assert windows_job.main(["--probe"]) == 0
    assert windows_job.main([str(marker), str(tmp_path / "missing.exe")]) == 1
    assert not marker.exists()
    assert windows_job.main([str(marker), *command]) == 7
    assert marker.is_file() and tool_output.is_file()


@pytest.mark.parametrize("starts_tool", [False, True])
def test_windows_runner_uses_start_receipt(tmp_path, monkeypatch, starts_tool):
    launcher = tmp_path / "launcher.py"
    launcher.write_text(
        "import sys\nfrom pathlib import Path\n"
        + ("Path(sys.argv[1]).touch()\n" if starts_tool else "")
        + "raise SystemExit(7)\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(
        process_module, "sys", SimpleNamespace(platform="win32", executable=sys.executable)
    )
    monkeypatch.setattr(process_module, "_WINDOWS_LAUNCHER", launcher)
    result = asyncio.run(
        LocalProcessRunner().run(
            [sys.executable],
            tmp_path,
            dict(os.environ),
            tmp_path / "launch-receipt.log",
            5,
            None,
        )
    )
    assert result.executed == starts_tool
    assert result.exit_code == (7 if starts_tool else None)
    assert result.stop_reason == (None if starts_tool else "TOOL_START_FAILED")
