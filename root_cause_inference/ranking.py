"""Assess blinded Step 3 hypotheses and validate one diagnostic order per scenario."""
import argparse
import json
from pathlib import Path
from time import perf_counter

import httpx

from failure_detection.llm import DeepInfra
from failure_detection.schemas import check_metadata
from .causal_graph import build_graph, indexed, load_inputs
from .prompts import RANK
from .schemas import Assessment, Assessments, CitationSet


def rank(graph, assessments):
    order = {k: i for i, (k, n) in enumerate(graph.nodes(data=True)) if n["layer"] == "workflow"}
    expected = {n["record"]["hypothesis_id"]: n for _, n in graph.nodes(data=True)
                if n["layer"] == "hypothesis"}
    refs = [e for a in assessments for e in a.evidence]
    CitationSet(expectations=[], references=refs).validate_evidence(
        {"graph": {"nodes": [graph.nodes[k]["record"] for k in order]}})
    rows = []
    for a in assessments:
        node = expected.pop(a.hypothesis_id, None)
        if not node or any(e.node_id not in order for e in a.evidence):
            raise ValueError("Unknown or repeated assessment or invalid workflow evidence")
        directions = {e.direction for e in a.evidence}
        if (a.decision == "retained" and "supports" not in directions or
                a.decision == "rejected" and "against" not in directions):
            raise ValueError("Missing directional evidence for " + a.hypothesis_id)
        if (a.decision == "retained") != (a.rank is not None):
            raise ValueError("Only retained hypotheses must have a rank")
        row = a.model_dump(exclude={"evidence"})
        row["evidence"] = sorted((e.model_dump(exclude_none=True) for e in a.evidence),
                                 key=lambda e: order[e["node_id"]])
        row.update(role=node["role"], hypothesis=node["record"]["hypothesis"],
                   finding_ids=node["record"]["finding_ids"])
        rows.append(row)
    if expected:
        raise ValueError(f"Missing assessments {list(expected)}")
    ranks = sorted(r["rank"] for r in rows if r["rank"] is not None)
    if ranks != list(range(1, len(ranks) + 1)):
        raise ValueError("Scenario ranks must be unique and consecutive from 1")
    return sorted(rows, key=lambda r: (r["rank"] or len(rows) + 1, r["decision"] == "rejected",
                                       r["hypothesis_id"]))


def validate_saved(graph, saved):
    rows = saved["rankings"]
    items = [Assessment.model_validate({k: r[k] for k in Assessment.model_fields}) for r in rows]
    if rows != rank(graph, items):
        raise ValueError("Saved ranks or workflow order do not match the graph")


def generate(folder, output, client):
    inputs = load_inputs(folder)
    mappings = indexed(folder / "layer3-step3.jsonl")
    if inputs.keys() != mappings.keys():
        raise ValueError("Mismatched Step 3 cases")
    with output.open("x") as stream:
        for uid, args in inputs.items():
            case, saved, candidates = args
            graph = build_graph(*args, mappings[uid])
            payload = dict(nodes=[dict(id=k, **n) for k, n in graph.nodes(data=True)],
                           edges=[dict(start=a, end=b, **e) for a, b, e in graph.edges(data=True)],
                           reference=case.get("reference"), traces=saved["traces"],
                           checkpoints=saved["checkpoints"])
            check_metadata(payload)
            row = dict(case=uid, called=bool(candidates["hypotheses"]), usage={})
            start = perf_counter()
            try:
                items = []
                if row["called"]:
                    row["model"] = client.model
                    result = client.complete(RANK, json.dumps(payload))
                    row["usage"] = result.get("usage") or {}
                    choice = result["choices"][0]
                    if choice.get("finish_reason", "stop") != "stop":
                        raise ValueError("Incomplete response")
                    items = Assessments.model_validate_json(choice["message"]["content"]).assessments
                row["rankings"] = rank(graph, items)
            except (httpx.HTTPError, ValueError, KeyError, TypeError, IndexError) as exc:
                row["evaluation_error"] = str(exc)
            row["seconds"] = round(perf_counter() - start, 3)
            print(json.dumps(row), file=stream, flush=True)
            print(uid, row.get("evaluation_error", len(row.get("rankings", []))), flush=True)
            if "evaluation_error" in row:
                raise ValueError(row["evaluation_error"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    generate(args.folder, args.output, DeepInfra())
