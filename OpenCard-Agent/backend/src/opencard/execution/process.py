import asyncio
import os
import signal
from pathlib import Path
from typing import Literal

from opencard.contracts.ports import CancellationToken

from .types import ProcessOutcome


class LocalProcessRunner:
    execution_kind: Literal["tool", "test"] = "tool"

    @staticmethod
    async def _stop(process: asyncio.subprocess.Process) -> None:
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
        if os.name != "posix":
            return ProcessOutcome(None, False, "UNSUPPORTED_PLATFORM")
        if cancellation and cancellation.is_cancelled():
            return ProcessOutcome(None, False, "CANCELLED")
        try:
            with log.open("ab") as stream:
                process = await asyncio.create_subprocess_exec(
                    *command,
                    cwd=cwd,
                    env=env,
                    stdout=stream,
                    stderr=asyncio.subprocess.STDOUT,
                    start_new_session=True,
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
                            return ProcessOutcome(process.returncode, True, reason)
                        await asyncio.sleep(0.05)
                    return ProcessOutcome(process.returncode, True)
                except asyncio.CancelledError:
                    await self._stop(process)
                    raise
        except OSError:
            return ProcessOutcome(None, False, "TOOL_START_FAILED")
