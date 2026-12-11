"""Local process boundary; injected test adapters must identify themselves as test."""

from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Protocol

from opencard.contracts.internal import CancellationToken
from opencard.contracts.internal import RunContext as RunContext


@dataclass(frozen=True)
class ProcessOutcome:
    exit_code: int | None
    executed: bool
    stop_reason: str | None = None


class ProcessRunner(Protocol):
    execution_kind: Literal["tool", "test"]

    async def run(
        self,
        command: list[str],
        cwd: Path,
        env: dict[str, str],
        log: Path,
        timeout: float,
        cancellation: CancellationToken | None,
    ) -> ProcessOutcome: ...
