from opencard.generation.trend import chart_path, chart_requested, trend_cells


def test_change_intent_selects_chart_unless_user_asks_for_text():
    assert chart_requested("横卡和大卡看五天的变化", "保留五天的读数")
    assert not chart_requested("看五天的变化，不要折线", "保留五天的读数")


def test_chinese_dates_share_month_and_keep_missing_position():
    rows = [
        {"label": "11月17日", "value": 2.5},
        {"label": "11月18日", "value": 3},
        {"label": "11月19日", "value": None},
        {"label": "11月20日", "value": 4.2},
    ]
    assert trend_cells(rows) == (
        "11月",
        [("17日", "2.5"), ("18日", "3"), ("19日", "—"), ("20日", "4.2")],
    )
    path = chart_path(rows)
    assert "M234.00" in path
    rows[-1]["label"] = "11月22日"
    assert not chart_path(rows)
