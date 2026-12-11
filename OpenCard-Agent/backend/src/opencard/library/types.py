from typing import Literal

from pydantic import Field

from opencard.contracts.base import ArtifactRef, Contract, Size

ZIP_LIMIT = 10 * 1024 * 1024
PNG_LIMIT = 5 * 1024 * 1024
METADATA_LIMIT = 8 * 1024 * 1024


class LibraryError(Exception):
    def __init__(self, code: str, status: int = 409):
        self.code, self.status = code, status
        super().__init__(code)


class Work(Contract):
    work_id: str = Field(pattern=r"^wrk_[a-f0-9]{32}$")
    request_id: str = Field(pattern=r"^req_[a-f0-9]{32}$")
    title: str
    description: str | None
    description_source: Literal["CAPTURED", "LEGACY_NORMALIZED", "UNAVAILABLE"]
    created_at: str
    sizes: list[Size]
    refs: dict[str, ArtifactRef]

    def public(self) -> dict[str, object]:
        return {
            "workId": self.work_id,
            "title": self.title,
            "description": self.description,
            "descriptionSource": self.description_source,
            "createdAt": self.created_at,
            "sizes": self.sizes,
            "buildStatus": "PASS",
        }
