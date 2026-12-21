"""Independent semantic review. Never load private criteria here."""
import json
from time import perf_counter

import httpx

from .prompts import REVIEW
from .schemas import AssessedTurn, ExplanationReview


def review(case, prior, client):
    start = perf_counter()
    row = {"model": client.model, "usage": {}}
    try:
        result = AssessedTurn.model_validate({k: prior[k] for k in AssessedTurn.model_fields})
        result.validate_evidence(case)
        evidence = {k: case[k] for k in ("graph", "reference", "request", "reply") if k in case}
        reply = client.complete(REVIEW, json.dumps(dict(evidence=evidence, result=result.model_dump())))
        usage = reply.get("usage") or {}
        row["usage"] = {k: usage.get(k) for k in ("prompt_tokens", "completion_tokens", "estimated_cost")}
        choice = reply["choices"][0]
        if choice.get("finish_reason", "stop") != "stop":
            raise ValueError("Incomplete review")
        report = ExplanationReview.model_validate_json(choice["message"]["content"])
        report.validate_nodes(case)
        row["review"] = report.model_dump()
    except (httpx.HTTPError, ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
        row["evaluation_error"] = str(exc)
    row["seconds"] = round(perf_counter() - start, 3)
    return row
