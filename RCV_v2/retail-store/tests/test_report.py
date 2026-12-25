import pytest

from rca.report import compare, finding


def test_review_order_and_missing_review():
    labels = {"draft_review": ["fail", "pass"]}
    actual = [{"check": "draft_review", "status": s} for s in ("fail", "pass")]
    assert [e for _, e, _ in compare(labels, actual, "check")] == ["fail", "pass"]
    with pytest.raises(ValueError):
        list(compare(labels, actual[:1], "check"))


@pytest.mark.parametrize("status", ["pass", "fail", "not_applicable", "unverifiable"])
def test_only_actual_failures_are_red(status):
    html = finding("intent", dict(status=status, evidence=["<ref>"], reason="<script>"))
    assert ("finding red" in html) == (status == "fail")
    assert "&lt;script&gt;" in html and "&lt;ref&gt;" in html
