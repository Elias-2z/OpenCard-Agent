"""Bounded App rendering of an accepted workflow series; never invent readings."""

from opencard.contracts import CardSpec
from opencard.generation.trend import chart_path, valid_series

TREND_HINT = (
    "\nApp折线卡展示静态单序列。保留用户标题、单位、时间顺序、小数与缺测，"
    "数列使用record_list，itemFields为label:string、value:number(nullable=true)。"
    "2×2展示末次记录，2×4和4×4展示折线。不得补造数据。"
)


def trend_preview(card: CardSpec) -> dict[str, object] | None:
    candidates = [
        field
        for field in card.data.fields
        if field.type == "record_list"
        and valid_series(field, card.data.sample.get(field.id))
        and chart_path(card.data.sample[field.id])
    ]
    if len(candidates) != 1 or card.actions or len(card.title) > 24:
        return None
    field = candidates[0]
    points = card.data.sample[field.id]
    assert isinstance(points, list)
    if any(len(point["label"]) > 12 for point in points):
        return None
    # Preserve all other 4x4 information rather than silently dropping it.
    wanted = {
        key
        for item in card.information
        if "4x4" in item.required_in
        for key in item.field_ids
        if key != field.id
    }
    details = []
    for other in card.data.fields:
        if other.id not in wanted:
            continue
        value = card.data.sample.get(other.id)
        if not isinstance(value, (str, int, float)) or isinstance(value, bool):
            return None
        text = f"{other.label}：{value}"
        if len(text) > 48:
            return None
        details.append(text)
    if wanted - {item.id for item in card.data.fields} or len(details) > 3:
        return None
    return {
        "title": card.title,
        "unit": field.unit,
        "points": points,
        "sourceLabel": card.data.source.freshness_label,
        "details": details,
    }
