"""Bounded structural diagnostics; never retain rejected values or messages."""

from collections.abc import Iterable
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class ContractDiagnostic:
    keyword: str
    location: str = "/"
    schema_location: str = "/"

    def as_dict(self) -> dict[str, str]:
        return asdict(self)


def safe_pointer(parts: Iterable[str | int], known: set[str]) -> str:
    # Model-controlled map keys and extra fields can contain credentials or PII.
    return "/" + "/".join(str(p) if isinstance(p, int) or p in known else "<key>" for p in parts)
