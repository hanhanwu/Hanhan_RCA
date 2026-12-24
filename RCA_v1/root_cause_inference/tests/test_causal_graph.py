import json
from copy import deepcopy
from pathlib import Path
from unittest.mock import Mock

import pytest

from root_cause_inference.causal_graph import Mapping, build_graph, map_turn
from root_cause_inference.viewer import render


def inputs():
    node = {"id": "n1", "event": "review"}
    case = {"graph": {"nodes": [node], "edges": []}}
    trace = dict(outcome="failed", checkpoints=[], traces=[dict(
        kind="failure", node_id="n1", finding_id="f", explanation="Wrong reply",
        upstream_nodes=["n1"], first_divergences=["f"], backward_paths={"f": ["n1"]}, gaps=[])],
        nodes=[node], edges=[], divergences=[], evidence_gaps=[], expectations=[],
        first_divergences=["f"], recovery_nodes=[], limitations=[])
    items = dict(hypotheses=[dict(hypothesis_id=k, finding_ids=["f"], component="review",
                 hypothesis=claim, explanation="Passed", supporting_evidence=[
                     dict(source_type="execution_node", node_id="n1")],
                 contradictory_evidence=[], missing_information=["Reviewer inputs"])
                 for k, claim in [("h1", "Missing check"), ("h2", "Missing context")]])
    mapping = dict(links=[dict(hypothesis_id=k, role="safeguard", summary="Possible gap",
                   targets=[dict(node_id="n1", justification="Review missed it",
                                 support=["n1"], against=[])]) for k in ("h1", "h2")])
    return case, trace, items, mapping


def test_model_input_and_source_preservation():
    case, trace, items, mapping = inputs()
    original = deepcopy(case)
    client = Mock(model="test")
    client.complete.return_value = dict(choices=[dict(message=dict(content=json.dumps(mapping)))])
    result = map_turn(case, dict(trace, case="private-id"), dict(items, scenario="private-label"), client)
    payload = client.complete.call_args.args[1]
    assert "private-id" not in payload and "private-label" not in payload
    graph = build_graph(case, trace, items, result)
    assert graph.number_of_nodes() == 3 and graph.number_of_edges() == 2
    assert graph.nodes["hyp-h1"]["record"] == items["hypotheses"][0]
    assert case == original


@pytest.mark.parametrize("field,value", [
    ("node_id", "ghost"), ("support", []), ("against", ["ghost"])])
def test_reject_unlinked_or_invented_edges(field, value):
    *_, mapping = inputs()
    mapping["links"][0]["targets"][0][field] = value
    with pytest.raises(ValueError):
        Mapping(**mapping).validate_for({"n1"}, {"h1", "h2"})


def test_baseline_without_call_and_incomplete_coverage():
    case, trace, items, mapping = inputs()
    with pytest.raises(ValueError):
        build_graph(case, trace, items, {"links": mapping["links"][:1]})
    client = Mock()
    trace.update(outcome="successful", traces=[])
    assert not map_turn(case, trace, {"hypotheses": []}, client)["called"]
    client.complete.assert_not_called()


def test_offline_html_and_saved_graph_coverage():
    assert "</script><script>alert" not in render({"name": "</script><script>alert"})
    demo = Path(__file__).resolve().parents[1] / "demo"
    docs = [json.loads(p.read_text()) for p in demo.glob("*.json") if not p.name.endswith("-ranking.json")]
    assert len(docs) == 9
    assert sum(n["layer"] == "hypothesis" for d in docs for n in d["nodes"]) == 40
    for doc in docs:
        assert render({doc["name"]: doc}) == (demo / (doc["name"]+".html")).read_text()
        keys = {n["id"] for n in doc["nodes"]}
        assert all({e["from"], e["to"]} <= keys for e in doc["edges"])
        assert all(any(e["from"] == n["id"] and e["layer"] == "suspected"
                       for e in doc["edges"]) for n in doc["nodes"] if n["layer"] == "hypothesis")


def test_unranked_export_protects_ranked_demo(tmp_path):
    from root_cause_inference.causal_graph import export

    (tmp_path / "baseline-ranking.json").write_text("{}")
    with pytest.raises(FileExistsError, match="unranked"):
        export(tmp_path, tmp_path / "mappings.jsonl", tmp_path)
