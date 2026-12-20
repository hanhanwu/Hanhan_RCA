import json
from pathlib import Path

import pytest

from evidence_coverage import coverage
from execution_evidence import coverage_for, load_graph, lookup, reference_for, save_bundle
from execution_graph import COMPLETION, build_graph
from reference_data import resolve
from tests.test_execution_graph import TRACE, event, span, timestamp


def handoff(messages, **markers):
    spans = [
        span("tool", events=[event("tool.result", 1, tool_call_id="a", result="Thursday")]),
        span("model", start=2, name=COMPLETION, attributes={
            "retail.llm.input": json.dumps(messages), **markers,
        }),
    ]
    return coverage(build_graph(enumerate(spans), source="test", trace_id=TRACE))


def test_empty_missing_and_unobserved_handoffs():
    message = {"role": "tool", "tool_call_id": "a"}
    empty = handoff([{**message, "content": ""}])["handoffs"][0]
    assert empty["status"] == "captured" and empty["empty"]
    assert handoff([message])["handoffs"][0]["status"] == "missing"
    unseen = handoff([])["handoffs"][0]
    assert unseen["status"] == "unknown" and "empty" not in unseen
    assert handoff([{**message, "content": "[REDACTED]"}])["handoffs"][0]["status"] == "redacted"


@pytest.mark.parametrize("status", ["unavailable", "truncated", "redacted"])
def test_limited_capture_never_proves_empty(status):
    result = handoff([{"role": "tool", "tool_call_id": "a", "content": ""}],
                     **{"retail.capture.retail.llm.input": status})
    assert result["records"]["trace/model"]["retail.llm.input"] == status
    assert result["handoffs"][0]["status"] == status
    assert "empty" not in result["handoffs"][0]


def test_state_reference_boundaries_and_conflicts():
    key = "state/customer-a/channel"
    first = dict(key=key, source="audit", version="1", snapshot="audit/1", value="email",
                 effective_from=timestamp(1), effective_until=timestamp(3))
    second = dict(first, version="2", snapshot="audit/2", value="sms",
                  effective_from=timestamp(3), effective_until=None)
    rows = [first, second]
    assert resolve(rows, key, timestamp(0))["status"] == "unavailable"
    assert resolve(rows, key, None)["status"] == "unavailable"
    assert resolve(rows, key, timestamp(2))["references"] == [first]
    assert resolve(rows, key, timestamp(3))["references"] == [second]
    assert resolve(rows, "state/customer-b/channel", timestamp(3))["status"] == "unavailable"
    conflict = dict(first, effective_until=None)
    assert resolve([conflict, second], key, timestamp(3))["status"] == "conflicting"
    with pytest.raises(ValueError):
        resolve([dict(first, effective_until=timestamp(0))], key, timestamp(1))


def test_bundle_separation_and_legacy_lookup(tmp_path):
    turn = span("turn", name="compass.engine.process")
    turn["resource"] = {"attributes": {"retail.capture.sources": [COMPLETION]}}
    (tmp_path / "raw.json").write_text(json.dumps([turn]))
    entry = dict(trace_id=TRACE, session_id="s", raw_trace="raw.json")
    (tmp_path / "scenarios.json").write_text(json.dumps([dict(name="private", turns=[entry])]))
    bundle = tmp_path / "bundle"
    save_bundle(tmp_path, bundle, references=Path(__file__).with_name("retail_references.json"))
    saved, = lookup(bundle)
    assert coverage_for(bundle, TRACE) == coverage(load_graph(bundle, saved))
    assert coverage_for(bundle, TRACE)["sources"][COMPLETION] == "instrumented"
    key = "order/1234/expected_delivery"
    assert reference_for(bundle, TRACE, key)["references"][0]["value"] == "Thursday"
    assert reference_for(bundle, TRACE, "policy/domestic_standard_shipping")["status"] == "available"
    assert "Thursday" not in (bundle / saved["graph"]).read_text()
    assert "private" not in (bundle / "references.json").read_text()
    legacy = tmp_path / "legacy"
    turn.pop("resource")
    (tmp_path / "raw.json").write_text(json.dumps([turn]))
    save_bundle(tmp_path, legacy)
    index = json.loads((legacy / "index.json").read_text())
    del index["traces"][TRACE]["coverage"]
    (legacy / "index.json").write_text(json.dumps(index))
    assert reference_for(legacy, TRACE, key)["status"] == "unavailable"
    assert coverage_for(legacy, TRACE)["sources"][COMPLETION] == "unknown"
