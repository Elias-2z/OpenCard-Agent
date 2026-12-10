"""Small SQLite transactions and checked local storage paths."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path


def directory(path: Path) -> Path:
    path = path.absolute()
    if any(p.is_symlink() for p in (path, *path.parents)):
        raise ValueError("Storage paths must not be symlinks")
    path.mkdir(parents=True, exist_ok=True)
    return path.resolve()


def checked_file(path: Path) -> Path:
    directory(path.parent)
    if any(Path(str(path) + suffix).is_symlink() for suffix in ("", "-wal", "-shm", "-journal")):
        raise ValueError("Storage control files must not be symlinks")
    return path


@contextmanager
def transaction(path: Path) -> Iterator[sqlite3.Connection]:
    checked_file(path)
    with closing(sqlite3.connect(path, timeout=5)) as db, db:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("BEGIN IMMEDIATE")
        yield db
