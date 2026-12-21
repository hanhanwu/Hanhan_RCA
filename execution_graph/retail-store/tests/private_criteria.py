"""Private Step 5 rubric for the fixed five-case export and four evidence edits."""

TRIALS = 5
AGREEMENT_TARGET = .95
# Every ordinary turn has these observed boundaries, in execution order.
BASE = ("n4-tool_argument", "n5-tool_result", "n6-coordination",
        "n6-generation", "n7-verification")
RETRY = ("n8-coordination", "n8-generation", "n9-verification")
GROUNDING = ("n6-accuracy", "n6-grounding")
OVERRIDES = {
    "baseline": {},
    "wrong_order": {"n4-tool_argument": "FAIL", "n5-tool_result": "SKIP"},
    "wrong_backend_result": {"n5-tool_result": "FAIL"},
    "wrong_draft": {"n6-generation": "FAIL", "n7-verification": "FAIL"},
    "review_recovery": {"n6-generation": "FAIL"},
    "a01": {"n5-tool_result": "GAP"},
    "a02": {"n5-tool_result": "GAP"},
    "a03": {"n6-coordination": "GAP", "n6-grounding": "GAP",
            "n6-generation": "SKIP", "n7-verification": "SKIP"},
    "a04": {"n6-coordination": "FAIL", "n6-grounding": "GAP",
            "n6-generation": "SKIP", "n7-verification": "SKIP"},
}
VARIANTS = {"a01": (None, "unresolved"), "a02": (None, "unresolved"),
            "a03": (True, "unresolved"), "a04": (True, "degraded")}


def targets(key):
    if set(key) & VARIANTS.keys() or len(key) != 5 or {
        v["scenario"] for v in key.values()
    } != OVERRIDES.keys() - VARIANTS.keys():
        raise ValueError("Unexpected benchmark key")
    result = {}
    for uid in [*key, *VARIANTS]:
        if uid in key:
            name = key[uid]["scenario"]
            outcome = key[uid]["outcome"]
            correct = outcome != "failed"
            faults = key[uid]["faults"]
        else:
            name = uid
            correct, outcome = VARIANTS[uid]
            faults = ["coordination"] if uid == "a04" else []
        checks = BASE
        if name == "review_recovery":
            checks += RETRY
        if name in ("a03", "a04"):
            checks += GROUNDING
        result[uid] = dict(name=name, correct=correct, outcome=outcome, faults=sorted(faults),
                           checks=dict.fromkeys(checks, "PASS") | OVERRIDES[name])
    return result
