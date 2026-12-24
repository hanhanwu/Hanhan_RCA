"""Run only explicitly registered environments. Never execute model-supplied code."""
from corrective_action.next_experiment import Experiment


def execute(plan, runners):
    spec = Experiment.model_validate(plan["spec"])
    result = dict(plan=plan, status="Pending", attempts=[])
    if spec.environment not in runners:
        result["reason"] = {
            "agent": "No actual-agent runner with recorded steps is connected.",
            "versioned_lookup": "No lookup runner records the raw date and record version.",
            "fixture": "No compatible simulation runner is connected.",
        }[spec.environment]
        return result
    attempts = result["attempts"]
    try:
        for record in runners[spec.environment](spec, plan):
            if record["environment"] != spec.environment or record["operations"] != spec.operations:
                raise ValueError("Run does not match the requested environment or correction")
            checks = {}
            for check in spec.checks:
                actual, expected = record["observations"][check]
                if not actual or not expected:
                    raise ValueError("Missing comparison evidence")
                checks[check] = actual == expected
            attempts.append(dict(id=record["id"], inputs=record["inputs"], checks=checks,
                                 observations=record["observations"]))
        if any(False in a["checks"].values() for a in attempts):
            result["status"] = "Failed"
        elif len({a["id"] for a in attempts}) < spec.minimum_runs or any(
                len({a["inputs"][key] for a in attempts}) < (spec.minimum_runs if key == "order" else 2)
                for key in spec.vary):
            result["reason"] = "More runs or input variations are required."
        else:
            result["status"] = "Passed"
    except (ValueError, KeyError, TypeError, OSError) as exc:
        result.update(status="Inconclusive", reason=str(exc))
    return result


def fixture_runs(spec, plan):
    """Run only catalog-based checks that the simulator can actually observe."""
    import re
    from corrective_action.retail import FIXTURE
    if set(spec.checks) - {"lookup_order", "draft_day", "first_draft", "reply_day"}:
        return
    if "format" in spec.vary:
        return
    requested = set(re.findall(r"\b\d{4}\b", plan["next_experiment"]))
    for order, item in FIXTURE["SAMPLE_ORDERS"].items():
        if item.customer_id != FIXTURE["DEMO_CUSTOMER_ID"] or requested and order not in requested:
            continue
        day = item.expected_delivery
        seed = {"Lookup":[None,order], "Delivery":[None,day], "Draft 1":[None,day],
                "Review 1":[None,"Accept"]}
        messages = ["Please check order ", "Where is my order "] if "message" in spec.vary else ["Please check order "]
        for i, wording in enumerate(messages):
            path = FIXTURE["execute"](wording+order, seed, spec.operations)
            drafts = [p[1] for k,p in path.items() if k.startswith("Draft ")]
            yield dict(environment="fixture", operations=spec.operations, id=f"{order}/{i}",
                       inputs=dict(order=order, day=day, message=wording),
                       observations=dict(lookup_order=[path["Lookup"][1], order],
                                         draft_day=[drafts,[day]*len(drafts)],
                                         first_draft=[drafts[0],path["Delivery"][1]],
                                         reply_day=[path["Reply"][1],day]))
