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
    cases = set()
    count = 0
    for path in (ROOT / "demo").glob("*.json"):
        if path.name.endswith("-ranking.json"):
            continue
        doc = json.loads(path.read_text())
        row = doc["ranking"]
        assert row["case"] not in cases
        cases.add(row["case"])
        ranking.validate_model(graph_for(doc), row)
        count += len(row["rankings"])
        data = json.loads(path.with_name(path.stem + "-ranking.json").read_text())
        assert data["scenario"] == path.stem and data["rankings"] == row["rankings"]
        assert not path.with_name(path.stem + "-table.html").exists()
    assert len(cases) == 9 and count == 40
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
    with pytest.raises(ValueError, match="unknown hypothesis"):
        ranking.rank(graph, [items[0].model_copy(update={"reasons": ["Compare H99"]}), *items[1:]])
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

def test_no_manual_fallback():
    doc = json.loads((ROOT / "demo/wrong_draft.json").read_text())
    graph = graph_for(doc)
    with pytest.raises(ValueError, match="Model-generated"):
        ranking.validate_model(graph, dict(doc["ranking"], called=False))
    with pytest.raises(ValueError, match="current evidence"):
        ranking.validate_model(graph, doc["ranking"], {}, {"traces": [], "checkpoints": []})


def test_comparison_current():
    from root_cause_inference.compare_rankings import compare
    assert compare() == (ROOT / "RANKING_COMPARISON.md").read_text()

def test_resume_and_export_agree(tmp_path):
    folder = ROOT.parent / "execution_graph/retail-store/parlant-data/benchmark-02/graphs"
    ledger = folder / "layer3-step4-model.jsonl"
    if not ledger.exists():
        pytest.skip("Local model ledger absent")
    rows = ranking.indexed(ledger)
    for file in (ROOT / "demo").glob("*-ranking.json"):
        doc = json.loads(file.read_text())
        row = rows.pop(doc["case"])
        assert row == {k: doc[k] for k in row}
    assert not rows
    client = Mock(model=row.get("model") or next(r["model"] for r in ranking.indexed(ledger).values() if r["called"]))
    copy = tmp_path / ledger.name
    copy.write_bytes(ledger.read_bytes())
    ranking.generate(folder, copy, client, resume=True)
    client.complete.assert_not_called()
    assert copy.read_bytes() == ledger.read_bytes()
