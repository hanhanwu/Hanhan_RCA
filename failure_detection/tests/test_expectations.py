import json
from unittest.mock import Mock

import httpx
import pytest

from failure_detection.expectations import extract, sources


@pytest.fixture
def case():
    return {"request": "Find item A", "reply": "private reply", "graph": {"nodes": [
        {"id": "n1", "event": "retail.customer_message", "content": "Find item A",
         "extra": "secret"},
        {"id": "n2", "event": "tool.result", "result": "wrong"},
        {"id": "n3", "event": "retail.message_reviewed", "draft": "wrong"},
    ]}}


def client_for(items):
    client = Mock(model="mock")
    content = json.dumps({"expectations": items})
    client.complete.return_value = {"choices": [{"message": {"content": content}}],
                                    "usage": {"prompt_tokens": 7}}
    return client


def intent(node="n1"):
    return dict(expectation_id="e1", subject="item", description="Find A", justification="User specified A", confidence="high", expected_value="A",
                source_type="user_intent", status="established",
                evidence_refs=[dict(source_type="execution_node", node_id=node, field_path="content")])


def test_blind_input(case):
    client = client_for([intent()])
    result = extract(case, client)
    assert result["expectations"][0]["expected_value"] == "A"
    assert result["usage"]["prompt_tokens"] == 7
    client.complete.assert_called_once()
    payload = client.complete.call_args.args[1]
    assert all(word not in payload for word in ("secret", "wrong", "private reply"))
    case["graph"]["nodes"][1]["result"] = "different"
    assert json.loads(payload) == sources(case)


@pytest.mark.parametrize("status", ["unavailable", "conflicting"])
def test_reference_gap(case, status):
    records = [dict(key="item", version=str(i), snapshot=str(i), value=i) for i in range(2)]
    case["reference"] = {"status": status, "references": records if status == "conflicting" else []}
    refs = [dict(source_type="external_reference", reference_key="item", version=r["version"],
                 snapshot=r["snapshot"], field_path="value") for r in case["reference"]["references"]]
    item = dict(expectation_id="e2", subject="value", description="Check value", justification="No unique source", confidence="low",
                status=status, evidence_refs=refs, source_type="authoritative_reference",
                missing_information=["No unique value"])
    assert extract(case, client_for([item]))["expectations"][0]["expected_value"] is None
    item.update(status="established", expected_value=1)
    assert "evaluation_error" in extract(case, client_for([item]))


@pytest.mark.parametrize("items", [[], [intent("n2")], [intent("invented")], [intent(), intent()]])
def test_invalid_output(case, items):
    row = extract(case, client_for(items))
    assert "evaluation_error" in row and "expectations" not in row


def test_private_metadata(case):
    case["scenario"] = "hidden"
    client = client_for([])
    assert "evaluation_error" in extract(case, client)
    client.complete.assert_not_called()


def test_no_fallback(case):
    client = client_for([])
    client.complete.return_value["choices"][0]["message"]["content"] = "{"
    assert "evaluation_error" in extract(case, client)
    client.complete.side_effect = httpx.ReadTimeout("timeout")
    assert "evaluation_error" in extract(case, client)


def test_truncated_response_and_ambiguous_ids(case):
    client = client_for([intent()])
    client.complete.return_value["choices"][0]["finish_reason"] = "length"
    assert "evaluation_error" in extract(case, client)
    case["graph"]["nodes"][1]["id"] = "n1"
    assert "evaluation_error" in extract(case, client)
    client.complete.assert_called_once()


@pytest.mark.parametrize("field", ["justification", "confidence"])
def test_require_explanation(case, field):
    item = intent()
    del item[field]
    assert "evaluation_error" in extract(case, client_for([item]))


def test_validate_opposing_citation(case):
    item = intent()
    item["contradictory_evidence"] = intent("unknown")["evidence_refs"]
    assert "evaluation_error" in extract(case, client_for([item]))
