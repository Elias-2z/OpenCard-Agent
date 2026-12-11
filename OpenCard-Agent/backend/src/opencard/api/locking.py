"""Non-blocking OS locks held until the actual operation finishes."""

import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from opencard.auth.storage import checked_file
from opencard.auth.types import AuthError

if sys.platform == "win32":
    import msvcrt
else:
    import fcntl


@contextmanager
def exclusive(path: Path) -> Iterator[None]:
    with checked_file(path).open("a+b") as stream:
        try:
            if sys.platform == "win32":
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise AuthError("TASK_WORKER_BUSY", 429, 1) from None
        try:
            yield
        finally:
            if sys.platform == "win32":
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream, fcntl.LOCK_UN)
