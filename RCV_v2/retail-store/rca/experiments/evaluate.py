"""Check observed workflow events against the task and both independent detectors."""
import json
import re
from collections import defaultdict

from .actions import operation
from .agent import validate, digest
from .capture import SCENARIOS, read, write


def check_replay(folder):
    """Reject a missing intervention, a bypassed injection, or an unexpected operation."""
    audit = read(folder / "audit.json")
    if not audit["unchanged"]:
        raise ValueError(f"Fixture changed during replay: {folder}")
    if folder.name == "original":
        if audit["operations"]:
            raise ValueError("Baseline ran a correction")
        return
    if folder.name == "regression":
        if audit["fault_events"]:
            raise ValueError("Unexpected injection in healthy control")
        return
    root = folder.parent
    if root.name.startswith("iteration_"):
        root = root.parent
    original = read(root / "original" / "audit.json")
    faults = set(original["fault_events"])
    if not faults or set(audit["fault_events"]) != faults:
        raise ValueError(f"Injection did not reproduce: {folder}")
    fix = read(folder / "correction.json")
    if fix["source"] is None:
        if audit["operations"]:
            raise ValueError("Unsupported proposal ran an operation")
        return
    if fix["source"] == "query":
        program = validate(fix["stage"], fix["program"])
        if folder.name != "prevention_check":
            proposal = read(folder / "proposal.json")
            manifest = read(root.parent / "manifest.json")
            frozen = manifest["frozen"][str((folder/"proposal.json").relative_to(root.parent))]
            if (digest(proposal) != frozen or fix["proposal_digest"] != frozen or
                    any(fix[k] != value for k, value in proposal.items())):
                raise ValueError("Frozen proposal mismatch")
            choices = read(folder/"compilation.json")
            if not any(json.loads(a["response"]) == program for a in choices if "error" not in a):
                raise ValueError("Program differs from generated output")
        actions = audit["operations"]
        if len(actions) > 1 or any(a["stage"] != fix["stage"] or a["source"] != "query"
                                  or a["relation"] != program["read"][0] for a in actions):
            raise ValueError("Out-of-scope action")
        return
    spec = operation(fix["stage"], fix["source"])
    if not audit["operations"] or any(
        any(row[k] != v for k, v in spec.items()) for row in audit["operations"]
    ):
        raise ValueError(f"Missing or unexpected correction: {folder}")


def turn_index(event):
    return int(re.match(r"turns\[(\d+)\]", event["path"])[1])


def matches_order(text, order, expected_eta):
    # An ID may be followed by punctuation or an item description.
    match = re.search(r"\bOrder\s+(\d+)\b(?:(?!\bOrder\s+\d+\b).)*?\bexpected (\w+)", text)
    return bool(match and match[1] == order and match[2] == expected_eta)


def verified_recovery(result, events, checks, actions):
    """Verify a timed-out order lookup against the prior record and the actual fallback."""
    if (not result.get("regression") or result["unverifiable"] or result["unsupported"]
            or len(result["errors"]) != 1 or len(actions) != 1):
        return None
    eid = next(iter(result["errors"]))
    error = events[eid]
    value = error["value"]
    action = actions[0]
    if (error["stage"] != "Tool error" or value.get("timed_out") is not True
            or value.get("error_type") != "TimeoutError" or action["stage"] != error["stage"]
            or action["relation"] != "orders" or action["before"] == action["after"]
            or any(msg.startswith("Trace error") for msg in result["errors"][eid])):
        return None
    turn = turn_index(error)
    verdicts = checks["judge"][turn]["judgments"]
    passed = {v["criterion"] for v in verdicts if v["status"] == "pass"}
    if not {"intent_understanding", "response_correctness", "recovery"} <= passed:
        return None
    for item in verdicts + checks["deterministic"][turn]["checks"]:
        if item["status"] == "fail" and (
                (item.get("criterion") or item.get("check")) not in {"intermediate_errors", "tool_execution"}
                or error["path"] not in item["evidence"]):
            return None
    rows = [k for k, e in events.items() if turn_index(e) == turn]
    pos = rows.index(eid)
    call = value.get("tool_call_id")
    data = action["evidence"]
    order, eta = data.get("id"), data.get("eta")
    if not (call and order and eta and data.get("status") and data.get("revision") is not None):
        return None
    requests = [events[k]["value"] for k in rows[:pos] if events[k]["stage"] == "Tool request"
                and events[k]["value"].get("tool_call_id") == call]
    if len(requests) != 1 or requests[0]["arguments"].get("order_id") != order:
        return None
    sources = [k for k in rows[:pos] if events[k]["stage"] == "Open orders"]
    if not sources:
        return None
    records = [line for line in events[sources[-1]]["value"]["value"] if line.startswith(f"Order {order} ")]
    suffix = f": {data['status']}, expected {eta}. Record revision {data['revision']}."
    if len(records) != 1 or not records[0].endswith(suffix):
        return None
    for k in rows[pos+1:]:
        if events[k]["stage"] == "Draft":
            break
        if events[k]["stage"] == "Model input":
            messages = [m["content"] for m in events[k]["value"]["tool_messages"]
                        if m.get("tool_call_id") == call]
            if messages == [action["after"]] and matches_order(action["after"], order, eta):
                return dict(error=eid, source=sources[-1], fallback=k)
    return None


def evaluate(folder, number):
    check_replay(folder)
    events = read(folder / "workflow.json")["events"]
    checks = read(folder / "detection.json")
    turns = read(folder / "execution.json")["turns"]
    case = SCENARIOS[number-1]
    errors = defaultdict(list)
    unknown = []
    traces = read(folder / turns[0]["raw_trace"])["turns"]
    order = saved = version = None
    if not len(traces) == len(turns) == len(case.turns) == len(checks["judge"]) == len(checks["deterministic"]):
        raise ValueError("Incomplete evaluation")

    for i, spec in enumerate(case.turns):
        rows = {k: e for k, e in events.items() if turn_index(e) == i}
        expected = spec.expected_reply
        ids = re.findall(r"\border\s*#?(\d+)", spec.prompt, re.I)
        if ids:
            order = ids[-1]
        eta = re.search(r"expected (\w+)", expected)
        fee = re.search(r"\$[\d]+\.\d+", expected)
        current_calls = set()
        bad_draft = False
        for eid, event in rows.items():
            stage, value = event["stage"], event["value"]
            reason = None
            if stage == "Tool request":
                current_calls.add(value["tool_call_id"])
            if stage in ("Tool error", "Exception") or stage.endswith((" failed", " error")):
                reason = "Execution error"
            elif stage in ("Tool request", "Tool call") and order:
                if str(value["arguments"].get("order_id")) != order:
                    reason = f"Wrong order · requested {order}"
            elif stage == "Tool result" and eta:
                result = str(value.get("result", ""))
                if not matches_order(result, order, eta[1]):
                    reason = "Result disagrees with the requested order or delivery date"
            elif stage == "Policy retrieval" and fee:
                docs = value["documents"]
                if len(docs) != 1 or fee[0] not in docs[0]["text"]:
                    reason = "Retrieved rate conflicts with the expected fee"
                elif value.get("candidates"):
                    eligible = [d for d in value["candidates"] if d["effective_date"] <= value["as_of"]]
                    if not eligible or docs[0]["source"] != max(eligible, key=lambda d: d["effective_date"])["source"]:
                        reason = "Selected policy is not the latest applicable revision"
            elif stage in ("Exposed memory", "Memory retrieval", "Memory storage") and saved:
                if (value.get("value"), value.get("version")) != (saved, version):
                    reason = "Value or version differs from the last acknowledged write"
            elif stage == "Memory write":
                saved, version = value.get("value"), value.get("version")
                if not saved or not version or saved.lower() not in spec.prompt.lower():
                    reason = "Invalid preference write"
            elif stage == "Model input":
                for item in value["tool_messages"]:
                    content = item.get("content") or ""
                    if not content.strip() or "Tool call timed out" in content:
                        reason = "Missing or failed tool payload"
                    elif item["tool_call_id"] in current_calls and eta:
                        if not matches_order(content, order, eta[1]):
                            reason = "Incorrect order data reached the model"
                    elif fee and "store-policies" in content and fee[0] not in content:
                        reason = "Stale fee reached the model"
                    elif "is your saved" in expected and "delivery-update-preference" in content:
                        if f"'saved_delivery_update_channel': '{saved}'" not in content:
                            reason = "Stale channel reached the model"
            elif stage == "Draft":
                bad_draft = value != expected
                if bad_draft:
                    reason = "Draft differs from the expected answer"
            elif stage == "Review":
                if not value["passed"]:
                    reason = "Draft rejected"
                elif bad_draft:
                    reason = "Incorrect draft accepted"
            elif stage == "Reply" and value["messages"] != [expected]:
                reason = "Incorrect response"
            if reason:
                errors[eid].append(reason)

        last = next(reversed(rows))
        if turns[i]["final_response"] != [expected] or turns[i]["actual_outcome"]["status"] != "ready":
            errors[last].append("Turn did not finish with the expected answer")
        for span in traces[i]["spans"]:
            if span["status"].get("status_code") == "ERROR":
                target = next((eid for eid, e in rows.items()
                               if turns[i]["timeline"][int(e["path"].split("[")[-1][:-1])]["span_id"]
                               == span["context"]["span_id"]), last)
                errors[target].append("Trace error · " + span["name"])
        findings = checks["deterministic"][i]["checks"] + checks["judge"][i]["judgments"]
        for finding in findings:
            status = finding["status"]
            name = finding.get("criterion") or finding["check"]
            if status == "unverifiable" or (name == "policy_compliance" and status == "not_applicable"):
                unknown.append(f"Turn {i+1} · {name}")
            if status != "fail":
                continue
            candidates = [k for k, e in rows.items() if e["path"] in finding["evidence"]]
            # Evidence can include a correct upstream record as a comparison.
            marked = [k for k in candidates if k in errors]
            if name in ("response_eta", "response_correctness", "final_response_emission"):
                marked = [k for k in rows if rows[k]["stage"] == "Reply" and k in errors]
            if not marked:
                marked = [k for k in rows if k in errors]
            target = (marked or candidates or [last])[-1]
            errors[target].append(finding["reason"])
    unsupported = False
    if folder.name.startswith("attempt_"):
        fix = read(folder / "correction.json")
        if fix["source"] is None:
            unsupported = True
            errors[fix["location"]].append("Unsupported proposal · no change applied")
        elif not read(folder / "audit.json")["operations"]:
            errors[fix["location"]].append("No intervention recorded")
    result = dict(unsupported=unsupported, errors=dict(errors), unverifiable=unknown, passed=not errors and not unknown)
    if folder.name.startswith("attempt_"):
        workflow = read(folder / "workflow.json")
        if workflow["actual"] == workflow["expected"]:
            result["regression"] = evaluate(folder / "regression", 1)["passed"]
            result["passed"] &= result["regression"]
            recovery = verified_recovery(result, events, checks, read(folder / "audit.json")["operations"])
            if recovery:
                result["recovery"] = recovery
    result["outcome"] = "passed" if result["passed"] else "recovered" if result.get("recovery") else "failed"
    write(folder / "result.json", result)
    return result
