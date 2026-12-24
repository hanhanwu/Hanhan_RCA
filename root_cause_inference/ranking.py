"""Assess blinded Step 3 hypotheses and validate one diagnostic order per scenario."""
import argparse
import hashlib
import json
import re
from pathlib import Path
from time import perf_counter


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
    ids = set(expected)
    for a in assessments:
        mentioned = set(re.findall(r"\bh[0-9]+\b", " ".join(a.reasons).lower()))
        if not mentioned <= ids:
            raise ValueError("Reasoning refers to an unknown hypothesis")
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


def ranking_input(graph, case, saved):
    payload = dict(nodes=[dict(id=k, **n) for k, n in graph.nodes(data=True)],
                   edges=[dict(start=a, end=b, **e) for a, b, e in graph.edges(data=True)],
                   reference=case.get("reference"), traces=saved["traces"],
                   checkpoints=saved["checkpoints"])
    check_metadata(payload)
    digest = hashlib.sha256((RANK + json.dumps(payload, sort_keys=True)).encode()).hexdigest()
    return payload, digest


def validate_model(graph, saved, case=None, trace=None):
    validate_saved(graph, saved)
    if case is not None and saved.get("input_digest") != ranking_input(graph, case, trace)[1]:
        raise ValueError("Ranking input does not match current evidence and prompt")
    if saved["rankings"]:
        if saved.get("called") is not True or not saved.get("model") or not saved.get("input_digest"):
            raise ValueError("Model-generated rankings required")
    elif saved.get("called") is not False:
        raise ValueError("Unexpected call for empty case")


def generate(folder, output, client, resume=False):
    inputs = load_inputs(folder)
    mappings = indexed(folder / "layer3-step3.jsonl")
    if inputs.keys() != mappings.keys():
        raise ValueError("Mismatched Step 3 cases")
    prior = indexed(output) if resume and output.exists() else {}
    if prior.keys() - inputs.keys():
        raise ValueError("Unknown cases in saved rankings")
    with output.open("a" if resume else "x") as stream:
        for uid, args in inputs.items():
            case, saved, candidates = args
            graph = build_graph(*args, mappings[uid])
            payload, digest = ranking_input(graph, case, saved)
            if uid in prior:
                validate_model(graph, prior[uid])
                if prior[uid]["input_digest"] != digest or prior[uid].get("model", client.model) != client.model:
                    raise ValueError("Changed evidence, prompt or model. Use a fresh output path.")
                continue
            row = dict(case=uid, called=bool(candidates["hypotheses"]), usage={}, input_digest=digest)
            start = perf_counter()
            if row["called"]:
                row["model"] = client.model
                prompt = RANK
                row["attempts"] = []
                for attempt in range(3):
                    result = client.complete(prompt, json.dumps(payload))
                    usage = result.get("usage") or {}
                    row["attempts"].append(usage)
                    try:
                        choice = result["choices"][0]
                        if choice.get("finish_reason", "stop") != "stop":
                            raise ValueError("Incomplete response")
                        items = Assessments.model_validate_json(choice["message"]["content"]).assessments
                        row["rankings"] = rank(graph, items)
                        row["usage"] = usage
                        break
                    except (ValueError, KeyError, TypeError, IndexError) as exc:
                        if attempt == 2:
                            raise
                        prompt = RANK + "\nPrevious output failed validation. " + str(exc)[:250]
            else:
                row["rankings"] = rank(graph, [])
            validate_model(graph, row)
            row["seconds"] = round(perf_counter() - start, 3)
            print(json.dumps(row), file=stream, flush=True)
            print(uid, len(row["rankings"]), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    generate(args.folder, args.output, DeepInfra(), args.resume)
