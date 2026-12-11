"""Task orchestration and SDK-independent evidence tools."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .service import LocalTaskService as LocalTaskService

__all__ = ["LocalTaskService"]


def __getattr__(name: str) -> type[LocalTaskService]:
    if name == "LocalTaskService":
        # Offline tools can import this package without loading the task lock.
        from .service import LocalTaskService

        return LocalTaskService
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
