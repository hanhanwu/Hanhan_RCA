"""Extract expectations from blinded cases without reading the private answer key."""
import argparse
import json
from pathlib import Path
from time import perf_counter

import httpx
from pydantic import ValidationError

from .llm import DeepInfra
from .prompts import EXTRACT
from .schemas import ExplainedExpectations, check_metadata


def sources(case):
    check_metadata(case)
    ids = [node["id"] for node in case["graph"]["nodes"]]
    if len(ids) != len(set(ids)):
        raise ValueError("Ambiguous node IDs")
    nodes = [{"id": n["id"], "event": n["event"], "content": n["content"]}
             for n in case["graph"]["nodes"]
             if n["event"] in {"retail.customer_message", "user_message", "instruction",
                               "business_rule", "tool_contract", "state_transition_rule"}]
    if not any(n["event"] in {"retail.customer_message", "user_message"}
               and n["content"] == case["request"] for n in nodes):
        raise ValueError("Missing request evidence")
    reference = case.get("reference") or {"status": "unavailable"}
    return {"graph": {"nodes": nodes}, "reference": reference}


def extract(case, client):
    started = perf_counter()
    row = {"model": client.model, "usage": {}}
    try:
        evidence = sources(case)
        reply = client.complete(EXTRACT, json.dumps(evidence))
        usage = reply.get("usage") or {}
        row["usage"] = {k: usage.get(k) for k in ("prompt_tokens", "completion_tokens",
                                                   "estimated_cost")}
        choice = reply["choices"][0]
        if choice.get("finish_reason", "stop") != "stop":
            raise ValueError("Incomplete model response")
        result = ExplainedExpectations.model_validate_json(choice["message"]["content"])
        result.validate_evidence(evidence)
        row.update(result.model_dump())
    except ValidationError as exc:
        row["evaluation_error"] = str(exc.errors(include_input=False, include_context=False))
    except (httpx.HTTPError, ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
        row["evaluation_error"] = f"{type(exc).__name__}: {exc}"
    row["seconds"] = round(perf_counter() - started, 3)
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cases", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    client = DeepInfra()
    cases = json.loads(args.cases.read_text())
    pretty = args.output.with_suffix(".pretty.json")
    if pretty.exists() or pretty == args.output:
        raise FileExistsError(pretty)
    results = []
    with args.output.open("x") as output:
        for key, case in cases.items():
            row = extract(case, client)
            results.append({"case": key, **row})
            print(json.dumps(results[-1]), file=output, flush=True)
            print(key, row.get("evaluation_error", "validated"), flush=True)
    with pretty.open("x") as stream:
        print(json.dumps(results, indent=2), file=stream)


if __name__ == "__main__":
    main()
