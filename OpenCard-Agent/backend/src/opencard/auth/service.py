"""Salted password verification, revocable sessions and persistent attempt budgets."""

import hashlib
import secrets
import sqlite3
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher

from .storage import checked_file, transaction
from .types import AuthError, Credentials, User, timestamp

SESSION_SECONDS = 24 * 60 * 60


class AuthService:
    def __init__(self, path: Path, clock: Callable[[], float] = time.time):
        self.path, self.clock = checked_file(path), clock
        self.passwords = PasswordHash(
            (Argon2Hasher(memory_cost=19456, time_cost=2, parallelism=1),)
        )
        self._slots = threading.BoundedSemaphore(2)
        self._dummy = self.passwords.hash(secrets.token_urlsafe(32))
        with transaction(self.path) as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version not in (0, 1):
                raise ValueError("Unsupported account database version")
            db.execute("""CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY, username TEXT NOT NULL, username_key TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL, status TEXT NOT NULL, created_at REAL NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS sessions (
                token_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id),
                created_at REAL NOT NULL, expires_at REAL NOT NULL, revoked_at REAL)""")
            db.execute("CREATE INDEX IF NOT EXISTS session_user ON sessions(user_id,expires_at)")
            db.execute("""CREATE TABLE IF NOT EXISTS rate_buckets (
                scope TEXT NOT NULL, subject_hash TEXT NOT NULL, window_start INTEGER NOT NULL,
                attempts INTEGER NOT NULL, PRIMARY KEY(scope,subject_hash,window_start))""")
            db.execute("PRAGMA user_version=1")

    @contextmanager
    def _hash_slot(self) -> Iterator[None]:
        if not self._slots.acquire(blocking=False):
            raise AuthError("AUTH_BUSY", 429, 1)
        try:
            yield
        finally:
            self._slots.release()

    def _limit(self, scopes: list[tuple[str, str, int, int]]) -> None:
        now = int(self.clock())
        retry = 0
        with transaction(self.path) as db:
            db.execute("DELETE FROM rate_buckets WHERE window_start < ?", (now - 7200,))
            for scope, subject, seconds, limit in scopes:
                start = now // seconds * seconds
                hashed = hashlib.sha256(subject.encode()).hexdigest()
                db.execute(
                    "INSERT INTO rate_buckets VALUES (?,?,?,1) ON CONFLICT "
                    "(scope,subject_hash,window_start) DO UPDATE SET attempts=attempts+1",
                    (scope, hashed, start),
                )
                count = db.execute(
                    "SELECT attempts FROM rate_buckets WHERE scope=? AND subject_hash=? "
                    "AND window_start=?",
                    (scope, hashed, start),
                ).fetchone()[0]
                if count > limit:
                    retry = max(retry, start + seconds - now)
        if retry:
            raise AuthError("RATE_LIMITED", 429, retry)

    def register(self, credentials: Credentials, ip: str) -> User:
        self._limit([("register", ip, 3600, 10)])
        with self._hash_slot():
            hashed = self.passwords.hash(credentials.password)
        user = User("usr_" + uuid4().hex, credentials.username, self.clock())
        try:
            with transaction(self.path) as db:
                db.execute(
                    "INSERT INTO users VALUES (?,?,?,?,?,?)",
                    (
                        user.id,
                        user.username,
                        user.username.lower(),
                        hashed,
                        "active",
                        user.created_at,
                    ),
                )
        except sqlite3.IntegrityError:
            raise AuthError("USERNAME_TAKEN", 409) from None
        return user

    def login(self, credentials: Credentials, ip: str) -> dict[str, object]:
        self._limit(
            [
                ("login_ip", ip, 300, 30),
                ("login_user", credentials.username.lower(), 300, 10),
            ]
        )
        with transaction(self.path) as db:
            row = db.execute(
                "SELECT id,username,created_at,password_hash,status "
                "FROM users WHERE username_key=?",
                (credentials.username.lower(),),
            ).fetchone()
        with self._hash_slot():
            valid = self.passwords.verify(credentials.password, row[3] if row else self._dummy)
        if not row or not valid or row[4] != "active":
            raise AuthError("INVALID_CREDENTIALS")
        now, token = self.clock(), secrets.token_urlsafe(32)
        with transaction(self.path) as db:
            active = db.execute("SELECT status FROM users WHERE id=?", (row[0],)).fetchone()
            if not active or active[0] != "active":
                raise AuthError("INVALID_CREDENTIALS")
            db.execute(
                "INSERT INTO sessions VALUES (?,?,?,?,NULL)",
                (
                    self._token_hash(token),
                    row[0],
                    now,
                    now + SESSION_SECONDS,
                ),
            )
        return {
            "accessToken": token,
            "tokenType": "Bearer",
            "expiresAt": timestamp(now + SESSION_SECONDS),
            "user": User(row[0], row[1], row[2]).public(),
        }

    @staticmethod
    def _token_hash(token: str) -> str:
        return hashlib.sha256(token.encode()).hexdigest()

    def authenticate(self, token: str) -> User:
        if len(token) != 43 or not token.isascii():
            raise AuthError("UNAUTHENTICATED")
        with transaction(self.path) as db:
            row = db.execute(
                "SELECT u.id,u.username,u.created_at FROM sessions s "
                "JOIN users u ON u.id=s.user_id "
                "WHERE s.token_hash=? AND s.expires_at>? AND s.revoked_at IS NULL "
                "AND u.status='active'",
                (self._token_hash(token), self.clock()),
            ).fetchone()
        if not row:
            raise AuthError("UNAUTHENTICATED")
        return User(row[0], row[1], row[2])

    def logout(self, token: str) -> None:
        self.authenticate(token)
        with transaction(self.path) as db:
            db.execute(
                "UPDATE sessions SET revoked_at=? WHERE token_hash=?",
                (
                    self.clock(),
                    self._token_hash(token),
                ),
            )
