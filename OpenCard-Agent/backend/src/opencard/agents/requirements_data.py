"""Convert model-owned static entries to the published CardSpec data shape."""

from typing import Literal

from pydantic import Field, JsonValue, field_validator
from pydantic_core import PydanticCustomError

from opencard.contracts.base import Contract
from opencard.contracts.diagnostics import ContractDiagnostic
from opencard.contracts.internal import PortError
from opencard.generation.timeline import EVENT_FIELDS
from opencard.generation.trend import POINT_FIELDS


class StaticSource(Contract):
    mode: Literal["sample", "inline"]
    refresh: Literal["none"]
    freshness_label: str = Field(min_length=1, max_length=4096)


class SeriesPoint(Contract):
    label: str
    value: int | float | None


class ScheduleEvent(Contract):
    time: str | None
    event: str


class StaticEntry(Contract):
    id: str = Field(pattern=r"^[a-z][a-z0-9_-]{0,63}$")
    label: str = Field(min_length=1, max_length=4096)
    value: str | list[SeriesPoint] | list[ScheduleEvent]
    unit: str | None = None

    @field_validator("value", mode="before")
    @classmethod
    def check_value_shape(cls, value: JsonValue) -> JsonValue:
        if not isinstance(value, (str, list)):
            raise PydanticCustomError("string_type", "Expected text or an ordered numeric series")
        return value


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
            if isinstance(entry.value, str):
                fields.append(
                    {"id": entry.id, "label": entry.label, "type": "string", "nullable": False}
                )
                sample[entry.id] = entry.value
            else:
                columns = (
                    EVENT_FIELDS
                    if entry.value and isinstance(entry.value[0], ScheduleEvent)
                    else POINT_FIELDS
                )
                fields.append(
                    {
                        "id": entry.id,
                        "label": entry.label,
                        "type": "record_list",
                        "nullable": False,
                        **({"unit": entry.unit} if entry.unit is not None else {}),
                        "itemFields": [
                            {"id": key, "label": label, "type": kind, "nullable": nullable}
                            for key, label, kind, nullable in columns
                        ],
                    }
                )
                sample[entry.id] = [point.model_dump(mode="json") for point in entry.value]
        return {
            "source": self.source.model_dump(mode="json", by_alias=True),
            "fields": fields,
            "sample": sample,
            "derived": [],
            "assets": [],
        }
