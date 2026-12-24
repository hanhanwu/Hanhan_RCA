"""Verify saved comparisons and fill only missing regression cells."""
from corrective_action.experiments import assess, compare
from corrective_action.retail import FIXTURE, RULES, gap

INVALID = (KeyError, ValueError, TypeError, IndexError)
FIX = "Verified fix"
MITIGATION = "Successful mitigation"
UNKNOWN = "Unverified proposal"


def evaluate(path, order, expected):
    result = assess(path, order, expected)
    if len({p[0] for p in path.values()}) != len(path):
        raise ValueError("Ambiguous step IDs")
    if len({path[k][1] for k in ("Selection", "Request", "Lookup")}) != 1:
        raise ValueError("Order changed during dispatch")
    return result


def validate(report, trial):
    path = trial["steps"]
    result = evaluate(path, report["order"], report["expected"])
    diff = compare(report["original"], path)
    if (trial.get("error") or trial["version"] != 1 or trial["diff"] != diff
            or any(trial[k] != v for k, v in result.items())
            or trial["id"] != report["case"] + "/" + ("+".join(trial["changes"]) or "control")):
        raise ValueError("Trial evidence does not match")
    if not trial["changes"] and any(d["status"] != "unchanged" for d in diff):
        raise ValueError("Control did not reproduce the incident")
    return result


def resolve(report, trial):
    ops = trial["changes"]
    record = dict(id=trial["id"], changes=ops, status=UNKNOWN, corrected=[])
    try:
        control = report["trials"][0]
        if report["gap"] or control["changes"]:
            raise ValueError("Missing control")
        before = validate(report, control)
        after = validate(report, trial)
        removed = set(before["findings"]) - set(after["findings"])
        introduced = set(after["findings"]) - set(before["findings"])
        changed = {d["role"]: [d["original"][1], d["observed"][1]]
                   for d in trial["diff"] if d["status"] == "changed"}
        corrected = []
        for op in ops:
            category, _, target, *_ = RULES[op]
            proposal = report["proposals"][op]
            if proposal["version"] != 1 or proposal["target"] != target:
                raise ValueError("Proposal does not match trial")
            if (category in removed and target in changed and trial["criteria"][op] == "met"
                    and (op != "Check" or "Draft 2" in trial["steps"])):
                corrected.append(category)
        status = "Unsuccessful correction"
        if not changed and before["success"]:
            status = "No added benefit"
        elif after["success"] and corrected and not introduced and "missed" not in trial["criteria"].values():
            status = MITIGATION if set(corrected) == {"verification"} else FIX
        record.update(status=status, corrected=corrected, changed=changed, criteria=trial["criteria"],
                      remaining=after["findings"], removed=sorted(removed), success=after["success"])
    except INVALID as exc:
        record["reason"] = str(exc)
    return record


def regression(before, after, order, expected):
    old = evaluate(before, order, expected)
    new = evaluate(after, order, expected)
    failures = sorted(set(new["findings"]) - set(old["findings"]))
    if old["success"] and not new["success"]:
        failures.append("reply became incorrect")
    if "Draft 2" in after and after["Draft 2"][1] != after["Delivery"][1]:
        failures.append("retry differs from lookup")
    if "Draft 2" in after and after["Draft 1"][1] == after["Delivery"][1]:
        failures.append("correct draft rejected")
    reason = (", ".join(failures) if failures else "Existing failure remains" if not new["success"]
              else "Reply corrected" if not old["success"] else "Reply stayed correct")
    return dict(status="failed" if failures else "passed", reason=reason,
                before=old, after=new, diff=compare(before, after))


def matrix(reports, cases):
    configs = sorted({tuple(t["changes"]) for r in reports.values() for t in r["trials"][1:]})
    targets = {}
    for uid, r in reports.items():
        if r["gap"]:
            targets[uid] = dict(skip=r["gap"])
            continue
        try:
            case = cases[uid]
            ref, = case["reference"]["references"]
            if (gap(case) or FIXTURE["observe"](case) != r["original"]
                    or ref["value"] != r["expected"] or ref["key"] != f"order/{r['order']}/expected_delivery"
                    or r["trials"][0]["changes"]):
                raise ValueError("Source mismatch")
            validate(r, r["trials"][0])
            targets[uid] = dict(request=case["request"], control=r["original"],
                                order=r["order"], expected=r["expected"], saved=r["trials"][1:])
        except INVALID as exc:
            targets[uid] = dict(error=str(exc))
    for order, entry in FIXTURE["SAMPLE_ORDERS"].items():
        if entry.customer_id != FIXTURE["DEMO_CUSTOMER_ID"] or any(t.get("order")==order for t in targets.values()):
            continue
        day = entry.expected_delivery
        request = f"Please check order {order}."
        seed = {"Lookup":[None, order], "Delivery":[None, day], "Draft 1":[None, day], "Review 1":[None,"Accept"]}
        targets["Order "+order] = dict(request=request, control=FIXTURE["execute"](request, seed, []),
                                       order=order, expected=day, saved=[])
    rows = []
    for ops in configs:
        for uid, target in targets.items():
            row = dict(target=uid, changes=list(ops), version=1)
            rows.append(row)
            if "skip" in target:
                row.update(status="skipped", reason=target["skip"])
                continue
            try:
                if "error" in target:
                    raise ValueError(target["error"])
                saved = [t for t in target["saved"] if tuple(t["changes"]) == ops]
                if saved:
                    trial, = saved
                    validate(reports[uid], trial)
                    after = trial["steps"]
                    row["source"] = trial["id"]
                else:
                    after = FIXTURE["execute"](target["request"], target["control"], ops)
                    row["source"] = "new"
                row.update(regression(target["control"], after, target["order"], target["expected"]))
            except INVALID as exc:
                row.update(status="inconclusive", reason=str(exc))
    return rows
