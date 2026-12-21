from copy import deepcopy
import json
from types import SimpleNamespace

import pytest

from failure_detection.schemas import JudgmentResponse
from root_cause_inference.tracing import argument_origin, dependencies, earliest, run, trace


def graph(*links):
    ids = sorted({node for src, dst, _ in links for node in (src, dst)})
    return dict(nodes=[dict(id=node, event="event") for node in ids],
                edges=[{"from": a, "to": b, "kind": kind} for a, b, kind in links])


def test_independent_divergences_and_timing():
    data = graph(("a", "b", "time_order"), ("a", "c", "tool_completed"),
                 ("b", "c", "tool_output_to_model"))
    nodes, dag, edges = dependencies(data)
    assert len(edges) == 2
    assert earliest(dag, {"x": "a", "y": "b", "z": "c"}, nodes) == ["x", "y"]


def test_parallel_retry_edges_preserved():
    _, _, edges = dependencies(graph(("a", "b", "review_retry"),
                                     ("a", "b", "review_feedback_to_model")))
    assert len(edges) == 2


def test_cycle_and_partial_graph():
    data = graph(("a", "b", "review_retry"), ("b", "a", "draft_to_review"))
    with pytest.raises(ValueError, match="Cyclic"):
        dependencies(data)
    data["nodes"].pop()
    with pytest.raises(ValueError, match="endpoint"):
        dependencies(data)


@pytest.mark.parametrize("change,expected", [
    ("none", "request"), ("different_call", "dispatch"), ("changed_value", "dispatch"),
    ("ambiguous", "dispatch"), ("missing_link", "call"),
])
def test_argument_continuity(change, expected):
    data = graph(("request", "dispatch", "model_requested_tool"),
                 ("dispatch", "call", "dispatched_tool"))
    if change == "missing_link":
        data["edges"].pop()
    nodes, _, edges = dependencies(data)
    for k in ("dispatch", "call"):
        nodes[k].update(tool_name="lookup", call="c", arguments={"id": "B"})
    req = dict(name="lookup", call="c", arguments={"id": "B"})
    nodes["request"]["requests"] = [dict(req, call="other"), req]
    if change == "ambiguous":
        nodes["request"]["requests"].append(req)
    elif change == "different_call":
        req["call"] = "x"
    elif change == "changed_value":
        req["arguments"]["id"] = "A"
    origin = argument_origin(nodes["call"], SimpleNamespace(observed_value="B"), nodes, edges)
    assert origin.node_id == expected
    if change == "none":
        assert origin.field_path == "requests[1].arguments.id"


def cite(node):
    return dict(source_type="execution_node", node_id=node)


def example(decision="FAIL"):
    data = graph(("draft", "review", "draft_to_review"),
                 ("review", "emit", "reviewed_draft_emitted"))
    nodes = {n["id"]: n for n in data["nodes"]}
    nodes["review"].update(passed=True, draft="B")
    nodes["emit"].update(messages=["B"])
    case = dict(graph=data, reply="B")
    expectation = dict(expectation_id="e", source_type="instruction", subject="item",
                       description="Use A", expected_value="A", status="established",
                       evidence_refs=[cite("draft")])
    from failure_detection.schemas import Expectation
    judgment = dict(judgment_id="review-verification", expectation_id="e",
                    category="verification", comparison_basis="draft", expected_value="A",
                    observed_value="B", decision=decision, justification="Review passed B",
                    confidence="high", supporting_evidence=[cite("review")],
                    missing_information=["Unknown input"] if decision == "GAP" else [])
    response = JudgmentResponse(judgments=[judgment])
    findings = response.project([Expectation(**expectation)])
    reason = dict(comparison_basis="instruction", justification="Reviewed reply",
                  confidence="high", supporting_evidence=[cite("emit")],
                  judgment_ids=[judgment["judgment_id"]], finding_ids=[f.finding_id for f in findings],
                  missing_information=judgment["missing_information"])
    assessment = dict(answer_correct={"FAIL": False, "PASS": True, "GAP": None}[decision],
                      outcome={"FAIL": "failed", "PASS": "successful", "GAP": "unresolved"}[decision],
                      summary="Checked", answer=reason, execution=reason, finding_ids=reason["finding_ids"])
    return case, dict(case="opaque", expectations=[expectation], judgments=[judgment],
                      findings=[f.model_dump() for f in findings], assessment=assessment)


def test_symptom_trace_and_export(tmp_path):
    case, row = example()
    original = deepcopy((case, row))
    result = trace(case, row)
    assert result.checkpoints[0].review_status == "missed"
    reply = next(t for t in result.traces if t.kind == "incorrect_reply")
    assert reply.backward_paths == {row["findings"][0]["finding_id"]: ["emit", "review"]}
    assert (case, row) == original
    rows = run({"opaque": case}, [row], tmp_path / "traces")
    assert rows == json.loads((tmp_path / "traces.pretty.json").read_text())
    assert rows == [json.loads((tmp_path / "traces.jsonl").read_text())]
    with pytest.raises(ValueError):
        run({"opaque": case}, [row, row], tmp_path / "other")


def test_gap_is_not_a_divergence():
    result = trace(*example("GAP"))
    assert result.evidence_gaps and not result.first_divergences
    assert result.checkpoints[0].review_status == "unassessed"
    assert result.traces[-1].kind == "unverified_reply"


def test_clean_turn_and_upstream_error():
    assert not trace(*example("PASS")).traces
    with pytest.raises(ValueError, match="Upstream"):
        trace({}, {"evaluation_error": "bad"})


def test_disconnected_emission():
    case, row = example()
    case["graph"]["edges"].pop()
    result = trace(case, row)
    assert not result.traces[-1].backward_paths
    assert result.traces[-1].upstream_nodes == ["emit"]
