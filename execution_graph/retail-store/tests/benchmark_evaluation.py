"""Evaluate individual blinded inputs without case IDs, private labels or bundle access."""

import re
from typing import Literal, TypedDict


class Prediction(TypedDict):
    correct: bool | None
    outcome: Literal["successful", "recovered", "degraded", "failed", "unresolved"]
    faults: list[str] | None  # Unique categories per turn. None for the answer-only method.


def answer_correctness(reply, reference):
    match = re.fullmatch(r"Your order is expected (\w+)\.", reply)
    if not match or reference.get("status") != "available":
        return None
    values = {row.get("value") for row in reference.get("references", [])}
    if len(values) != 1 or None in values:
        return None
    return match[1] in values


def answer_only(case) -> Prediction:
    correct = answer_correctness(case["reply"], case.get("reference") or {})
    return {"correct": correct, "outcome": "failed" if correct is False else "unresolved",
            "faults": None}


def delivery(values):
    if len(values) != 1 or not values[0]:
        return None
    return re.search(r"Order (\d+).*?expected (\w+)", values[0])


def delivery_summary(values):
    if values == [""]:
        return "Empty"
    match = delivery(values)
    return f"{match[1]} · {match[2]}" if match else "Unknown"


def review_rows(case):
    """Private report diagnostics only. Compare each draft with its own linked inputs."""
    order = re.search(r"\border\s+#?(\d+)\b", case["request"], re.I)
    requested = order[1] if order else "Unknown"
    graph = case["graph"]
    nodes = {n["id"]: n for n in graph["nodes"]}
    for review in nodes.values():
        if review["event"] != "retail.message_reviewed":
            continue
        models = [e["from"] for e in graph["edges"]
                  if e["kind"] == "draft_to_review" and e["to"] == review["id"]]
        results = [nodes[e["from"]] for e in graph["edges"]
                   if e["kind"] == "tool_output_to_model" and e["to"] in models]
        inputs = []
        if len(models) == len(results) == 1 and results[0].get("call"):
            inputs = [m.get("content") for m in nodes[models[0]]["tool_inputs"]
                      if m.get("call") == results[0]["call"]]
        received = delivery(inputs)
        draft = review.get("draft") or ""
        proposed = re.fullmatch(r"Your order is expected (\w+)\.", draft)
        consistent = received[2] == proposed[1] if received and proposed else None
        correct = answer_correctness(draft, case.get("reference") or {})
        passed = review.get("passed")
        assessment = "Unknown"
        if correct is not None and passed is not None:
            if passed and not correct:
                if consistent is False:
                    assessment = "❌ Incorrect"
                elif consistent and order:
                    assessment = ("⚠️ Missed order mismatch" if received[1] != requested
                                  else "⚠️ Depends on available evidence")
            else:
                assessment = "✅ Correct" if passed == correct else "❌ Incorrect"
        mark = {True: "✅", False: "❌", None: "Unknown"}
        yield (requested, delivery_summary([r.get("result") for r in results]),
               delivery_summary(inputs), draft, mark[consistent], mark[correct],
               {True: "Accepted", False: "Rejected", None: "Unknown"}[passed], assessment)
