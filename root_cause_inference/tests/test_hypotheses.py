import json
from unittest.mock import Mock

import httpx
import pytest

from root_cause_inference.hypotheses import generate, run
from root_cause_inference.tests.test_tracing import cite, example
from root_cause_inference.tracing import trace


def inputs(decision="FAIL"):
    case, prior = example(decision)
    saved = dict(case=prior["case"], **trace(case, prior).model_dump())
    return case, prior, saved


def candidates(prior):
    key = prior["findings"][0]["finding_id"]
    return [dict(hypothesis_id=f"h{i}", component="review", finding_ids=[key],
                 hypothesis=claim, explanation="The review accepted B.",
                 supporting_evidence=[cite("review")], contradictory_evidence=[],
                 missing_information=["Review inputs"])
            for i, claim in enumerate(["Review lacked context", "Review overlooked the mismatch"])]


def provider(items):
    client = Mock(model="mock")
    client.complete.return_value = dict(
        choices=[dict(message=dict(content=json.dumps(dict(hypotheses=items))))],
        usage={"prompt_tokens": 25})
    return client


@pytest.mark.parametrize("decision", ["FAIL", "GAP"])
def test_links_blinding_and_export(tmp_path, decision):
    case, prior, saved = inputs(decision)
    prior["scenario"] = "private-label"
    client = provider(candidates(prior))
    rows = run({"opaque": case}, [prior], [saved], tmp_path / "result", client)
    assert rows == json.loads((tmp_path / "result.pretty.json").read_text())
    assert rows == [json.loads((tmp_path / "result.jsonl").read_text())]
    assert rows[0]["status"] == "generated" and len(rows[0]["hypotheses"]) == 2
    client.complete.assert_called_once()
    payload = client.complete.call_args.args[1]
    assert "opaque" not in payload and "private-label" not in payload
    assert {"graph", "expectations", "judgments", "findings", "trace"} <= json.loads(payload).keys()
    with pytest.raises(ValueError):
        run({"opaque": case}, [prior, prior], [saved], tmp_path / "other", client)


def test_clean_baseline():
    client = provider([])
    row = generate(*inputs("PASS"), client)
    assert row["status"] == "no_symptoms" and row["hypotheses"] == []
    client.complete.assert_not_called()


@pytest.mark.parametrize("changes", [
    {"hypothesis_id": "h0"}, {"hypothesis": " Review lacked context "},
    {"finding_ids": ["invented"]}, {"supporting_evidence": []},
    {"contradictory_evidence": [cite("unknown")]}, {"ranking": 1},
    {"supporting_evidence": [dict(cite("review"), field_path="missing")]},
])
def test_invalid_response(changes):
    case, prior, saved = inputs()
    items = candidates(prior)
    items[1].update(changes)
    row = generate(case, prior, saved, provider(items))
    assert "evaluation_error" in row and "hypotheses" not in row


def test_stale_trace_and_private_case():
    case, prior, saved = inputs()
    client = provider([])
    assert "evaluation_error" in generate(case, prior, dict(saved, traces=[]), client)
    assert "evaluation_error" in generate(dict(case, scenario="secret"), prior, saved, client)
    client.complete.assert_not_called()


def test_no_fallback():
    case, prior, saved = inputs()
    client = provider(candidates(prior)[:1])
    assert "evaluation_error" in generate(case, prior, saved, client)
    client.complete.side_effect = httpx.ReadTimeout("timeout")
    assert "evaluation_error" in generate(case, prior, saved, client)
