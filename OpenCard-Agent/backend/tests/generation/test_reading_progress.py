import pytest

from opencard.generation.reading_progress import page_counts


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (" 80 / 200 页 ", ("80", "200")),
        ("80／200页", ("80", "200")),
        ("已读80页 / 全书200页", ("80", "200")),
        ("已读 80 页，共 200 页。", ("80", "200")),
        ("已经读了80页，全书共200页", ("80", "200")),
        ("读了 008 页，全书共 020 页", ("008", "020")),
        ("已读约80页，全书200页", None),
        ("已读80页，共0页", None),
        ("已读205页，全书200页", None),
        ("已读80页", None),
        ("已读第80页，全书200页", None),
        ("读到第80页，全书200页", None),
        ("本周已读80页，全书200页", None),
        ("已读80页，全书200页，另有附录20页", None),
        ("1000000000/1000000001页", None),
    ],
)
def test_page_counts_accepts_only_an_exact_read_count_and_positive_total(value, expected):
    assert page_counts(value) == expected
