import json

from rca import run
from rca.collector import collect
from tests.step4_rca import SCENARIOS


def test_recovery_preserves_order_and_references():
    spans = [
        {"context": {"span_id": str(i)}, "name": "review", "events": [
            {"timestamp": str(i), "name": "retail.message_reviewed",
             "attributes": {"draft": json.dumps(draft), "passed": json.dumps(i == 2)}}
        ]} for i, draft in [(2, "Thursday"), (1, "Friday")]
    ]
    events = [{"kind": "message", "source": "ai_agent", "data": {"message": "Thursday"}}]
    record = collect("ETA?", "session", events, spans,
                     {"turn_id": 1, "trace_id": "id", "raw_trace": "traces/id.json"})
    assert [(row["span_id"], row["attributes"]["passed"]) for row in record.timeline] == [
        ("1", False), ("2", True)]
    assert record.final_response == ["Thursday"]


def test_unexpected_response_persisted_before_verification(tmp_path, monkeypatch):
    from contextlib import nullcontext

    tmp_path = tmp_path / run.runs.CAPTURE
    spans = [{"context": {"span_id": "1", "trace_id": "abc"}, "name": "tool",
              "events": [{"name": "tool.error", "timestamp": "1",
                          "attributes": {"error_type": "TimeoutError"}}]}]
    events = [{"kind": "status", "data": {"status": "error"}}]
    monkeypatch.setattr(run, "SCENARIOS", SCENARIOS[:1])
    monkeypatch.setattr(run, "capture_server", lambda *a, **k: nullcontext((None, None)))
    monkeypatch.setattr(run, "send_turn", lambda *a, **k: ("session", events))
    monkeypatch.setattr(run, "turn_spans", lambda *a, **k: spans)
    import pytest
    with pytest.raises(RuntimeError, match="Fixture checks failed"):
        run.capture(tmp_path)
    data = json.loads((tmp_path / "executions/execution_01.json").read_text())
    turn = data["turns"][0]
    assert turn["final_response"] == []
    assert turn["actual_outcome"]["status"] == "error"
    assert turn["timeline"][0]["name"] == "tool.error"
    assert json.loads((tmp_path / turn["raw_trace"]).read_text())["turns"][0]["spans"] == spans
    assert "expected_origin" not in data
    assert "expected_outcome" not in turn
    assert "Thursday" not in json.dumps(data)
    assert json.loads((tmp_path / "manifest.json").read_text())["schema_version"] == 4
    truth = json.loads((tmp_path / "ground_truth.json").read_text())
    assert truth["execution_01"]["turns"][0]["expected_reply"] == SCENARIOS[0].turns[0].expected_reply


def test_trace_rejects_nested_evaluation_metadata_before_write(tmp_path):
    import pytest

    bundle = {"execution_id": "execution_01", "turns": []}
    for key in run.EVALUATION_FIELDS:
        payload = json.dumps([{"content": json.dumps({key: "hidden"})}])
        spans = [{"context": {"trace_id": "abc"}, "attributes": {"input": payload}}]
        with pytest.raises(ValueError, match="Evaluation field"):
            run.append_trace(tmp_path, bundle, "session", spans)
    assert bundle["turns"] == []
    assert not list(tmp_path.iterdir())


def test_multi_turn_trace_preserves_sessions(tmp_path):
    (tmp_path / "traces").mkdir()
    bundle = {"execution_id": "execution_03", "turns": []}
    for i, session in enumerate(["a", "a", "b"], 1):
        spans = [{"context": {"trace_id": str(i)}}]
        ref = run.append_trace(tmp_path, bundle, session, spans)
        assert ref == {"turn_id": i, "trace_id": str(i), "raw_trace": "traces/execution_03.json"}
        saved = json.loads((tmp_path / ref["raw_trace"]).read_text())
        assert saved == bundle
        assert saved["turns"][i - 1]["spans"] == spans
    assert [t["session_id"] for t in saved["turns"]] == ["a", "a", "b"]
    assert len(list((tmp_path / "traces").iterdir())) == 1


def test_enrichment_preserves_repeated_loads_and_external_parent():
    from rca.enrichment import enrich

    def span(key, name, parent, events):
        return dict(name=name, context={"span_id": key}, parent_id=parent, events=events,
                    start_time="2026-12-25T02:28:36.345525Z", end_time="2026-12-25T02:28:36.345579Z")

    def event(name, **attrs):
        return dict(name=name, timestamp="2026-12-25T02:28:36.345526Z", attributes=attrs)

    entities = [event("loaded.entity", entity_type="rule", parlant_id=k) for k in ("a", "b")]
    spans = [span("1", "compass.engine.load_components", "3", entities),
             span("2", "compass.engine.load_components", "3", entities[::-1]),
             span("3", "compass.engine.process", "external", [
                 event("loaded.rule", rule_id="a", title="Order"),
                 event("match.rank.yes", rule_id="a", score=1.0),
                 event("rule.selected", rule_id="a"),
                 event("action.raise_effort", rule_ids=["a"]),
                 event("compaction.checked.no", token_count=157)])]
    result = enrich(spans)
    first, second, engine = result["operations"]
    assert first["output_hash"] == second["output_hash"] and first["output_hash"]
    assert first["timing"]["duration_ms"] == 0.054
    assert engine["child_indexes"] == [0, 1]
    assert first["parent"]["span_index"] == 2
    assert engine["parent"] == {"span_index": None, "span_id": "external", "operation": None}
    assert [rows[0]["rule_id"] for rows in result["rule_lifecycle"].values()] == ["a"] * 3
    assert len(result["runtime_decisions"]) == 2
    assert first["source"]["role"] == "span_emission"


def test_model_purpose_and_partial_usage():
    from rca.enrichment import enrich

    spans = [{"context": {"span_id": "loop"}, "name": "compass.loop.step", "events": []}]
    for i, part in enumerate([{"tool_calls": [{"id": "a"}]}, {"content": "Thursday"}]):
        spans.append({"name": "retail.llm.completion", "parent_id": "loop", "events": [],
                      "context": {"span_id": str(i)}, "attributes": {
                          "retail.llm.input": "[]", "retail.llm.output": json.dumps([{"delta": part}]),
                          "gen_ai.usage.input_tokens": 5}})
    spans[1]["attributes"]["gen_ai.usage.output_tokens"] = 1
    result = enrich(spans)
    a, b = result["operations"][1:]
    assert (a["purpose"], b["purpose"]) == ("tool_selection", "response_generation")
    assert a["input_hash"] == b["input_hash"] and a["output_hash"] != b["output_hash"]
    assert result["resource_usage"]["input_tokens"] == 10
    assert result["resource_usage"]["output_tokens"] is None
    assert result["resource_usage"]["reported_cost_usd"] is None


def test_step2_references():
    from tests.step2_references import build_references

    truth = {case.name: {"name": case.name, "turns": case.turns} for case in SCENARIOS}
    files = build_references(truth)
    det = files["step2_deterministic_ground_truth.json"]
    lm = files["step2_lm_judge_ground_truth.json"]
    assert det.keys() == lm.keys() == truth.keys()
    statuses = {"pass", "fail", "not_applicable", "unverifiable"}
    for name, case in truth.items():
        for i, (d, j, _) in enumerate(zip(det[name]["turns"], lm[name]["turns"],
                                          case["turns"], strict=True), 1):
            assert d["turn_id"] == j["turn_id"] == i
            assert len(d["expected_checks"]) == 9
            assert all(v and set(v) <= statuses for v in d["expected_checks"].values())
            assert len(j["expected_judgments"]) == 5
            assert set(j["expected_judgments"].values()) <= statuses | {"no_need"}
            expected_policy = "fail" if name == "stale_policy" else "no_need"
            assert j["expected_judgments"]["policy_compliance"] == expected_policy
    assert det["review_recovery"]["turns"][0]["expected_checks"]["draft_review"] == ["fail", "pass"]
    assert lm["review_recovery"]["turns"][0]["expected_judgments"]["recovery"] == "pass"


def test_intent_understanding_distinguishes_target_from_outcome():
    from tests.step2_references import REFERENCES

    for scenario, turns in REFERENCES.items():
        for i, (_, labels) in enumerate(turns):
            wrong_target = (scenario, i) in {("wrong_order", 0), ("stale_order_in_follow_up", 2)}
            assert labels["intent_understanding"] == ("fail" if wrong_target else "pass")
    assert REFERENCES["stale_policy"][0][1]["response_correctness"] == "fail"
