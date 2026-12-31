from math import sqrt

import pytest

from rca import anomalies, jsonl, localize, runs, statistical
from tests.test_trace_compare import lookup


def row(feature, event="E1"):
    return dict(event_id=event, feature=feature, evidence=[event], reason=feature)


def reference(name, *features):
    return dict(execution_id=name, extractor_version=anomalies.VERSION,
                anomalies=[row(feature) for feature in features])


def test_execution_counts_and_recoveries():
    data = [reference("a", "x", "x", "y"), reference("b"), reference("c", "x"), reference("d", "z")]
    stats = statistical.fit(data, dict(a="failed", b="failed", c="recovered", d="healthy"))
    assert stats["F"] == 2
    assert stats["features"]["x"] == dict(f=1, p=1, score=.5)
    assert stats["features"]["y"]["score"] == 1 / sqrt(2)
    assert statistical.rank([row("z"), row("unknown")], stats) == []
    assert not statistical.rank([row("x")], statistical.fit(data[:1], {"a": "healthy"}))


def test_highest_per_event_numeric_ties_and_limit():
    stats = statistical.fit([reference("a", "high", "low"), reference("b", "low")],
                            dict(a="failed", b="healthy"))
    rows = [row("low", "E2"), row("high", "E10"), row("high", "E2"),
            row("high", "E4"), row("low", "E1")]
    ranked = statistical.rank(rows, stats)
    assert [s["location"] for s in ranked] == ["E2", "E4", "E10"]
    assert ranked[0]["ochiai"] == dict(feature="high", f=1, p=0, F=1)


def test_invalid_reference_sets():
    record = reference("a", "x")
    for data in ([], [record, record], [dict(record, extractor_version="old")]):
        with pytest.raises(ValueError):
            statistical.fit(data, {"a": "failed"})


def test_benchmark_uses_only_reference_outcomes(tmp_path, monkeypatch):
    ref = tmp_path / "reference"
    ref.mkdir()
    runs.write(ref / "manifest.json", dict(complete=True, executions=1, turns=1,
                                          extractor_version=anomalies.VERSION))
    runs.write(ref / "outcomes.json", {"a": dict(outcome="failed")})
    jsonl.write(ref / "anomalies.jsonl", lambda: [reference("a", "draft_contradiction")])
    jsonl.write(ref / "executions.jsonl", lambda: [dict(execution_id="a", turns=[dict(trace_id="old")])])
    records = {"execution_01": [dict(trace_id="old")]}
    monkeypatch.setattr(statistical.run, "load", lambda _: records)
    monkeypatch.setattr(localize, "observations", lambda _: lookup(draft="Friday"))
    with pytest.raises(ValueError, match="overlapping"):
        statistical.benchmark(runs.create(tmp_path), ref)
    records["execution_01"][0]["trace_id"] = "new"
    results = []
    for reply in ("", "Monday"):
        root = runs.create(tmp_path)
        source = root / runs.CAPTURE
        source.mkdir()
        runs.write(source / "ground_truth.json", {"execution_01": {"turns": [{"expected_reply": reply}]}})
        out = statistical.benchmark(root, ref)
        results.append(runs.read(out / "execution_01.json"))
        assert "Ochiai 1.0000" in (out / "report.html").read_text()
        assert runs.read(out / "metrics.json")["summary"]["api_calls"] == 0
    assert results[0]["failed"] != results[1]["failed"]
    assert results[0]["suspects"] == results[1]["suspects"]
