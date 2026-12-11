"""The bounded 2x4 prototype uses two equally wide text columns."""

from opencard.contracts.layout import Column, Row, Text


def two_zone_columns(root: Row) -> tuple[Column, Column] | None:
    if len(root.children) != 2 or root.style is not None:
        return None
    left, right = root.children
    if not isinstance(left, Column) or not isinstance(right, Column):
        return None
    if any(
        not column.children or any(not isinstance(node, Text) for node in column.children)
        for column in (left, right)
    ):
        return None
    return left, right
