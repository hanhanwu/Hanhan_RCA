import json
from unittest.mock import Mock

import pytest

from failure_detection import evaluation
from failure_detection.evaluation_report import agreement, evaluate, summarize, usage
from failure_detection.explanation_review import review
from failure_detection.schemas import ExplanationReview


def record():
    return dict(name="turn", checks={"j": "FAIL"}, faults=["generation"], error=None,
                expected=dict(outcome="failed", checks={"j": "FAIL"}, faults=["generation"]),
                verdict=dict(correct=False, outcome="failed", faults=["generation"]),
                matches=dict(correct=True, outcome=True, checks=True, faults=True),
                review=None, citations=2)


def test_consistency_compares_decisions_and_counts_missing_pairs():
    rows = [record() for _ in range(5)]
    assert agreement(rows)["agreement"]["hits"] == 10
    rows[0]["checks"]["j"] = "GAP"
    rows[1]["verdict"] = None
    result = agreement(rows)
    assert result["coverage"]["hits"] == 6
    assert result["agreement"]["hits"] == 3
    assert result["agreement"]["total"] == 6


def test_category_errors_and_extra_checks():
    row = record()
    row.update(faults=["verification"], checks={"j": "PASS", "extra": "FAIL"})
    row["matches"].update(checks=False, faults=False)
    metrics = summarize([record(), row])
    assert (metrics["tp"], metrics["fp"], metrics["fn"]) == (1, 1, 1)
    assert metrics["f1"]["rate"] == .5
    assert metrics["extras"] == 1
    assert metrics["judgments"]["hits"] == 1
    assert metrics["quality"]["logic"]["rate"] is None


def test_blocked_stages_are_not_successes(monkeypatch):
    error = dict(evaluation_error="invalid", seconds=.2, usage={})
    monkeypatch.setattr(evaluation, "extract", Mock(return_value=error))
    later = Mock()
    monkeypatch.setattr(evaluation, "detect", later)
    stages = evaluation.execute({}, Mock(), Mock())
    later.assert_not_called()
    rows = [dict(trial=1, case="id", stages=stages)]
    result = evaluate(rows, {"id": record()["expected"] | {"name": "turn"}},
                      {"id": {}}, 1, {"id"})
    assert result["benchmark"]["outcome"]["rate"] == 0
    assert result["benchmark"]["outcome_valid"]["rate"] is None
    assert usage(rows)["assess"]["blocked"] == 1
    assert usage(rows)["extract"]["estimated_cost_missing"] == 1
    with pytest.raises(ValueError):
        evaluate(rows*2, {"id": {}}, {}, 1, {"id"})


def test_reviewer_citations_and_blinding(monkeypatch):
    from failure_detection import explanation_review
    turn = Mock()
    turn.model_dump.return_value = {"judgments": []}
    contract = Mock(model_fields={}, model_validate=Mock(return_value=turn))
    monkeypatch.setattr(explanation_review, "AssessedTurn", contract)
    case = {"graph": {"nodes": [{"id": "n1"}]}, "request": "Find A"}
    client = Mock(model="reviewer")
    item = dict(passed=True, justification="User named A", node_ids=["n1"])
    for node in ("n1", "unknown"):
        item["node_ids"] = [node]
        content = json.dumps(dict.fromkeys(ExplanationReview.model_fields, item))
        client.complete.return_value = dict(choices=[dict(message=dict(content=content))])
        row = review(case, {"case": "private-id", "scenario": "secret"}, client)
        assert ("review" in row) == (node == "n1")
        payload = client.complete.call_args.args[1]
        assert "private-id" not in payload and "secret" not in payload
