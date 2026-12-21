"""Walk captured dependencies. No scenario labels, causal claims or new semantic calls."""
import argparse
import json
from pathlib import Path

import networkx as nx

from failure_detection.detection import required_checks
from failure_detection.schemas import AssessedTurn, EdgeReference, NodeReference
from .schemas import Checkpoint, Divergence, SymptomTrace, TraceResult

# Time order and shared context alone do not establish a dependency.
LINKS = {"model_requested_tool", "dispatched_tool", "tool_completed", "tool_output_to_model",
         "customer_message_to_model", "draft_to_review", "review_retry",
         "review_feedback_to_model", "reviewed_draft_emitted"}


def dependencies(graph):
    nodes = {n["id"]: n for n in graph["nodes"]}
    if len(nodes) != len(graph["nodes"]):
        raise ValueError("Duplicate node ID")
    dag = nx.DiGraph()
    dag.add_nodes_from(nodes)
    edges = []
    for edge in graph["edges"]:
        if edge["kind"] not in LINKS:
            continue
        src, dst = edge["from"], edge["to"]
        if src not in nodes or dst not in nodes:
            raise ValueError("Dependency endpoint absent from graph")
        dag.add_edge(src, dst)
        edges.append(EdgeReference(from_id=src, to_id=dst, kind=edge["kind"]))
    if not nx.is_directed_acyclic_graph(dag):
        raise ValueError("Cyclic dependencies prevent ordering divergences")
    return nodes, dag, edges


def argument_origin(node, judgment, nodes, edges):
    """Move back only across a unique, unchanged argument on the same call."""
    here = NodeReference(node_id=node["id"])
    args = node.get("arguments")
    if not node.get("call") or not node.get("tool_name") or not isinstance(args, dict):
        return here
    fields = [key for key, value in args.items() if value == judgment.observed_value
              and type(value) is type(judgment.observed_value) and key.isidentifier()]
    if len(fields) != 1:
        return here
    path = "arguments." + fields[0]
    here = NodeReference(node_id=node["id"], field_path=path)
    for kind in ("dispatched_tool", "model_requested_tool"):
        parents = [e.from_id for e in edges if e.to_id == here.node_id and e.kind == kind]
        if len(parents) != 1:
            break
        parent = nodes[parents[0]]
        requests = parent.get("requests", []) if kind == "model_requested_tool" else [parent]
        matches = [(i, req) for i, req in enumerate(requests) if req.get("call") == node["call"]]
        if len(matches) != 1:
            break
        index, req = matches[0]
        if req.get("arguments") != args or req.get("name", req.get("tool_name")) != node.get("tool_name"):
            break
        prefix = f"requests[{index}]." if kind == "model_requested_tool" else ""
        here = NodeReference(node_id=parent["id"], field_path=prefix + path)
    return here


def earliest(dag, locations, scope):
    """Return all minimal observed divergences, including independent branches."""
    candidates = {k: v for k, v in locations.items() if v in scope}
    positions = set(candidates.values())
    return sorted(k for k, v in candidates.items() if not positions.intersection(nx.ancestors(dag, v)))


def trace(case, row):
    if "evaluation_error" in row:
        raise ValueError("Upstream evaluation failed")
    turn = AssessedTurn.model_validate({k: row[k] for k in AssessedTurn.model_fields})
    turn.validate_evidence(case)
    if not turn.judgments:
        raise ValueError("Missing Layer 2 judgments")
    nodes, dag, edges = dependencies(case["graph"])
    order = list(nx.lexicographical_topological_sort(dag))
    judgments = {j.judgment_id: j for j in turn.judgments}
    checks = required_checks(nodes.values())
    if any(k not in judgments or judgments[k].category != v for k, v in checks.items()):
        raise ValueError("Incomplete Layer 2 checks")
    anchors = {k: k.rsplit("-", 1)[0] for k in checks}
    locations, gaps, divergences, symptoms, limits = {}, {}, [], [], []
    for finding in turn.findings:
        j = judgments[finding.judgment_id]
        node_id = anchors.get(j.judgment_id)
        if node_id is None:
            cited = {c.node_id for c in j.supporting_evidence if isinstance(c, NodeReference)}
            node_id = next(iter(cited)) if len(cited) == 1 else None
        if node_id is None:
            limits.append(f"No unique observation for {finding.finding_id}")
        if j.decision == "GAP":
            gaps[finding.finding_id] = node_id
        elif node_id:
            local = [c for c in j.supporting_evidence
                     if isinstance(c, NodeReference) and c.node_id == node_id]
            origin = local[0] if len(local) == 1 else NodeReference(node_id=node_id)
            if j.category == "tool_argument":
                origin = argument_origin(nodes[node_id], j, nodes, edges)
            locations[finding.finding_id] = origin.node_id
            explanation = (j.justification if origin.node_id == node_id else
                           "The same call ID, tool and arguments appear in the earlier request. "
                           + j.justification)
            divergences.append(Divergence(finding_id=finding.finding_id, checked_at=node_id,
                                          first_observed=origin, judgment=j, explanation=explanation))
        symptoms.append(("evidence_gap" if j.decision == "GAP" else "failure",
                         node_id, finding.finding_id, j.justification))

    assessment = turn.assessment
    if assessment.answer_correct is not True:
        emitted = [k for k, n in nodes.items() if case["reply"] in n.get("messages", [])]
        endpoint = emitted[0] if len(emitted) == 1 else None
        if not endpoint:
            limits.append("No unique captured emission for the final reply")
        symptoms.append(("incorrect_reply" if assessment.answer_correct is False else "unverified_reply",
                         endpoint, None, assessment.answer.justification))

    traces, keep = [], set()
    for kind, anchor, finding_id, reason in symptoms:
        scope = nx.ancestors(dag, anchor) | {anchor} if anchor else set()
        keep.update(scope)
        first = earliest(dag, locations, scope)
        paths = {k: list(reversed(nx.shortest_path(dag, locations[k], anchor))) for k in first}
        traces.append(SymptomTrace(kind=kind, node_id=anchor, finding_id=finding_id, explanation=reason,
                                   upstream_nodes=[k for k in reversed(order) if k in scope],
                                   first_divergences=first, backward_paths=paths,
                                   gaps=sorted(k for k, v in gaps.items() if v in scope or k == finding_id)))
    checkpoints = []
    for node_id in order:
        key = f"{node_id}-verification"
        if key not in checks:
            continue
        upstream = nx.ancestors(dag, node_id) | {node_id}
        linked = [k for k, v in {**locations, **gaps}.items() if v in upstream]
        if not linked:
            continue
        passed = nodes[node_id]["passed"]
        action = "accepted" if passed is True else "rejected" if passed is False else "unknown"
        judgment = judgments[key]
        status = "unassessed"
        if judgment.decision == "FAIL" and passed is True:
            status = "missed"
        elif judgment.decision == "PASS":
            status = "caught" if passed is False else "passed_local_check"
        checkpoints.append(Checkpoint(node_id=node_id, action=action, judgment=judgment,
                                      review_status=status,
                                      upstream_findings=linked))
        keep.update(upstream)
    recovery = [c.node_id for c in assessment.recovery_evidence if isinstance(c, NodeReference)]
    for node_id in recovery:
        keep.update(nx.ancestors(dag, node_id) | {node_id})
    for item in divergences:
        keep.update(c.node_id for c in item.judgment.supporting_evidence
                    if isinstance(c, NodeReference))
    if any(j.category == "coordination" and j.decision == "GAP" for j in turn.judgments):
        limits.append("Handoff evidence is incomplete. No dependency was added for missing input.")
    return TraceResult(outcome=assessment.outcome, expectations=turn.expectations,
                       traces=traces, divergences=divergences,
                       first_divergences=earliest(dag, locations, set(nodes)),
                       evidence_gaps=[j for j in judgments.values() if j.decision == "GAP"],
                       checkpoints=checkpoints, recovery_nodes=recovery,
                       nodes=[nodes[k] for k in order if k in keep],
                       edges=[e for e in edges if e.from_id in keep and e.to_id in keep],
                       limitations=limits)


def run(cases, rows, prefix):
    turns = {r["case"]: r for r in rows}
    if len(turns) != len(rows) or cases.keys() != turns.keys():
        raise ValueError("Each case requires one matching assessment")
    results = []
    for uid, case in cases.items():
        try:
            result = trace(case, turns[uid]).model_dump()
        except (ValueError, KeyError, TypeError) as exc:
            result = {"evaluation_error": str(exc)}
        results.append({"case": uid, **result})
    with (Path(f"{prefix}.jsonl").open("x") as stream,
          Path(f"{prefix}.pretty.json").open("x") as pretty):
        for result in results:
            print(json.dumps(result), file=stream)
        print(json.dumps(results, indent=2), file=pretty)
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cases", type=Path)
    parser.add_argument("assessments", type=Path)
    parser.add_argument("prefix", type=Path)
    args = parser.parse_args()
    results = run(json.loads(args.cases.read_text()),
                  [json.loads(line) for line in args.assessments.read_text().splitlines()], args.prefix)
    for result in results:
        print(result["case"], result.get("evaluation_error", result.get("first_divergences")))
    if any("evaluation_error" in r for r in results):
        raise SystemExit(1)
