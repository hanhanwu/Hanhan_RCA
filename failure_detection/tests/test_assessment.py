import json
from unittest.mock import Mock

import httpx
import pytest

from failure_detection.assessment import assess, run
from failure_detection.schemas import ExplainedExpectations, JudgmentResponse


def cite(node):
    return dict(source_type="execution_node", node_id=node)


@pytest.fixture
def example():
    case = dict(request="Find A", reply="A", graph={"nodes": [
        dict(id="u", event="user_message", content="Find A"),
        dict(id="t", event="tool.called", content="B"),
        dict(id="r", event="tool.called", content="A"),
        dict(id="m", event="retail.messages_emitted", messages=["A"]),
    ]})
    expected = ExplainedExpectations(expectations=[dict(
        expectation_id="id", source_type="user_intent", subject="item", description="Find A",
        expected_value="A", justification="User named A", confidence="high",
        status="established", evidence_refs=[cite("u")])])
    response = JudgmentResponse(judgments=[dict(
        judgment_id=f"{node}-tool_argument", expectation_id="id", category="tool_argument",
        comparison_basis="requested item", expected_value="A", observed_value=value,
        justification=f"Looked up {value}", decision=decision, confidence="high",
        supporting_evidence=[cite(node)], impact="intermediate")
        for node, value, decision in [("t", "B", "FAIL"), ("r", "A", "PASS")]])
    findings = response.project(expected.expectations)
    prior = dict(case="opaque", **expected.model_dump(), **response.model_dump(),
                 findings=[f.model_dump() for f in findings])
    links = [f.finding_id for f in findings]
    answer = dict(comparison_basis="user request", justification="A was returned",
                  confidence="high", judgment_ids=["r-tool_argument"],
                  supporting_evidence=[cite("u"), cite("m")])
    verdict = dict(answer_correct=True, outcome="recovered", summary="Retry found A",
                   finding_ids=links, recovery_evidence=[cite("t"), cite("r"), cite("m")],
                   answer=answer, execution=dict(answer, justification="Retried B with A",
                   judgment_ids=["t-tool_argument", "r-tool_argument"], finding_ids=links))
    return case, prior, verdict


def provider(verdict):
    client = Mock(model="mock")
    client.complete.return_value = dict(choices=[dict(message=dict(content=json.dumps(verdict)))],
                                        usage={"completion_tokens": 17})
    return client


def test_preservation_and_exports(example, tmp_path):
    case, prior, verdict = example
    client = provider(verdict)
    rows = run({"opaque": case}, [prior], tmp_path / "results", client)
    assert rows == json.loads((tmp_path / "results.pretty.json").read_text())
    assert rows == [json.loads((tmp_path / "results.jsonl").read_text())]
    assert rows[0]["assessment"]["outcome"] == "recovered"
    assert rows[0]["usage"]["completion_tokens"] == 17
    for key in prior:
        assert rows[0][key] == prior[key]
    client.complete.assert_called_once()
    assert "opaque" not in client.complete.call_args.args[1]
    with pytest.raises(ValueError):
        run({"opaque": case}, [prior, prior], tmp_path / "other", client)


@pytest.mark.parametrize("field,value", [
    ("finding_ids", []), ("recovery_evidence", []), ("recovery_evidence", [cite("m")]),
    ("answer_correct", False), ("answer_correct", None), ("outcome", "invented"),
    ("judgments", []),
])
def test_invalid_verdict(example, field, value):
    case, prior, verdict = example
    verdict[field] = value
    row = assess(case, prior, provider(verdict))
    assert "evaluation_error" in row and "assessment" not in row


@pytest.mark.parametrize("side,field,value", [
    ("answer", "supporting_evidence", []), ("answer", "contradictory_evidence", [cite("x")]),
    ("answer", "judgment_ids", ["unknown"]), ("execution", "finding_ids", []),
    ("execution", "justification", " "), ("execution", "judgment_ids", ["r-tool_argument"]),
])
def test_invalid_links(example, side, field, value):
    case, prior, verdict = example
    verdict[side][field] = value
    assert "evaluation_error" in assess(case, prior, provider(verdict))


def test_no_fallback_or_private_input(example):
    case, prior, verdict = example
    client = provider(verdict)
    assert "evaluation_error" in assess(case, {"evaluation_error": "failed"}, client)
    assert "evaluation_error" in assess(dict(case, scenario="hidden"), prior, client)
    client.complete.assert_not_called()
    client.complete.side_effect = httpx.ReadTimeout("timeout")
    assert "evaluation_error" in assess(case, prior, client)


def test_success_with_detected_failure_rejected(example):
    case, prior, verdict = example
    verdict.update(outcome="successful", recovery_evidence=[])
    assert "evaluation_error" in assess(case, prior, provider(verdict))


def test_incorrect_answer_cannot_be_degraded(example):
    case, prior, verdict = example
    verdict.update(answer_correct=False, outcome="degraded", recovery_evidence=[])
    assert "evaluation_error" in assess(case, prior, provider(verdict))


def test_incomplete_response(example):
    case, prior, verdict = example
    client = provider(verdict)
    client.complete.return_value["choices"][0]["finish_reason"] = "length"
    assert "evaluation_error" in assess(case, prior, client)
    client.complete.return_value["choices"][0] = {"message": {"content": "{"}}
    assert "evaluation_error" in assess(case, prior, client)
