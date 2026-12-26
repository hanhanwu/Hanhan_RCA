import json

import pytest

from rca.localize import prepare, validate
from rca.localization_report import card


def test_localization_input_and_memory_stages():
    turns = [dict(task="channel?", turn_id=1, final_response=["email"], expected_origin="hidden",
                  timeline=[dict(name="retail.memory_read", attributes=dict(
                      customer_id="private", storage={"value": "sms"}, retrieved={"value": "sms"},
                      value="email"))])]
    data = prepare(turns, "sms")
    assert "hidden" not in str(data) and "private" not in str(data)
    assert [e["stage"] for e in data["events"].values()] == [
        "Memory storage", "Memory retrieval", "Exposed memory"]
    assert data["actual"] != data["expected"]


def test_rank_links_and_validation():
    events = {"E1": dict(stage="Draft", path="turns[0].timeline[0]", value="Friday")}
    item = dict(location="E1", reason="<script>", evidence=["E1"])
    suspects = validate(json.dumps(dict(suspects=[item])), events)
    html = card("execution_01", dict(failed=True, requests=["When?"], events=events,
                                     actual="Friday", expected="Thursday", suspects=suspects), True)
    assert 'href="#execution_01-E1"' in html and 'id="execution_01-E1"' in html
    assert '<th>Rank reason</th><th>Evidence</th>' in html
    assert '<pre>Friday</pre>' in html and '<td><details>' not in html
    assert '#1</span></td><td>&lt;script&gt;</td><td><a' in html
    assert '<article' not in html
    assert "<script>" not in html
    for items in [[item, item], [dict(item, location="E2")], [dict(item, evidence=["E2"])]]:
        with pytest.raises(ValueError):
            validate(json.dumps(dict(suspects=items)), events)
