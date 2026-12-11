"""Internal display constraints, separate from v0.1 Agent wire contracts."""

from typing import Literal

from pydantic import Field, field_validator, model_validator

from .base import Contract, Size


class TargetDisplayProfile(Contract):
    model_config = {**Contract.model_config, "frozen": True}
    profile_id: str = Field(min_length=1, max_length=128)
    revision: int = Field(ge=1)
    runtime_os: Literal["OpenHarmony", "HarmonyOS"]
    api_version: int = Field(ge=1)
    host: str = Field(min_length=1, max_length=128)
    size: Size
    width_vp: float = Field(gt=0, le=4096)
    height_vp: float = Field(gt=0, le=4096)
    unit: Literal["vp"] = "vp"
    provenance: Literal["sdk_previewer", "device_host", "synthetic"]
    evidence: str = Field(min_length=1, max_length=2048)

    @field_validator("profile_id", "host", "evidence")
    @classmethod
    def nonblank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Display identity and evidence cannot be blank")
        return value


class DisplayTargets(Contract):
    """Immutable target set with a bounded future preview matrix."""

    model_config = {**Contract.model_config, "frozen": True}
    sizes: tuple[Size, ...] = Field(min_length=1, max_length=3)
    profiles: tuple[TargetDisplayProfile, ...] = Field(min_length=1, max_length=32)
    data_case_ids: tuple[str, ...] = Field(min_length=1, max_length=32)
    max_cases: int = Field(default=32, ge=1, le=32)

    @model_validator(mode="after")
    def consistent(self) -> "DisplayTargets":
        if len(set(self.sizes)) != len(self.sizes):
            raise ValueError("Duplicate requested size")
        ids = [p.profile_id for p in self.profiles]
        if len(set(ids)) != len(ids):
            raise ValueError("Duplicate display profile ID")
        if {p.size for p in self.profiles} != set(self.sizes):
            raise ValueError("Profile sizes must equal requested sizes")
        if any(not name.strip() or len(name) > 128 for name in self.data_case_ids):
            raise ValueError("Data case IDs must be nonblank and at most 128 characters")
        if len(set(self.data_case_ids)) != len(self.data_case_ids):
            raise ValueError("Duplicate data case ID")
        if len(self.profiles) * len(self.data_case_ids) > self.max_cases:
            raise ValueError("Display matrix exceeds case budget")
        return self
