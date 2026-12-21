import json
from pathlib import Path

import pytest

from execution_evidence import read_json, save_bundle, write_json
from tests.benchmark_evaluation import answer_only, review_rows
from tests.blinded_benchmark import EXPECTED, build, prepare, report, score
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
    perfect = {k: dict(outcome=v["outcome"], correct=v["outcome"] != "failed", faults=v["faults"][:])
               for k, v in key.items()}
    assert score(perfect, key) == dict(
        answer_correctness=5, outcome=5, recovery=1, intermediate_failures=4,
        exact_categories=4, false_positives=0, finding_tp=5, finding_fp=0, finding_fn=0,
        precision=1, recall=1, f1=1)
    with pytest.raises(ValueError):
        score({}, key)


def test_reject_leaked_labels(tmp_path):
    with pytest.raises(ValueError, match="Private benchmark"):
        prepare(make_bundle(tmp_path, leak=True))


def test_missing_reference_abstains():
    result = answer_only({"reply": "Your order is expected Friday.", "reference": {"status": "unavailable"}})
    assert result == {"correct": None, "outcome": "unresolved", "faults": None}


def test_partial_detection_and_false_positives(tmp_path):
    _, _, key = prepare(make_bundle(tmp_path))
    guesses = {case: dict(outcome=row["outcome"], correct=row["outcome"] != "failed",
                          faults=row["faults"][:]) for case, row in key.items()}
    by_name = {row["scenario"]: guesses[case] for case, row in key.items()}
    by_name["wrong_draft"]["faults"] = ["generation"]
    by_name["baseline"]["faults"] = ["generation"]
    by_name["review_recovery"]["faults"] = []
    counts = score(guesses, key)
    assert counts["recovery"] == 1 and counts["intermediate_failures"] == 3
    assert counts["exact_categories"] == 2 and counts["false_positives"] == 1
    assert counts["precision"] == 3 / 4 and counts["recall"] == 3 / 5
    assert counts["f1"] == 6 / 9
    by_name["baseline"]["faults"] = ["generation", "generation"]
    with pytest.raises(ValueError, match="unique"):
        score(guesses, key)


def test_case_identity_and_order_are_irrelevant(tmp_path):
    bundle = make_bundle(tmp_path)
    first, _, _ = prepare(bundle)
    second = {f"new-{i}": row for i, row in enumerate(reversed(first.values()))}
    assert [answer_only(row) for row in first.values()] == [
        answer_only(row) for row in reversed(second.values())]


def review_case():
    draft = "Your order is expected Friday."
    content = "Order 5678 shipped, expected Friday."
    return dict(request="Where is my order 1234?", reply=draft,
                reference=dict(status="available", references=[dict(value="Thursday")]),
                graph=dict(nodes=[
                    dict(id="r", event="tool.result", call="a", result=content),
                    dict(id="m", event="retail.llm.completion",
                         tool_inputs=[dict(call="a", content=content)]),
                    dict(id="v", event="retail.message_reviewed", draft=draft, passed=True)],
                    edges=[{"kind": "tool_output_to_model", "from": "r", "to": "m"},
                           {"kind": "draft_to_review", "from": "m", "to": "v"}]))


def test_private_label_cannot_change_review(tmp_path):
    answers, graphs, key = prepare(make_bundle(tmp_path))
    case = next(iter(graphs))
    graphs[case] = review_case()
    answers[case] = {k: v for k, v in graphs[case].items() if k != "graph"}
    predictions = {k: answer_only(row) for k, row in answers.items()}
    for name in ["wrong_order", "arbitrary"]:
        key[case]["scenario"] = name
        result = report(answers, graphs, predictions, key, score(predictions, key))
        assert "Missed order mismatch" in result
    graphs[case]["request"] = "Where is my order 5678?"
    assert "Depends on available evidence" in next(review_rows(graphs[case]))[-1]


def test_handoff_requires_link_and_matching_call():
    case = review_case()
    message = case["graph"]["nodes"][1]["tool_inputs"][0]
    message["content"] = ""
    assert next(review_rows(case))[2] == "Empty"
    message["call"] = "unrelated"
    assert next(review_rows(case))[2] == "Unknown"
    message["call"] = "a"
    case["graph"]["edges"].pop(0)
    row = next(review_rows(case))
    assert row[2] == row[4] == row[-1] == "Unknown"


@pytest.mark.parametrize("status", ["unavailable", "conflicting"])
def test_review_abstains_without_authority(status):
    case = review_case()
    case["reference"]["status"] = status
    assert answer_only(case)["correct"] is None
    row = next(review_rows(case))
    assert row[5] == row[-1] == "Unknown"


def test_private_criteria_coverage():
    from tests.private_criteria import targets

    key = {str(i): dict(scenario=name, outcome=outcome, faults=faults)
           for i, (name, (outcome, faults)) in enumerate(EXPECTED.items())}
    rubric = targets(key)
    assert sum(len(rubric[k]["checks"]) for k in key) == 28
    assert sum(len(v["checks"]) for k, v in rubric.items() if k not in key) == 24
    assert rubric["a03"]["checks"]["n6-coordination"] == "GAP"
    assert rubric["a04"]["checks"]["n6-coordination"] == "FAIL"
    assert rubric["a01"]["correct"] is None
    with pytest.raises(ValueError):
        targets({})
