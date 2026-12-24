"""Compare complete, ordered single-path projections. Unknown capture fails closed."""
from itertools import combinations
from time import perf_counter


def compare(before, after):
    rows = []
    # A retry inserts a draft/review pair before the terminal reply.
    path = max((before, after), key=len)
    if not (before.keys() | after.keys()) <= path.keys():
        raise ValueError("Ambiguous path alignment")
    for role in path:
        a, b = before.get(role), after.get(role)
        status = ("added" if not a else "removed" if not b else
                  "unchanged" if a[1] == b[1] else "changed")
        rows.append(dict(role=role, original=a, observed=b, status=status))
    return rows


def assess(steps, order, expected):
    values = {role: pair[1] for role, pair in steps.items()}
    retry = values["Review 1"] == "Reject"
    path = ["Selection", "Request", "Lookup", "Delivery", "Draft 1", "Review 1"]
    if retry:
        path.extend(["Draft 2", "Review 2"])
    if list(values) != path + ["Reply"] or values[path[-1]] != "Accept":
        raise ValueError("Incomplete or ambiguous evidence")
    if values["Review 1"] not in {"Accept", "Reject"} or not all(values.values()):
        raise ValueError("Missing operation value")
    if values["Reply"] != values[path[-2]]:
        raise ValueError("Reply differs from the approved draft")
    findings = []
    if values["Lookup"] != order:
        findings.append("tool_argument")
    elif values["Delivery"] != expected:
        findings.append("tool_result")
    if values["Draft 1"] != values["Delivery"]:
        findings.append("generation")
        if not retry:
            findings.append("verification")
    return dict(findings=findings, success=values["Reply"] == expected and
                values["Lookup"] == order)


def trials(uid, proposals, before, run, evaluate):
    records = []
    for size in range(len(proposals) + 1):
        for changes in combinations(proposals, size):
            trial = dict(id=uid + "/" + ("+".join(changes) or "control"),
                         changes=list(changes), version=1, cost_usd=0)
            start = perf_counter()
            try:
                steps = run(changes)
                trial["steps"] = steps
                trial.update(evaluate(steps))
                trial["diff"] = compare(before, steps)
                if not changes and any(d["status"] != "unchanged" for d in trial["diff"]):
                    raise ValueError("Control differs from incident")
            except (KeyError, ValueError, IndexError, TypeError) as exc:
                trial["error"] = str(exc)
                trial["success"] = None
            trial["seconds"] = perf_counter() - start
            records.append(trial)
            if not changes and "error" in trial:
                return records
    return records


def removals(records):
    """Only compare observed configurations. Never infer missing trials."""
    outcomes = {frozenset(t["changes"]): t["success"] for t in records}
    return [dict(trial=t["id"], removed=change,
                 success_without=outcomes.get(frozenset(t["changes"]) - {change}))
            for t in records if t["success"] for change in t["changes"] if len(t["changes"]) > 1]
