import asyncio
import os
import signal
import subprocess
import sys
from contextlib import nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal

from opencard.contracts.ports import CancellationToken

from .types import ProcessOutcome

_WINDOWS_LAUNCHER = Path(__file__).resolve().with_name("windows_job.py")


def windows_job_available(env: dict[str, str]) -> bool:
    try:
        return (
            subprocess.run(
                [sys.executable, "-I", str(_WINDOWS_LAUNCHER), "--probe"],
                env=env,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=5,
            ).returncode
            == 0
        )
    except (OSError, subprocess.TimeoutExpired):
        return False


class LocalProcessRunner:
    execution_kind: Literal["tool", "test"] = "tool"

    @staticmethod
    async def _stop(process: asyncio.subprocess.Process) -> None:
        if sys.platform == "win32":
            # Closing the launcher's job handle on exit terminates its descendants.
            try:
                process.kill()
            except ProcessLookupError:
                pass
        else:
            try:
                os.killpg(process.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            await asyncio.sleep(0.1)
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        await process.wait()

    async def run(
        self,
        command: list[str],
        cwd: Path,
        env: dict[str, str],
        log: Path,
        timeout: float,
        cancellation: CancellationToken | None,
    ) -> ProcessOutcome:
        windows = sys.platform == "win32"
        if not windows and os.name != "posix":
            return ProcessOutcome(None, False, "UNSUPPORTED_PLATFORM")
        if cancellation and cancellation.is_cancelled():
            return ProcessOutcome(None, False, "CANCELLED")
        try:
            state = TemporaryDirectory(prefix="opencard-job-") if windows else nullcontext(None)
            with state as state_dir, log.open("ab") as stream:
                started = Path(state_dir) / "started" if state_dir is not None else None
                argv = (
                    [sys.executable, "-I", str(_WINDOWS_LAUNCHER), str(started), *command]
                    if started is not None
                    else command
                )
                process = await asyncio.create_subprocess_exec(
                    *argv,
                    cwd=cwd,
                    env=env,
                    stdout=stream,
                    stderr=asyncio.subprocess.STDOUT,
                    start_new_session=not windows,
                )
                try:
                    deadline = asyncio.get_running_loop().time() + timeout
                    while process.returncode is None:
                        reason = None
                        if cancellation and cancellation.is_cancelled():
                            reason = "CANCELLED"
                        if asyncio.get_running_loop().time() >= deadline:
                            reason = "BUILD_TIMEOUT"
                        if log.stat().st_size > 16 * 1024 * 1024:
                            reason = "BUILD_LOG_LIMIT"
                        if reason:
                            await self._stop(process)
                            executed = started is None or started.is_file()
                            return ProcessOutcome(
                                process.returncode if executed else None, executed, reason
                            )
                        await asyncio.sleep(0.05)
                    if started is not None and not started.is_file():
                        return ProcessOutcome(None, False, "TOOL_START_FAILED")
                    return ProcessOutcome(process.returncode, True)
                except (asyncio.CancelledError, OSError):
                    await self._stop(process)
                    raise
        except OSError:
            return ProcessOutcome(None, False, "TOOL_START_FAILED")
