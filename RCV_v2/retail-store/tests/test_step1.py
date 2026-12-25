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
    record = collect("ETA?", "Thursday", "session", events, spans,
                     {"turn_id": 1, "trace_id": "id", "raw_trace": "traces/id.json"})
    assert [(row["span_id"], row["attributes"]["passed"]) for row in record.timeline] == [
        ("1", False), ("2", True)]
    assert record.final_response == ["Thursday"]


def test_unexpected_response_persisted_before_verification(tmp_path, monkeypatch):
    from contextlib import nullcontext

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
