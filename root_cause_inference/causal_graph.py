"""Overlay proposed relationships on an independent copy of a blinded execution."""
import argparse
import json
from pathlib import Path
from time import perf_counter
from typing import Literal

import httpx
import networkx as nx
from pydantic import Field

from failure_detection.llm import DeepInfra
from failure_detection.schemas import Contract, Text, check_metadata
from .prompts import RELATIONSHIPS
from .schemas import Alternatives, TraceResult


class Target(Contract):
    node_id: Text
    justification: Text
    support: list[Text]
    against: list[Text]


class Link(Contract):
    hypothesis_id: Text
    role: Literal["origin", "propagation", "safeguard", "uncertain", "recovery"]
    summary: Text
    targets: list[Target] = Field(min_length=1)


class Mapping(Contract):
    links: list[Link]

    def validate_for(self, ids, hypotheses):
        if len(self.links) != len(hypotheses) or {l.hypothesis_id for l in self.links} != hypotheses:
            raise ValueError("Expected exactly one mapping per hypothesis")
        for link in self.links:
            if len({t.node_id for t in link.targets}) != len(link.targets):
                raise ValueError("Repeated target")
            for t in link.targets:
                if not (t.support or t.against) or not {t.node_id, *t.support, *t.against} <= ids:
                    raise ValueError("Missing or unknown target evidence")


def map_turn(case, saved, candidates, client):
    check_metadata(case)
    trace = TraceResult.model_validate({k: saved[k] for k in TraceResult.model_fields})
    items = candidates["hypotheses"]
    if not items and not trace.traces and trace.outcome == "successful":
        return dict(links=[], called=False, usage={}, seconds=0)
    alternatives = Alternatives(hypotheses=items)
    alternatives.validate_for(case, [s.finding_id for s in trace.traces if s.finding_id])
    evidence = dict(graph=case["graph"], reference=case.get("reference"),
                    symptoms=[s.model_dump() for s in trace.traces], hypotheses=items)
    check_metadata(evidence)
    start = perf_counter()
    response = client.complete(RELATIONSHIPS, json.dumps(evidence))
    choice = response["choices"][0]
    if choice.get("finish_reason", "stop") != "stop":
        raise ValueError("Incomplete response")
    mapping = Mapping.model_validate_json(choice["message"]["content"])
    mapping.validate_for({n["id"] for n in case["graph"]["nodes"]},
                         {h.hypothesis_id for h in alternatives.hypotheses})
    return dict(**mapping.model_dump(), called=True, model=client.model,
                usage=response.get("usage") or {}, seconds=round(perf_counter()-start, 3))


def indexed(path):
    rows = list(map(json.loads, path.read_text().splitlines()))
    result = {r["case"]: r for r in rows}
    if len(rows) != len(result) or any("evaluation_error" in r for r in rows):
        raise ValueError(f"Invalid upstream file {path}")
    return result


def load_inputs(folder):
    cases = {}
    for suffix, filename in [("", "cases"), ("-variants", "step3-variant-cases")]:
        data = json.loads((folder / f"{filename}.json").read_text())
        traces = indexed(folder / f"layer3-step1{suffix}.jsonl")
        hypotheses = indexed(folder / f"layer3-step2{suffix}.jsonl")
        if data.keys() != traces.keys() or data.keys() != hypotheses.keys() or cases.keys() & data.keys():
            raise ValueError("Input IDs do not match")
        for uid, case in data.items():
            cases[uid] = (case, traces[uid], hypotheses[uid])
    return cases


def generate(folder, output):
    client = DeepInfra()
    inputs = load_inputs(folder)
    with output.open("x") as stream:
        for uid, args in inputs.items():
            try:
                row = map_turn(*args, client)
            except (ValueError, KeyError, TypeError, IndexError, httpx.HTTPError) as exc:
                row = {"evaluation_error": str(exc)}
            print(json.dumps(dict(case=uid, **row)), file=stream, flush=True)
            print(uid, row.get("evaluation_error", len(row.get("links", []))), flush=True)


def build_graph(case, saved, candidates, mapping):
    """Return a MultiDiGraph overlay. Observed links retain their original direction."""
    ids = {node["id"] for node in case["graph"]["nodes"]}
    items = candidates["hypotheses"]
    if items:
        Alternatives(hypotheses=items).validate_for(case, [
            t["finding_id"] for t in saved["traces"] if t["finding_id"]])
    elif saved["traces"] or saved["outcome"] != "successful":
        raise ValueError("Missing alternatives")
    links = Mapping(links=mapping["links"])
    links.validate_for(ids, {h["hypothesis_id"] for h in items})
    graph = nx.MultiDiGraph()
    for node in case["graph"]["nodes"]:
        graph.add_node(node["id"], layer="workflow", record=node)
    for edge in case["graph"]["edges"]:
        if not {edge["from"], edge["to"]} <= ids:
            raise ValueError("Dangling execution edge")
        graph.add_edge(edge["from"], edge["to"], layer="observed", kind=edge["kind"])
    by_id = {h["hypothesis_id"]: h for h in items}
    caught = {c["node_id"] for c in saved["checkpoints"] if c["review_status"] == "caught"}
    for link in links.links:
        key = "hyp-" + link.hypothesis_id
        if key in graph:
            raise ValueError("Hypothesis ID collision")
        role = link.role
        # An observed rejection that caught the error belongs to the recovery path.
        if role == "safeguard" and all(t.node_id in caught for t in link.targets):
            role = "recovery"
        h = by_id[link.hypothesis_id]
        graph.add_node(key, layer="hypothesis", role=role, summary=link.summary, record=h)
        for target in link.targets:
            graph.add_edge(key, target.node_id, layer="suspected", kind="may_explain",
                           role=role, hypothesis_id=link.hypothesis_id, finding_ids=h["finding_ids"],
                           justification=target.justification, supporting_evidence=target.support,
                           contradictory_evidence=target.against, missing_information=h["missing_information"])
    for index, symptom in enumerate(saved["traces"]):
        if symptom["kind"] == "incorrect_reply" and symptom["node_id"] in ids:
            key = f"symptom-{index}"
            graph.add_node(key, layer="symptom", role="symptom", record=symptom,
                           summary='Incorrect reply: "' + case["reply"] + '"')
            graph.add_edge(symptom["node_id"], key, layer="assessment", kind="reported_symptom",
                           justification=symptom["explanation"])
    return graph


VARIANTS = {"a01": "missing_reference", "a02": "conflicting_references",
            "a03": "uncaptured_handoff", "a04": "empty_payload"}


def export(folder, mappings, output, rankings=None):
    from .viewer import render
    from .ranking import validate_model
    if not rankings and any(output.glob("*-ranking.json")):
        raise FileExistsError("Use a separate directory for unranked graphs")
    inputs = load_inputs(folder)
    maps = indexed(mappings)
    scores = indexed(rankings) if rankings else {}
    if rankings and scores.keys() != inputs.keys():
        raise ValueError("Ranking IDs do not match the graph export")
    if inputs.keys() != maps.keys():
        raise ValueError("Mapping IDs do not match the graph export")
    # Scenario names are added offline, after inference.
    labels = json.loads((folder.parent / "private/key.json").read_text())
    documents = {}
    for uid, (case, saved, candidates) in inputs.items():
        name = VARIANTS[uid] if uid in VARIANTS else labels[uid]["scenario"]
        if not name.replace("_", "").isalnum() or name in documents or name == "index":
            raise ValueError("Invalid scenario name")
        graph = build_graph(case, saved, candidates, maps[uid])
        documents[name] = dict(
            name=name, outcome=saved["outcome"], reference=case.get("reference"),
            nodes=[dict(id=k, **v) for k, v in graph.nodes(data=True)],
            edges=[{"from": a, "to": b, **v} for a, b, v in graph.edges(data=True)],
            checkpoints=saved["checkpoints"], trace=saved["traces"],
            inference={k: maps[uid][k] for k in ("called", "model", "usage", "seconds") if k in maps[uid]},
        )
        if rankings:
            validate_model(graph, scores[uid], case, saved)
            documents[name]["ranking"] = scores[uid]
    output.mkdir(parents=True, exist_ok=True)
    for name, doc in documents.items():
        (output / f"{name}.json").write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n")
        if rankings:
            data = dict(scenario=name, outcome=doc["outcome"], reference=doc["reference"], **doc["ranking"])
            (output / f"{name}-ranking.json").write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
        (output / f"{name}.html").write_text(render({name: doc}))
    (output / "index.html").write_text(render(documents))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("mappings", type=Path)
    parser.add_argument("--export", type=Path, help="Offline output directory, no model calls")
    parser.add_argument("--rankings", type=Path)
    args = parser.parse_args()
    if args.export:
        export(args.folder, args.mappings, args.export, args.rankings)
    else:
        generate(args.folder, args.mappings)
        indexed(args.mappings)
