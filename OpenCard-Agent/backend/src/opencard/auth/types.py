from dataclasses import dataclass
from datetime import UTC, datetime

from pydantic import BaseModel, ConfigDict, field_validator


class AuthError(Exception):
    def __init__(self, code: str, status: int = 401, retry_after: int | None = None):
        self.code, self.status, self.retry_after = code, status, retry_after
        super().__init__(code)


def timestamp(value: float) -> str:
    return datetime.fromtimestamp(value, UTC).isoformat()


@dataclass(frozen=True)
class User:
    id: str
    username: str
    created_at: float

    def public(self) -> dict[str, str]:
        return {"id": self.id, "username": self.username, "createdAt": timestamp(self.created_at)}


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    username: str
    password: str

    @field_validator("username")
    @classmethod
    def valid_username(cls, value: str) -> str:
        import re

        value = value.strip()
        if not re.fullmatch(r"[a-zA-Z0-9_]{4,32}", value):
            raise ValueError("Invalid username")
        return value

    @field_validator("password")
    @classmethod
    def valid_password(cls, value: str) -> str:
        import unicodedata

        if (
            not 12 <= len(value) <= 128
            or len(value.encode("utf-8")) > 512
            or any(unicodedata.category(c).startswith("C") for c in value)
        ):
            raise ValueError("Invalid password")
        return value
