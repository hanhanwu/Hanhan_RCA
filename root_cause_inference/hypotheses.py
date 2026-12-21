"""Generate alternatives from matching blinded cases, assessments and Step 1 traces."""
import argparse
import json
from pathlib import Path
from time import perf_counter

import httpx
from pydantic import ValidationError

from failure_detection.llm import DeepInfra
from failure_detection.schemas import AssessedTurn, check_metadata
from .prompts import GENERATE
from .schemas import Alternatives, TraceResult
from .tracing import trace


def generate(case, assessment, saved, client):
    start = perf_counter()
    row = {"model": client.model, "usage": {}, "called": False}
    try:
        if "evaluation_error" in saved or "evaluation_error" in assessment:
            raise ValueError("Upstream evaluation error")
        recorded = TraceResult.model_validate({k: saved[k] for k in TraceResult.model_fields})
        if recorded != trace(case, assessment):
            raise ValueError("Step 1 trace does not match this case and assessment")
        turn = AssessedTurn.model_validate({k: assessment[k] for k in AssessedTurn.model_fields})
        if not recorded.traces:
            if recorded.outcome != "successful":
                raise ValueError("No traceable symptom for non-successful outcome")
            row.update(status="no_symptoms", hypotheses=[])
        else:
            evidence = {k: case[k] for k in ("request", "reply", "graph", "reference") if k in case}
            evidence.update(turn.model_dump())
            # The full graph and judgments above already contain the underlying records.
            evidence["trace"] = recorded.model_dump(exclude={"nodes", "edges", "expectations"})
            check_metadata(evidence)
            row["called"] = True
            reply = client.complete(GENERATE, json.dumps(evidence))
            usage = reply.get("usage") or {}
            row["usage"] = {k: usage.get(k) for k in ("prompt_tokens", "completion_tokens",
                                                       "estimated_cost")}
            choice = reply["choices"][0]
            if choice.get("finish_reason", "stop") != "stop":
                raise ValueError("Incomplete hypothesis response")
            result = Alternatives.model_validate_json(choice["message"]["content"])
            result.validate_for(case, [f.finding_id for f in turn.findings])
            row.update(status="generated", **result.model_dump())
    except ValidationError as exc:
        row["evaluation_error"] = str(exc.errors(include_input=False, include_context=False))
    except (httpx.HTTPError, ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
        row["evaluation_error"] = f"{type(exc).__name__}: {exc}"
    row["seconds"] = round(perf_counter() - start, 3)
    return row


def run(cases, assessments, traces, prefix, client):
    def index(rows):
        indexed = {r["case"]: r for r in rows}
        if len(indexed) != len(rows) or indexed.keys() != cases.keys():
            raise ValueError("Case IDs must match exactly once across inputs")
        return indexed

    prior, saved = index(assessments), index(traces)
    results = []
    with (Path(f"{prefix}.jsonl").open("x") as stream,
          Path(f"{prefix}.pretty.json").open("x") as pretty):
        for uid, case in cases.items():
            row = {"case": uid, **generate(case, prior[uid], saved[uid], client)}
            results.append(row)
            print(json.dumps(row), file=stream, flush=True)
            print(uid, row.get("evaluation_error", row.get("status")), flush=True)
        print(json.dumps(results, indent=2), file=pretty)
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("cases", "assessments", "traces", "prefix"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    rows = run(json.loads(args.cases.read_text()),
               list(map(json.loads, args.assessments.read_text().splitlines())),
               list(map(json.loads, args.traces.read_text().splitlines())), args.prefix, DeepInfra())
    if any("evaluation_error" in r for r in rows):
        raise SystemExit(1)
