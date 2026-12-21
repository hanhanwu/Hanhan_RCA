"""Detect discrepancies from a blinded graph export and its Step 2 JSONL."""
import argparse
import json
from pathlib import Path
from time import perf_counter

import httpx
from pydantic import ValidationError

from .expectations import sources
from .llm import DeepInfra
from .prompts import DETECT
from .schemas import ExplainedExpectations, FindingSet, JudgmentResponse, check_metadata


def absent_fields(nodes):
    """Expose differences in captured keys without assigning a semantic status."""
    by_event = {}
    for node in nodes:
        by_event.setdefault(node["event"], set()).update(node)
    return {n["id"]: sorted(missing) for n in nodes
            if (missing := by_event[n["event"]] - n.keys())}


def required_checks(nodes):
    """Index observed boundaries, without deciding whether any check passes."""
    checks = {}
    for node in nodes:
        event = node["event"]
        if event == "tool.called":
            names = ["tool_argument"]
        elif event == "tool.result":
            names = ["tool_result"]
        elif node.get("drafts"):
            names = ["coordination", "generation"]
            inputs = node.get("tool_inputs") or []
            if not inputs or any(item.get("content") in (None, "") for item in inputs):
                names.extend(["accuracy", "grounding"])
        elif "passed" in node and "draft" in node:
            names = ["verification"]
        else:
            continue
        for name in names:
            checks[f'{node["id"]}-{name}'] = (
                "generation" if name in ("accuracy", "grounding") else name)
    return checks


def detect(case, prior, client):
    start = perf_counter()
    row = {"model": client.model, "usage": {}}
    try:
        if prior.get("evaluation_error") or not prior.get("expectations"):
            raise ValueError("No valid Step 2 output")
        expected = ExplainedExpectations(expectations=prior["expectations"])
        expected.validate_evidence(sources(case))
        evidence = {k: case[k] for k in ("graph", "reference", "request", "reply") if k in case}
        evidence.update(expected.model_dump())
        missing = absent_fields(case["graph"]["nodes"])
        if missing:
            evidence["fields_absent_relative_to_peer_nodes"] = missing
        checks = required_checks(case["graph"]["nodes"])
        evidence["required_checks"] = checks
        check_metadata(evidence)
        prompt = DETECT
        if missing:
            prompt += ("\nFor nodes in fields_absent_relative_to_peer_nodes, cite the entire "
                       "node with source_type and node_id only. Omit field_path in ALL "
                       "citations to these nodes. An absent key cannot be cited.")
        reply = client.complete(prompt, json.dumps(evidence))
        usage = reply.get("usage") or {}
        row["usage"] = {k: usage.get(k) for k in ("prompt_tokens", "completion_tokens",
                                                   "estimated_cost")}
        choice = reply["choices"][0]
        if choice.get("finish_reason", "stop") != "stop":
            raise ValueError("Incomplete model response")
        output = JudgmentResponse.model_validate_json(choice["message"]["content"])
        returned = {item.judgment_id: item.category for item in output.judgments}
        if any(returned.get(k) != v for k, v in checks.items()):
            raise ValueError("Missing or misclassified required checks")
        result = FindingSet(expectations=expected.expectations, judgments=output.judgments,
                            findings=output.project(expected.expectations))
        result.validate_evidence(case)
        row.update(result.model_dump())
    except ValidationError as exc:
        row["evaluation_error"] = str(exc.errors(include_input=False, include_context=False))
    except (httpx.HTTPError, ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
        row["evaluation_error"] = f"{type(exc).__name__}: {exc}"
    row["seconds"] = round(perf_counter() - start, 3)
    return row


def run(cases, rows, prefix, client):
    prior = {r["case"]: r for r in rows}
    if len(prior) != len(rows) or cases.keys() != prior.keys():
        raise ValueError("Step 2 IDs must match the graph export exactly once")
    results = []
    with Path(f"{prefix}.jsonl").open("x") as stream:
        for key, case in cases.items():
            row = {"case": key, **detect(case, prior[key], client)}
            print(json.dumps(row), file=stream, flush=True)
            results.append(row)
            print(key, row.get("evaluation_error", "validated"), flush=True)
    with Path(f"{prefix}.pretty.json").open("x") as stream:
        print(json.dumps(results, indent=2), file=stream)
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cases", type=Path)
    parser.add_argument("step2", type=Path)
    parser.add_argument("prefix", type=Path)
    args = parser.parse_args()
    run(json.loads(args.cases.read_text()),
        [json.loads(line) for line in args.step2.read_text().splitlines()],
        args.prefix, DeepInfra())
