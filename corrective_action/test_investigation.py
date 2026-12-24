import pytest

from .investigation import Decision, DesignReview, coverage, reconcile, validate_review


def test_decisions_are_complete_and_grounded():
    item = Decision(id="h1", decision="Missing evidence", nodes=["n1"],
                    reason="Review input absent", next_investigation="Capture review input")
    choices = {"h1": {"allowed": ["Missing evidence"]}}
    validate_review(DesignReview(decisions=[item]), {"n1"}, choices)
    for rows in ([], [item, item], [item.model_copy(update={"nodes":["n9"]})],
                 [item.model_copy(update={"decision":"Test"})]):
        with pytest.raises(ValueError):
            validate_review(DesignReview(decisions=rows), {"n1"}, choices)


def test_deferred_requires_available_operation():
    evidence = dict(rankings=[dict(hypothesis_id="h1", decision="retained",
                                   finding_ids=["f1"], role="origin")],
                    findings=[dict(finding_id="f1", category="generation")], blocked=None)
    assert "Testable but deferred" in coverage(evidence, {})["h1"]["allowed"]
    evidence["blocked"] = "missing reference"
    assert "Testable but deferred" not in coverage(evidence, {})["h1"]["allowed"]
    evidence["rankings"][0]["decision"] = "rejected"
    assert coverage(evidence, {})["h1"]["allowed"] == ["Contradicted by evidence"]


def test_tested_requires_valid_isolated_trial():
    review = DesignReview(decisions=[Decision(id="h1", decision="Test", nodes=["n1"],
        reason="Test draft copying", next_investigation="Compare source values")])
    trial = dict(id="trial", changes=["Ground"], success=False)
    report = dict(proposals={"Ground":{"hypotheses":["h1"]}}, trials=[trial])
    assert reconcile(review, report)["h1"]["decision"] == "Tested"
    for changes in (dict(error="missing"), dict(success=None), dict(changes=["Ground","Check"])):
        with pytest.raises(ValueError):
            reconcile(review, dict(report, trials=[dict(trial, **changes)]))
