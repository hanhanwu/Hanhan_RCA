import json
from pathlib import Path

import pytest

from execution_evidence import read_json, save_bundle, write_json
from tests.blinded_benchmark import EXPECTED, answer_only, build, prepare, score
from tests.test_execution_graph import event, span


def make_bundle(tmp_path, leak=False):
    manifest = []
    for i, name in enumerate(EXPECTED):
        trace = f"secret-trace-{i}"
        day = "Thursday" if name in ("baseline", "review_recovery") else "Friday"
        reply = f"Your order is expected {day}."
        record = span("turn", name="compass.engine.process", attributes={"expected_origin": name}, events=[
            event("retail.customer_message", 1, content="Where is my order 1234?"),
            event("tool.called", 2, tool_name="check_order_status", tool_call_id=f"fixture-{name}",
                  arguments='{"order_id":"1234"}'),
            event("tool.result", 3, tool_call_id=f"fixture-{name}", result=name if leak else "Thursday"),
            event("retail.messages_emitted", 4, messages=json.dumps([reply])),
        ])
        record["context"]["trace_id"] = trace
        write_json(tmp_path / name, [record])
        manifest.append(dict(name=name, turns=[dict(trace_id=trace, session_id=name, raw_trace=name)]))
    write_json(tmp_path / "scenarios.json", manifest)
    bundle = tmp_path / "bundle"
    save_bundle(tmp_path, bundle, references=Path(__file__).with_name("retail_references.json"))
    return bundle


def test_views_and_scoring(tmp_path):
    output = tmp_path / "run"
    build(make_bundle(tmp_path), output)
    answers = read_json(output / "answers/cases.json")
    graphs = read_json(output / "graphs/cases.json")
    key = read_json(output / "private/key.json")
    assert len(answers) == 5 and answers.keys() == graphs.keys() == key.keys()
    assert len({json.dumps(row) for row in answers.values()}) == 2
    for case, row in answers.items():
        assert set(row) == {"request", "reply", "reference"}
        assert graphs[case] == dict(row, graph=graphs[case]["graph"])
        assert set(key[case]["nodes"]) == {n["id"] for n in graphs[case]["graph"]["nodes"]}
    assert not any(x in json.dumps(graphs) for x in [*EXPECTED, "secret-trace", "fixture-", "expected_origin"])
    assert read_json(output / "private/scores.json") == dict(
        answer_correctness=5, outcome=3, localized_failures=0, recovery=0)
    perfect = {k: dict(v, correct=v["outcome"] != "failed") for k, v in key.items()}
    assert score(perfect, key) == dict(answer_correctness=5, outcome=5, localized_failures=3, recovery=1)
    with pytest.raises(ValueError):
        score({}, key)


def test_reject_leaked_labels(tmp_path):
    with pytest.raises(ValueError, match="Private benchmark"):
        prepare(make_bundle(tmp_path, leak=True))


def test_missing_reference_abstains():
    result = answer_only({"reply": "Your order is expected Friday.", "reference": {"status": "unavailable"}})
    assert result == {"correct": None, "outcome": "unresolved", "faults": None}
