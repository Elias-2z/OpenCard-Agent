"""Convert model-owned static entries to the published CardSpec data shape."""

from typing import Literal

from pydantic import Field, JsonValue

from opencard.contracts.base import Contract
from opencard.contracts.diagnostics import ContractDiagnostic
from opencard.contracts.internal import PortError


class StaticSource(Contract):
    mode: Literal["sample", "inline"]
    refresh: Literal["none"]
    freshness_label: str = Field(min_length=1, max_length=4096)


class StaticEntry(Contract):
    id: str = Field(pattern=r"^[a-z][a-z0-9_-]{0,63}$")
    label: str = Field(min_length=1, max_length=4096)
    value: str


class RequirementsData(Contract):
    source: StaticSource
    entries: list[StaticEntry] = Field(min_length=1, max_length=32)

    def to_card_data(self) -> dict[str, JsonValue]:
        fields: list[JsonValue] = []
        sample: dict[str, JsonValue] = {}
        for index, entry in enumerate(self.entries):
            if entry.id in sample:
                raise PortError(
                    "DATA_TYPE_MISMATCH",
                    "Static entry IDs must be unique",
                    diagnostics=(
                        ContractDiagnostic("DUPLICATE_FIELD_ID", f"/data/entries/{index}/id"),
                    ),
                )
            fields.append(
                {"id": entry.id, "label": entry.label, "type": "string", "nullable": False}
            )
            sample[entry.id] = entry.value
        return {
            "source": self.source.model_dump(mode="json", by_alias=True),
            "fields": fields,
            "sample": sample,
            "derived": [],
            "assets": [],
        }
