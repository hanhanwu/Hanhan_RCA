"""Assess answer correctness and execution outcome from a blinded Step 3 export."""
import argparse
import json
from pathlib import Path
from time import perf_counter

import httpx
from pydantic import ValidationError

from .detection import required_checks
from .expectations import sources
from .llm import DeepInfra
from .prompts import ASSESS
from .schemas import AssessedTurn, ExplainedAssessment, ExplainedExpectations, FindingSet


def assess(case, prior, client):
    start = perf_counter()
    row = {"model": client.model, "usage": {}}
    try:
        if prior.get("evaluation_error") or not prior.get("judgments"):
            raise ValueError("No valid Step 3 output")
        upstream = FindingSet.model_validate({k: prior[k] for k in
                                              ("expectations", "judgments", "findings")})
        ExplainedExpectations(expectations=upstream.expectations).validate_evidence(sources(case))
        upstream.validate_evidence(case)
        checks = required_checks(case["graph"]["nodes"])
        actual = {j.judgment_id: j.category for j in upstream.judgments}
        if not checks.items() <= actual.items():
            raise ValueError("Incomplete Step 3 checks")
        evidence = {k: case[k] for k in ("request", "reply", "graph", "reference") if k in case}
        evidence.update(upstream.model_dump())
        reply = client.complete(ASSESS, json.dumps(evidence))
        usage = reply.get("usage") or {}
        row["usage"] = {k: usage.get(k) for k in ("prompt_tokens", "completion_tokens",
                                                   "estimated_cost")}
        choice = reply["choices"][0]
        if choice.get("finish_reason", "stop") != "stop":
            raise ValueError("Incomplete model response")
        verdict = ExplainedAssessment.model_validate_json(choice["message"]["content"])
        result = AssessedTurn(**upstream.model_dump(), assessment=verdict)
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
        raise ValueError("Step 3 IDs must match the graph export exactly once")
    results = []
    with (Path(f"{prefix}.jsonl").open("x") as stream,
          Path(f"{prefix}.pretty.json").open("x") as pretty):
        for key, case in cases.items():
            row = {"case": key, **assess(case, prior[key], client)}
            print(json.dumps(row), file=stream, flush=True)
            results.append(row)
            print(key, row.get("evaluation_error", "validated"), flush=True)
        print(json.dumps(results, indent=2), file=pretty)
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cases", type=Path)
    parser.add_argument("step3", type=Path)
    parser.add_argument("prefix", type=Path)
    args = parser.parse_args()
    run(json.loads(args.cases.read_text()),
        [json.loads(line) for line in args.step3.read_text().splitlines()],
        args.prefix, DeepInfra())
