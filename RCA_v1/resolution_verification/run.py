"""Build blinded evidence first. Open the scoring key only after inference."""
import json
from collections import Counter
from hashlib import sha256

from corrective_action.paths import BUNDLE, DATA, MODEL_TRIALS
from corrective_action.retail import RULES
from .investigate import investigate
from corrective_action.next_experiment import compile_all, PLANS
from .experiment import execute, fixture_runs
from .checks import FIX, MITIGATION, UNKNOWN, matrix, resolve

OUT = BUNDLE / "layer5"
RESULT = OUT / "verification.json"


def fingerprint():
    return sha256(PLANS.read_bytes() + MODEL_TRIALS.read_bytes() + (DATA/"cases.json").read_bytes()).hexdigest()


def score(results, reports, key):
    scores = {}
    for uid, truth in key.items():
        if truth["outcome"] != "failed":
            continue
        origins = set(truth["faults"]) - {"verification"}
        supported, fixed, mitigated = set(), set(), False
        for row in results.get(uid, {}).get("resolutions", []):
            if row["status"] == FIX:
                fixed.update(row["corrected"])
            if row["status"] == MITIGATION:
                mitigated = True
            if len(row["changes"]) == 1 and any(
                    c["status"] == "Supported at component level" and row["id"] in c["trials"]
                    for c in reports[uid]["conclusions"]):
                supported.update(row["corrected"])
        scores[uid] = dict(supported=bool(origins) and origins <= supported,
                           fixed=bool(origins) and origins <= fixed, mitigated=mitigated)
    return scores


def run(client=None, runners=None, limit=3):
    if not 0 <= limit <= 10:
        raise ValueError("Follow-up limit must be between 0 and 10")
    OUT.mkdir(exist_ok=True)
    named = json.loads(MODEL_TRIALS.read_text())
    plans = compile_all(named, client)
    reports = {r["case"]: r for r in named.values()}
    environments = {"fixture": fixture_runs, **(runners or {})}
    experiments = {uid: execute(plan, environments) for uid, plan in plans.items()}
    rows = matrix(reports, json.loads((DATA/"cases.json").read_text()))
    results = {}
    for uid, r in reports.items():
        resolutions = [resolve(r, t) for t in r["trials"][1:]]
        for item in resolutions:
            cell, = [x for x in rows if x["target"] == uid and x["changes"] == item["changes"]]
            if cell["status"] in ("inconclusive", "skipped"):
                item.update(status=UNKNOWN, corrected=[], reason=cell["reason"])
        ops = [x["changes"] for x in resolutions]
        indices = [i for i,x in enumerate(rows) if
                   (x["target"] != uid and x["changes"] in ops if ops else x["target"] == uid)]
        counts = Counter(rows[i]["status"] for i in indices)
        evidence = dict(resolutions=resolutions, gap=r["gap"], original_outcome=r["outcome"],
                        pending=len(r["pending"]), direction="outgoing" if ops else "incoming",
                        counts=dict(counts), effects=dict(Counter(rows[i]["reason"] for i in indices)),
                        actions={op: rule[3] for op, rule in RULES.items()})
        investigation = investigate(client, r, experiments[uid], resolutions, rows, limit)
        results[uid] = dict(**evidence, experiment=experiments[uid], checks=indices,
                            investigation=investigation,
                            unverified=[dict(status=UNKNOWN, proposal=p) for p in r["pending"]])
    scores = score(results, reports, json.loads((BUNDLE/"private/key.json").read_text()))
    ledger = dict(source=fingerprint(), cases=results, matrix=rows, scores=scores)
    RESULT.write_text(json.dumps(ledger, indent=2)+"\n")
    publish(ledger)
    print(scores, Counter(x["status"] for x in rows))


def publish(ledger):
    names = {r["case"]: name for name,r in json.loads(MODEL_TRIALS.read_text()).items()}
    lines = ["# Fixture verification", "", "Only the three failed cases enter the fix score.",
             "", "| Case | Origin supported | Verified fix | Separate mitigation |",
             "| --- | --- | --- | --- |"]
    for uid, scorecard in ledger["scores"].items():
        name = names[uid]
        values = " | ".join("Yes" if scorecard[k] else "No" for k in ("supported","fixed","mitigated"))
        lines.append(f"| [{name}](../corrective_action/reports/{name}.html#verification) | {values} |")
    lines += ["", "## Layer 4 next experiments", "", "| Case | Requested environment | Result |",
              "| --- | --- | --- |"]
    for uid, case in ledger["cases"].items():
        run = case["experiment"]
        name = names[uid]
        env = run["plan"]["spec"]["environment"].replace("_"," ")
        lines.append(f"| [{name}](../corrective_action/reports/{name}.html#verification) | {env} | {run['status']} |")
    lines += ["", "## Additional simulations", "",
              "Each test introduces a mismatch on two other orders and compares both paths.",
              "", "| Case | Correction | Passed | Failed | Inconclusive |",
              "| --- | --- | ---: | ---: | ---: |"]
    for uid, case in ledger["cases"].items():
        for test in case["investigation"]["history"]:
            counts = Counter(a["status"] for a in test["attempts"])
            values = " | ".join(str(counts[k]) for k in ("Passed","Failed","Inconclusive"))
            lines.append(f"| {names[uid]} | {RULES[test['operation']][3]} | {values} |")
    lines += ["", "## Regression matrix", "",
              "Each row includes the incident trials reused from Layer 4. A pass means no new error.",
              "", "| Case | Passed | Failed | Skipped | Inconclusive | Existing errors left |",
              "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for target in dict.fromkeys(x["target"] for x in ledger["matrix"]):
        rows = [x for x in ledger["matrix"] if x["target"] == target]
        counts = Counter(x["status"] for x in rows)
        values = " | ".join(str(counts[k]) for k in ("passed","failed","skipped","inconclusive"))
        remaining = sum(x["reason"] == "Existing failure remains" for x in rows)
        name = names.get(target)
        link = f"[{name}](../corrective_action/reports/{name}.html#verification)" if name else target
        lines.append(f"| {link} | {values} | {remaining} |")
    from pathlib import Path
    Path(__file__).with_name("RESULTS.md").write_text("\n".join(lines)+"\n")
