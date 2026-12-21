import json
from unittest.mock import Mock

import httpx
import pytest

from failure_detection.detection import detect, run


def cite(node):
    return dict(source_type="execution_node", node_id=node, field_path="content")


@pytest.fixture
def inputs():
    case = dict(request="Find A", graph={"nodes": [
        dict(id="u", event="user_message", content="Find A"),
        dict(id="t", event="tool.called", content="B"),
    ]})
    prior = dict(case="opaque", expectations=[dict(
        expectation_id="entity", source_type="user_intent", subject="item",
        description="Find A", justification="User specified A", confidence="high", expected_value="A", status="established",
        evidence_refs=[cite("u")])])
    return case, prior


def judgment(**changes):
    return {**dict(judgment_id="t-tool_argument", comparison_basis="entity", expectation_id="entity", category="tool_argument",
                   expected_value="A", observed_value="B", justification="Selected B instead of A",
                   impact="intermediate", decision="FAIL", confidence="high",
                   supporting_evidence=[cite("t")]), **changes}


def client_for(*items):
    client = Mock(model="mock")
    client.complete.return_value = dict(
        choices=[dict(message=dict(content=json.dumps(dict(judgments=items))))],
        usage={"prompt_tokens": 10})
    return client


def test_export(inputs, tmp_path):
    case, prior = inputs
    client = client_for(judgment())
    rows = run({"opaque": case}, [prior], tmp_path / "out", client)
    assert rows == json.loads((tmp_path / "out.pretty.json").read_text())
    assert rows == [json.loads((tmp_path / "out.jsonl").read_text())]
    assert rows[0]["findings"][0]["expectation_id"] == "entity"
    assert rows[0]["usage"]["prompt_tokens"] == 10
    client.complete.assert_called_once()
    assert "opaque" not in client.complete.call_args.args[1]
    with pytest.raises(ValueError):
        run({"opaque": case}, [prior, prior], tmp_path / "other", client)


@pytest.mark.parametrize("items", [
    [judgment(), judgment()], [judgment(justification=" ")], [judgment(expectation_id="X")],
    [judgment(supporting_evidence=[])], [judgment(contradictory_evidence=[cite("X")])],
    [judgment(category="unknown")], [judgment(supporting_evidence=[cite("X")])],
])
def test_reject_bad_findings(inputs, items):
    result = detect(*inputs, client_for(*items))
    assert "evaluation_error" in result and "findings" not in result


@pytest.mark.parametrize("status", ["unavailable", "conflicting"])
def test_gap(inputs, status):
    inputs[1]["expectations"][0].update(status=status, expected_value=None, missing_information=["gap"])
    assert "evaluation_error" in detect(*inputs, client_for(judgment(expected_value=None)))
    item = judgment(decision="GAP", expected_value=None, missing_information=["gap"])
    assert detect(*inputs, client_for(item))["findings"][0]["status"] == "unresolved"


def test_blinding_and_invalid_prior(inputs):
    case, prior = inputs
    client = client_for(judgment(decision="PASS"), judgment(judgment_id="j2", decision="SKIP"))
    result = detect(case, prior, client)
    assert result["findings"] == []
    assert [item["decision"] for item in result["judgments"]] == ["PASS", "SKIP"]
    assert "evaluation_error" in detect(case, {"evaluation_error": "failed"}, client)
    case["graph"]["nodes"][1]["scenario"] = "private"
    assert "evaluation_error" in detect(case, prior, client)
    client.complete.assert_called_once()


def test_provider_errors(inputs):
    client = client_for()
    choice = client.complete.return_value["choices"][0]
    choice["finish_reason"] = "length"
    assert "evaluation_error" in detect(*inputs, client)
    choice.update(finish_reason="stop", message={"content": "invalid"})
    assert "evaluation_error" in detect(*inputs, client)
    client.complete.side_effect = httpx.ReadTimeout("timeout")
    assert "evaluation_error" in detect(*inputs, client)


def test_absent_field_inventory(inputs):
    case, prior = inputs
    nodes = case["graph"]["nodes"]
    nodes.extend([dict(id="a", event="completion", tool_inputs=[]),
                  dict(id="b", event="completion", tool_inputs=[{"content": ""}]),
                  dict(id="c", event="completion")])
    client = client_for()
    detect(case, prior, client)
    payload = json.loads(client.complete.call_args.args[1])
    assert payload["fields_absent_relative_to_peer_nodes"] == {"c": ["tool_inputs"]}


def test_required_checks_for_empty_and_missing_inputs(inputs):
    from failure_detection.detection import required_checks

    nodes = inputs[0]["graph"]["nodes"]
    nodes.extend([dict(id="a", event="completion", drafts=["A"]),
                  dict(id="b", event="completion", drafts=["B"], tool_inputs=[{"content": ""}])])
    checks = required_checks(nodes)
    for node in ("a", "b"):
        assert checks[f"{node}-grounding"] == "generation"
        assert checks[f"{node}-accuracy"] == "generation"
        assert checks[f"{node}-coordination"] == "coordination"
    client = client_for(judgment())
    assert "Missing or misclassified" in detect(*inputs, client)["evaluation_error"]
    assert "Omit field_path" in client.complete.call_args.args[0]


def test_empty_payload_is_distinct_from_unknown_grounding(inputs):
    client = client_for(
        judgment(category="coordination", judgment_id="handoff", observed_value=""),
        judgment(decision="PASS"),
        judgment(category="generation", judgment_id="accuracy", decision="PASS"),
        judgment(category="generation", judgment_id="grounding", decision="GAP",
                 missing_information=["No source"]),
        judgment(category="generation", judgment_id="contradiction", decision="SKIP"))
    row = detect(*inputs, client)
    assert [(f["category"], f["status"]) for f in row["findings"]] == [
        ("coordination", "detected"), ("generation", "unresolved")]
