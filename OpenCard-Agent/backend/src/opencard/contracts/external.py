"""Developer-facing input. CardSpec remains the generator contract."""

from typing import Literal

from pydantic import Field, JsonValue

from .base import Contract, Size, Theme

EXTERNAL_PROGRESS_ID = "external_progress"
EXTERNAL_SNAPSHOT_LABEL = "开发者静态样例"


class ExternalField(Contract):
    id: str | None = Field(default=None, pattern=r"^[a-z][a-z0-9_-]{0,63}$")
    label: str | None = Field(default=None, min_length=1, max_length=80)
    type: (
        Literal[
            "string", "integer", "number", "boolean", "series", "schedule", "array", "checklist"
        ]
        | None
    ) = None
    description: str | None = Field(default=None, max_length=240)
    unit: str | None = Field(default=None, min_length=1, max_length=16)
    nullable: bool = False
    required_in: list[Size] = Field(default_factory=list, max_length=3)


class ExternalProgress(Contract):
    value: str = Field(min_length=1, max_length=300)
    total: str = Field(min_length=1, max_length=300)
    label: str = Field(min_length=1, max_length=80)
    unit: str | None = Field(default=None, min_length=1, max_length=16)


class ExternalRequest(Contract):
    version: Literal[1] = 1
    data_policy: Literal["synthetic_or_redacted"]
    source: str = Field(min_length=1, max_length=80)
    description: str = Field(min_length=1, max_length=8000)
    title: str | None = Field(default=None, min_length=1, max_length=80)
    data: dict[str, JsonValue] = Field(min_length=1, max_length=32)
    sizes: list[Size] = Field(default=["2x2"], min_length=1, max_length=3)
    fields: dict[str, ExternalField] = Field(default_factory=dict, max_length=32)
    theme: Theme | None = None
    constraints: list[str] = Field(default_factory=list, max_length=8)
    progress: ExternalProgress | None = None
