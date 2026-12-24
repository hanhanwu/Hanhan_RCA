"""Offline Layer 4 investigation. Presentation labels are joined after testing."""
import json
import re
from runpy import run_path

from root_cause_inference.causal_graph import VARIANTS, build_graph, indexed, load_inputs
from root_cause_inference.ranking import validate_model
from .experiments import assess, removals, trials

from .paths import DATA, RANKINGS, STORE

FIXTURE = run_path(str(STORE / "experiments/fixture.py"))

# Finding, causal role, operation, predeclared prediction and acceptance test.
RULES = {
    "Bind": ("tool_argument", "origin", "Selection",
             "Extract the order number from the current request before dispatch.",
             "Lookup uses the requested order and its delivery reaches the reply."),
    "Refresh": ("tool_result", "origin", "Delivery",
                "Bypass the cached estimate and read the customer’s fixture catalog entry.",
                "Delivery agrees with the independent snapshot and reaches the reply."),
    "Ground": ("generation", "origin", "Draft 1",
               "Render the estimate directly from the structured tool result.",
               "The first draft matches the tool, passes review and needs no retry."),
    "Check": ("verification", "safeguard", "Review 1",
              "Compare the draft date with the tool date and request regeneration on mismatch.",
              "Review rejects the wrong date and accepts a grounded retry."),
}


def propose(findings, ranks):
    plans = {}
    for name, (category, role, target, action, prediction) in RULES.items():
        ids = [f["finding_id"] for f in findings if f["category"] == category]
        links = [r["hypothesis_id"] for r in ranks if r["role"] == role and r["rank"]
                 and set(ids).intersection(r["finding_ids"])]
        if links:
            plans[name] = dict(hypotheses=links, findings=ids, target=target, action=action,
                               prediction=prediction, purpose="mitigation" if role == "safeguard"
                               else "underlying fix", version=1)
    return plans


def gap(case):
    ref = case["reference"]
    if ref["status"] == "conflicting":
        return "Resolve which snapshot applied at lookup time before changing the backend."
    if ref["status"] != "available" or len(ref["references"]) != 1:
        return "Obtain the authoritative delivery record for the requested order at lookup time."
    nodes = case["graph"]["nodes"]
    results = [n for n in nodes if n["event"] == "tool.result"]
    if len(results) != 1:
        return "Identify a unique lookup and result before comparing runs."
    result = results[0]
    for n in nodes:
        if n.get("drafts"):
            inputs = n.get("tool_inputs")
            if not inputs:
                return "Capture the consumer input. Missing capture cannot establish payload loss."
            if len(inputs) != 1 or inputs[0]["call"] != result["call"]:
                return "Resolve which tool call supplied the draft."
            if not inputs[0].get("content"):
                return "Trace serialization and consumer lookup. The captured input is empty even though the reply agrees."
            if inputs[0]["content"] != result["result"]:
                return "Locate the transformation between the result and the draft input."
    return None


def investigate(uid, case, assessment, ranks, selected=None):
    findings = assessment["findings"]
    report = dict(case=uid, outcome=assessment["assessment"]["outcome"], findings=findings,
                  proposals={}, trials=[], gap=gap(case), conclusions=[])
    if not report["gap"]:
        try:
            order, = re.findall(r'order (\d+)', case["request"])
            ref = case["reference"]["references"][0]
            if ref["key"] != f"order/{order}/expected_delivery":
                raise ValueError("Reference belongs to another order")
            expected = ref["value"]
            before = FIXTURE["observe"](case)
            evaluate = lambda steps: assess(steps, order, expected)
            if set(evaluate(before)["findings"]) != {f["category"] for f in findings}:
                raise ValueError("Fixture and Layer 2 findings differ")
            plans = selected
            if plans is None:
                plans = propose(findings, ranks) if report["outcome"] == "failed" else {}
            report.update(order=order, expected=expected, proposals=plans, original=before)
            run = lambda changes: FIXTURE["execute"](case["request"], before, changes)
            report["trials"] = trials(uid, plans, before, run, evaluate)
            report["gap"] = report["trials"][0].get("error")
        except (KeyError, IndexError, ValueError, TypeError) as exc:
            report["gap"] = f"Check evidence alignment. {exc}"
    report["removals"] = removals(report["trials"])
    for t in report["trials"]:
        if t.get("error"):
            continue
        initial = set(report["trials"][0]["findings"])
        remaining = set(t["findings"])
        t["eliminated"] = sorted(initial - remaining)
        t["new"] = sorted(remaining - initial)
        t["first_change"] = next((d["role"] for d in t["diff"] if d["status"] != "unchanged"), None)
        t["criteria"] = {}
        for name in t["changes"]:
            check = {
                "Bind": t["steps"]["Lookup"][1] == order and t["steps"]["Delivery"][1] == expected,
                "Refresh": t["steps"]["Delivery"][1] == expected,
                "Ground": "generation" not in remaining and "Draft 2" not in t["steps"],
                "Check": "verification" not in remaining and "Draft 2" in t["steps"],
            }[name]
            t["criteria"][name] = ("untested" if name == "Check" and "generation" not in remaining
                                   else "met" if check and t["success"] else "missed")
    if selected is not None:
        return report
    for r in ranks:
        hid = r["hypothesis_id"]
        status, reason = "Unresolved", r["next_test"]
        if r["decision"] == "rejected":
            status, reason = "Contradicted", r["reasons"][0]
        for t in report["trials"]:
            if len(t["changes"]) != 1 or t.get("error"):
                continue
            name, = t["changes"]
            plan = report["proposals"][name]
            if hid not in plan["hypotheses"]:
                continue
            first = next((d for d in t["diff"] if d["status"] != "unchanged"), None)
            if first and first["role"] == plan["target"] and RULES[name][0] not in t["findings"]:
                reason = f"{name} changes {first['role']} first. " + reason
                if len(plan["hypotheses"]) > 1:
                    reason = f"{name} changes {first['role']} first. Several explanations predict this result."
                if len(plan["hypotheses"]) == 1:
                    status = "Supported at component level"
        report["conclusions"].append(dict(id=hid, hypothesis=r["hypothesis"], status=status,
                                          reason=reason, confidence=r["confidence"]))
    return report


def generate(investigator=investigate):
    maps = indexed(DATA / "layer3-step3.jsonl")
    scores = indexed(RANKINGS)
    assessments = indexed(DATA / "step4-assessments.jsonl") | indexed(DATA / "step4-variants.jsonl")
    reports = {}
    inputs = load_inputs(DATA)
    if scores.keys() != inputs.keys():
        raise ValueError("Incomplete or mismatched automated ranking run")
    for uid, (case, trace, candidates) in inputs.items():
        validate_model(build_graph(case, trace, candidates, maps[uid]), scores[uid], case, trace)
        if assessments[uid]["assessment"]["outcome"] != trace["outcome"]:
            raise ValueError(uid)
    for uid, (case, _, _) in inputs.items():
        reports[uid] = investigator(uid, case, assessments[uid], scores[uid]["rankings"])
    labels = json.loads((DATA.parent / "private/key.json").read_text())
    return {VARIANTS[k] if k in VARIANTS else labels[k]["scenario"]: v for k, v in reports.items()}
