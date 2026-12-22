import json
from pathlib import Path
from unittest.mock import Mock

import networkx as nx
import pytest

from root_cause_inference import ranking
from root_cause_inference.schemas import Assessment
from root_cause_inference.ranking_report import PLAN, section

ROOT = Path(__file__).resolve().parents[1]


def graph_for(doc):
    graph = nx.MultiDiGraph()
    for n in doc["nodes"]:
        graph.add_node(n["id"], **{k: v for k, v in n.items() if k != "id"})
    return graph


def test_saved_coverage_and_tables():
    saved = ranking.indexed(ROOT / "layer3-step4.jsonl")
    count = 0
    for path in (ROOT / "demo").glob("*.json"):
        if path.name.endswith("-ranking.json"):
            continue
        doc = json.loads(path.read_text())
        row = doc["ranking"]
        assert saved.pop(row["case"]) == row
        ranking.validate_saved(graph_for(doc), row)
        count += len(row["rankings"])
        data = json.loads(path.with_name(path.stem + "-ranking.json").read_text())
        assert data["scenario"] == path.stem and data["rankings"] == row["rankings"]
        assert not path.with_name(path.stem + "-table.html").exists()
    assert not saved and count == 40
    assert section() in PLAN.read_text()


def test_global_order_and_rejections():
    doc = json.loads((ROOT / "demo/wrong_draft.json").read_text())
    graph = graph_for(doc)
    rows = doc["ranking"]["rankings"]
    items = [Assessment(**{k: r[k] for k in Assessment.model_fields}) for r in rows]
    items[0].evidence.reverse()
    result = ranking.rank(graph, items)
    assert result == rows
    assert [r["rank"] for r in result] == [1, 2, 3, None, None]
    for invalid_rank in [1, 4, None]:
        with pytest.raises(ValueError):
            ranking.rank(graph, [items[0], items[1].model_copy(update={"rank": invalid_rank}), *items[2:]])
    with pytest.raises(ValueError):
        ranking.rank(graph, items[:-1] + [items[-1].model_copy(update={"rank": 4})])
    for invalid in [items[:-1], items + items[:1]]:
        with pytest.raises(ValueError):
            ranking.rank(graph, invalid)
    items[0].evidence[0].node_id = "ghost"
    with pytest.raises(ValueError):
        ranking.rank(graph, items)


def test_blinded_model_and_baseline(tmp_path, monkeypatch):
    docs = [json.loads((ROOT / f"demo/{name}.json").read_text()) for name in ("baseline", "wrong_order")]
    cases = {d["name"]: ({"scenario": d["name"]}, {"traces": [], "checkpoints": []},
                         {"hypotheses": d["ranking"]["rankings"]}) for d in docs}
    monkeypatch.setattr(ranking, "load_inputs", lambda _: cases)
    monkeypatch.setattr(ranking, "indexed", lambda _: cases)
    graphs = iter(map(graph_for, docs))
    monkeypatch.setattr(ranking, "build_graph", lambda *args: next(graphs))
    rows = docs[1]["ranking"]["rankings"]
    output = {"assessments": [{k: r[k] for k in Assessment.model_fields} for r in rows]}
    client = Mock(model="test")
    client.complete.return_value = {"choices": [{"message": {"content": json.dumps(output)}}]}
    path = tmp_path / "scores.jsonl"
    ranking.generate(tmp_path, path, client)
    client.complete.assert_called_once()
    assert "wrong_order" not in client.complete.call_args.args[1]
    baseline, assessed = map(json.loads, path.read_text().splitlines())
    assert not baseline["called"] and baseline["rankings"] == []
    assert assessed["rankings"] == rows
