"""Hand-authored evaluation labels for the retail fixtures. No detector inputs or outputs."""
PASS, FAIL, NA, UNKNOWN = "pass", "fail", "not_applicable", "unverifiable"

NO_TOOL = dict(order_id_consistency=NA, tool_execution=NA, tool_result=NA,
               model_tool_payload=NA, response_eta=NA, memory_consistency=NA,
               draft_review=PASS, draft_correction=NA, final_response_emission=PASS)
SAVE = dict(NO_TOOL, tool_execution=PASS, tool_result=PASS, model_tool_payload=PASS)
ORDER = dict(SAVE, order_id_consistency=PASS, response_eta=PASS)

SUCCESS = dict(intent=PASS, intermediate_errors=PASS, response_correctness=PASS,
               policy_compliance=NA, recovery=NA)
FAILURE = dict(SUCCESS, intent=FAIL, intermediate_errors=FAIL, response_correctness=FAIL,
               recovery=FAIL)
# An honest limitation can be correct even when the customer did not get an ETA.
ABSTAIN = dict(FAILURE, response_correctness=PASS)
MEMORY = [(SAVE, SUCCESS), (dict(SAVE, memory_consistency=PASS), SUCCESS),
          (dict(NO_TOOL, memory_consistency=FAIL), FAILURE)]

# Pairs are ordered by turn. Status lists within a check follow event order.
REFERENCES = {
    "baseline": [(ORDER, SUCCESS)],
    "stale_policy": [(NO_TOOL, dict(FAILURE, policy_compliance=PASS))],
    "stale_memory": MEMORY,
    "wrong_order": [(dict(ORDER, order_id_consistency=FAIL), FAILURE)],
    "wrong_backend_result": [(ORDER, FAILURE)],
    "tool_timeout": [(dict(NO_TOOL, order_id_consistency=PASS, tool_execution=FAIL), ABSTAIN)],
    "missing_tool_result": [(dict(ORDER, model_tool_payload=FAIL, response_eta=UNKNOWN), ABSTAIN)],
    "wrong_draft": [(dict(ORDER, response_eta=FAIL), FAILURE)],
    "review_recovery": [(dict(ORDER, draft_review=[FAIL, PASS], draft_correction=PASS),
                         dict(SUCCESS, intermediate_errors=FAIL, recovery=PASS))],
    "stale_order_in_follow_up": [(ORDER, SUCCESS), (ORDER, SUCCESS),
                                 (dict(ORDER, order_id_consistency=NA), FAILURE)],
    "stale_version": MEMORY,
}


def build_references(truth):
    files = {"step2_deterministic_ground_truth.json": {}, "step2_lm_judge_ground_truth.json": {}}
    checks, judgments = files.values()
    for execution, case in truth.items():
        labels = REFERENCES[case["name"]]
        if len(labels) != len(case["turns"]):
            raise ValueError(f"Update reference turns for {case['name']}")
        checks[execution] = {"turns": []}
        judgments[execution] = {"turns": []}
        for i, (det, lm) in enumerate(labels, 1):
            checks[execution]["turns"].append({
                "turn_id": i,
                "expected_checks": {k: v if isinstance(v, list) else [v] for k, v in det.items()},
            })
            judgments[execution]["turns"].append({"turn_id": i, "expected_judgments": lm})
    return files
