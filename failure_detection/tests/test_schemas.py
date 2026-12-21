import pytest
from pydantic import ValidationError

from failure_detection.schemas import DetectionResult, ExternalReference, NodeReference


@pytest.fixture
def case():
    return {
        "graph": {
            "nodes": [
                {"id": "n6", "tool_inputs": [{"content": "expected Thursday"}],
                 "drafts": ["Friday"], "other": ""},
                {"id": "n7", "passed": False},
                {"id": "n10", "messages": ["Thursday"]},
            ],
            "edges": [{"from": "n6", "to": "n7", "kind": "draft_to_review"}],
        },
        "reference": {"status": "available", "references": [
            {"key": "delivery", "version": "1", "snapshot": "catalog", "value": "Thursday"}
        ]},
    }


@pytest.fixture
def data():
    return {
        "expectations": [dict(
            expectation_id="e1", subject="draft.delivery", description="Preserve the date",
            expected_value="Thursday", source_type="tool_contract", status="established",
            evidence_refs=[NodeReference(node_id="n6", field_path="tool_inputs[0].content")],
        )],
        "findings": [dict(
            finding_id="f1", expectation_id="e1", category="generation",
            description="The draft changed the date", expected_value="Thursday",
            observed_value="Friday", impact="intermediate", confidence="high", status="detected",
            supporting_evidence=[NodeReference(node_id="n6", field_path="drafts[0]")],
        )],
        "assessment": dict(
            answer_correct=True, outcome="recovered", finding_ids=["f1"],
            summary="Review rejected Friday and the reply gave Thursday.",
            recovery_evidence=[
                dict(source_type="execution_edge", from_id="n6", to_id="n7", kind="draft_to_review"),
                NodeReference(node_id="n7", field_path="passed"),
                NodeReference(node_id="n10", field_path="messages[0]"),
            ],
        ),
    }


def test_round_trip_and_recovery(data, case):
    result = DetectionResult.model_validate(data)
    restored = DetectionResult.model_validate_json(result.model_dump_json())
    assert restored == result
    assert restored.prediction(case) == dict(correct=True, outcome="recovered", faults=["generation"])


def test_missing_evidence_preserves_observations():
    gap = ["No independent delivery estimate"]
    result = DetectionResult(
        expectations=[dict(expectation_id="e", subject="delivery", description="Catalog estimate",
                           status="unavailable", source_type="authoritative_reference",
                           missing_information=gap)],
        findings=[dict(finding_id="f", expectation_id="e", category="tool_result",
                       observed_value="Friday", status="unresolved", description="Cannot verify Friday",
                       confidence="low", impact="unknown", missing_information=gap)],
        assessment=dict(answer_correct=None, outcome="unresolved", finding_ids=["f"],
                        summary="Cannot verify delivery", missing_information=gap),
    )
    assert result.prediction({}) == dict(correct=None, outcome="unresolved", faults=[])
    assert result.findings[0].observed_value == "Friday"


def test_conflicting_sources(data, case):
    reference = case["reference"]
    reference["status"] = "conflicting"
    reference["references"].append(dict(key="delivery", version="2", snapshot="catalog", value="Friday"))
    refs = [ExternalReference(reference_key="delivery", version=v, snapshot="catalog",
                              field_path="value") for v in ("1", "2")]
    data["expectations"][0].update(status="conflicting", source_type="authoritative_reference",
                                   expected_value=None, evidence_refs=refs)
    data["findings"][0].update(status="unresolved", expected_value=None, supporting_evidence=refs[:1],
                               contradictory_evidence=refs[1:])
    data["assessment"].update(outcome="unresolved", answer_correct=None, recovery_evidence=[])
    result = DetectionResult.model_validate(data)
    assert result.prediction(case)["faults"] == []
    reference["references"].pop()
    with pytest.raises(ValueError, match="reference"):
        result.validate_evidence(case)
    data["findings"][0]["status"] = "detected"
    with pytest.raises(ValidationError, match="established"):
        DetectionResult.model_validate(data)


def test_multiple_findings_keep_detail_and_count_each_category_once(data, case):
    data["findings"].extend([dict(data["findings"][0], finding_id="f2"),
                             dict(data["findings"][0], finding_id="f3", category="verification")])
    data["assessment"].update(finding_ids=["f1", "f2", "f3"], outcome="failed",
                              answer_correct=False, recovery_evidence=[])
    result = DetectionResult.model_validate(data)
    assert len(result.findings) == 3
    assert result.prediction(case)["faults"] == ["generation", "verification"]


@pytest.mark.parametrize("node,path", [("n0", None), ("n6", "missing"), ("n6", "drafts[1]"),
                                      ("n6", "tool_inputs[0].missing"), ("n6", "other[0]")])
def test_invalid_citations(data, case, node, path):
    data["findings"][0]["contradictory_evidence"] = [NodeReference(node_id=node, field_path=path)]
    with pytest.raises(ValueError, match="Unknown"):
        DetectionResult.model_validate(data).prediction(case)


def test_empty_value_is_observable_and_edge_is_directed(data, case):
    data["findings"][0]["supporting_evidence"].append(NodeReference(node_id="n6", field_path="other"))
    result = DetectionResult.model_validate(data)
    result.validate_evidence(case)
    case["graph"]["edges"][0].update({"from": "n7", "to": "n6"})
    with pytest.raises(ValueError, match="edge"):
        result.validate_evidence(case)


@pytest.mark.parametrize("field,value", [
    ("expectation_id", "unknown"), ("category", "typo"), ("expected_value", "Saturday"),
    ("supporting_evidence", []), ("scenario", "private"),
    ("observed_value", [{"injection": "private"}]),
])
def test_invalid_findings(data, field, value):
    data["findings"][0][field] = value
    with pytest.raises(ValidationError):
        DetectionResult.model_validate(data)


def test_metadata_in_case(data, case):
    case["graph"]["nodes"][0]["expected_origin"] = "private"
    with pytest.raises(ValueError, match="Private"):
        DetectionResult.model_validate(data).prediction(case)


@pytest.mark.parametrize("change", [dict(finding_ids=[]), dict(recovery_evidence=[]),
                                    dict(answer_correct=False), dict(answer_correct="true")])
def test_invalid_recovery(data, change):
    data["assessment"].update(change)
    with pytest.raises(ValidationError):
        DetectionResult.model_validate(data)


def test_catalog_expectation_requires_available_snapshot(data, case):
    ref = ExternalReference(reference_key="delivery", version="1", snapshot="catalog")
    data["expectations"][0].update(source_type="authoritative_reference", evidence_refs=[ref])
    result = DetectionResult.model_validate(data)
    result.validate_evidence(case)
    case["reference"]["status"] = "unavailable"
    with pytest.raises(ValueError, match="available snapshot"):
        result.validate_evidence(case)


def test_judgment_projection(data):
    from failure_detection.schemas import FindingSet, JudgmentResponse

    response = JudgmentResponse(judgments=[dict(
        judgment_id="j1", expectation_id="e1", category="generation",
        decision="FAIL", justification="Draft contradicts input", comparison_basis="input",
        expected_value="Thursday", observed_value="Friday", confidence="high",
        supporting_evidence=[NodeReference(node_id="n6", field_path="drafts[0]")])])
    expectations = DetectionResult.model_validate(data).expectations
    findings = response.project(expectations)
    result = FindingSet(expectations=expectations, judgments=response.judgments, findings=findings)
    assert result.findings[0].judgment_id == "j1"
    payload = result.model_dump()
    payload["judgments"][0]["decision"] = "PASS"
    with pytest.raises(ValidationError, match="disagree"):
        FindingSet.model_validate(payload)


@pytest.mark.parametrize("correct,outcome", [(True, "unresolved"), (None, "unresolved"),
                                              (True, "degraded"), (False, "failed")])
def test_independent_verdicts(correct, outcome):
    from failure_detection.schemas import ExplainedAssessment

    reason = dict(comparison_basis="reference", justification="Evidence reviewed",
                  confidence="medium", supporting_evidence=[NodeReference(node_id="n1")],
                  judgment_ids=["j1"], missing_information=["Capture incomplete"])
    result = ExplainedAssessment(answer_correct=correct, outcome=outcome, summary="Reviewed",
                                 answer=reason, execution=reason)
    assert result.answer_correct is correct
    if outcome == "unresolved":
        with pytest.raises(ValidationError):
            ExplainedAssessment(**{**result.model_dump(), "execution": dict(reason, missing_information=[])})
