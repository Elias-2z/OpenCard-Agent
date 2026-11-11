import asyncio
import os
import sys

import pytest

from opencard.execution.process import LocalProcessRunner

pytestmark = pytest.mark.skipif(os.name != "posix", reason="POSIX process groups required")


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
            0.2,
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
        task = asyncio.create_task(
            LocalProcessRunner().run(
                [sys.executable, "-c", "import time; time.sleep(10)"],
                tmp_path,
                dict(os.environ),
                tmp_path / "cancel.log",
                5,
                token,
            )
        )
        await asyncio.sleep(0.1)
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
    marker = tmp_path / "should-not-exist"
    child = (
        "import time; from pathlib import Path; time.sleep(0.7); Path("
        + repr(str(marker))
        + ').write_text("leaked")'
    )
    parent = (
        'import subprocess,sys,time; subprocess.Popen([sys.executable,"-c",'
        + repr(child)
        + "]); time.sleep(10)"
    )

    async def scenario():
        result = await LocalProcessRunner().run(
            [sys.executable, "-c", parent],
            tmp_path,
            dict(os.environ),
            tmp_path / "group.log",
            0.2,
            None,
        )
        await asyncio.sleep(0.8)
        return result

    result = asyncio.run(scenario())
    assert result.stop_reason == "BUILD_TIMEOUT" and not marker.exists()
