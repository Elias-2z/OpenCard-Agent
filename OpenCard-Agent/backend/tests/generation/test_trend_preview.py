import json
from pathlib import Path

from opencard.contracts import CardSpec
from opencard.trend_preview import trend_preview


def card():
    source = Path(__file__).parents[1] / "fixtures/final_acceptance/trend-c.json"
    payload = json.loads(source.read_text(encoding="utf-8"))["fixedResponses"][0]["payload"]
    payload.update(
        schemaVersion="0.1.0",
        cardId="trend_test",
        revision=1,
        locale="zh-CN",
        timezone="Asia/Shanghai",
        capabilityProfileRef={
            "artifactId": "profile",
            "kind": "capability_profile",
            "revision": 1,
            "path": "profile.json",
            "sha256": "0" * 64,
            "schemaVersion": "0.1.0",
        },
    )
    return CardSpec.model_validate(payload)


def test_accepted_series_preserves_missing_decimal_order_and_required_details():
    original = card()
    result = trend_preview(original)
    assert result is not None
    assert [point["value"] for point in result["points"]] == [19.5, 20, None, 20.5, 21]
    assert result["unit"] == "℃"
    assert result["points"][2]["label"] == "周三"
    assert any("21" in text for text in result["details"])
    assert original.data.sample["temp_series"][2]["value"] is None


def test_incompatible_or_ambiguous_series_is_rejected_without_fabrication():
    original = card()
    original.data.sample["temp_series"][3]["value"] = None
    original.data.sample["temp_series"][4]["value"] = None
    assert trend_preview(original) is None
    original = card()
    duplicate = original.data.fields[1].model_copy(update={"id": "other_series"})
    original.data.fields.append(duplicate)
    original.data.sample["other_series"] = original.data.sample["temp_series"]
    assert trend_preview(original) is None
