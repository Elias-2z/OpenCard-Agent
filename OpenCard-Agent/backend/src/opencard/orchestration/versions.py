"""Bounded, deterministic structural diff used by version comparison.

Only accepted JSON payloads of the same artifact kind are compared. The diff is
presentation data for humans and the future web layer; it never decides whether
a version passed validation or adaptation.
"""

from typing import Any

MAX_CHANGES = 200
SUMMARY_LIMIT = 80


def _summary(value: object) -> str:
    text = repr(value)
    return text if len(text) <= SUMMARY_LIMIT else text[: SUMMARY_LIMIT - 3] + "..."


def _push(changes: list[str], text: str, limit: int) -> bool:
    """Append one change; report ``True`` only when the change had to be dropped."""
    if len(changes) >= limit:
        return True
    changes.append(text)
    return False


def diff_json(left: Any, right: Any, *, limit: int = MAX_CHANGES) -> tuple[list[str], bool]:
    """Return ``(changes, truncated)`` with ``+`` added, ``-`` removed, ``~`` changed.

    Paths are JSON-pointer-like (``/variants/0/root/children/1/value/field``).
    Object keys are visited in sorted order so output is stable across runs.
    """
    changes: list[str] = []
    truncated = False

    def push(text: str) -> None:
        nonlocal truncated
        truncated = _push(changes, text, limit) or truncated

    def walk(a: Any, b: Any, path: str) -> None:
        if len(changes) >= limit:
            return
        if isinstance(a, dict) and isinstance(b, dict):
            for key in sorted(set(a) | set(b), key=str):
                child = f"{path}/{key}"
                if key not in b:
                    push(f"- {child}")
                elif key not in a:
                    push(f"+ {child}")
                else:
                    walk(a[key], b[key], child)
            return
        if isinstance(a, list) and isinstance(b, list):
            for index in range(min(len(a), len(b))):
                walk(a[index], b[index], f"{path}/{index}")
            for index in range(len(b), len(a)):
                push(f"- {path}/{index}")
            for index in range(len(a), len(b)):
                push(f"+ {path}/{index}")
            return
        if type(a) is not type(b):
            push(f"~ {path}: {type(a).__name__} -> {type(b).__name__}")
        elif a != b:
            push(f"~ {path}: {_summary(a)} -> {_summary(b)}")

    walk(left, right, "")
    return changes, truncated
