from rca import anomalies, jsonl
from rca.trace_compare import rank_rows
from tests.test_trace_compare import lookup


def test_before_deduplication_and_top_three():
    case = lookup(order="73", draft="Friday")
    case["events"]["E3"]["value"]["result"] = "Order 87 expected Monday."
    case["events"]["E4"]["value"]["tool_messages"][0]["content"] = ""
    case["events"]["E5"]["value"] = "Order 73 expected Friday."
    rows = anomalies.extract(case)
    assert len({r["event_id"] for r in rows}) > 3
    assert len([r for r in rows if r["event_id"] == "E5"]) == 2
    assert len(rank_rows(rows)) == 3
    assert rows == anomalies.extract(dict(case, expected="hidden", failed=True, findings=[]))


def test_cache_including_empty_and_changed_inputs(tmp_path, monkeypatch):
    name = "execution_01"
    case = lookup()
    def load():
        cache = anomalies.Cache(tmp_path)
        rows = cache.get(name, case)
        cache.save()
        return rows

    assert load() == []
    path = anomalies.Cache(tmp_path).path
    assert next(jsonl.read(path))["anomalies"] == []
    case["events"]["E6"]["value"]["passed"] = False
    case["events"]["E5"]["value"] = "Friday"
    rows = load()
    assert rows[0]["feature"] == "draft_contradiction" and rows[0]["rejected"]
    assert not rank_rows(rows)
    monkeypatch.setattr(anomalies, "VERSION", "new")
    assert load() == rows
    assert next(jsonl.read(path))["extractor_version"] == "new"
    monkeypatch.setattr(anomalies, "extract", lambda _: 1 / 0)
    assert load() == rows
