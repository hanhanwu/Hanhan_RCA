import re
from collections import defaultdict

from .schema import Check

DAY = re.compile(r"\b(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)\b", re.I)


def detect(turns):
    memory = {}
    return [dict(turn_id=t["turn_id"], checks=inspect_turn(t, i, memory))
            for i, t in enumerate(turns)]


def inspect_turn(turn, index, memory):
    prefix = f"turns[{index}]"
    rows = defaultdict(list)
    results = []

    def add(name, ok, reason, *refs):
        status = {True: "pass", False: "fail", None: "unverifiable"}.get(ok, ok)
        results.append(Check(check=name, status=status, reason=reason, evidence=list(refs)).model_dump())

    for j, row in enumerate(turn["timeline"]):
        ref = f"{prefix}.timeline[{j}]"
        a = row.get("attributes", {})
        name = row["name"]
        rows[name].append((ref, a))
        if name == "retail.memory_write" and a.get("commit_status") == "acknowledged":
            memory[a["customer_id"], a["key"]] = ref, a
        if name == "retail.memory_read":
            prior = memory.get((a["customer_id"], a["key"]))
            if prior:
                old, write = prior
                match = all(a.get(k) == write[k] for k in ("version", "value"))
                add("memory_consistency", match,
                    f"Last acknowledged value {write['value']}, read {a.get('value')}. "
                    f"Versions match: {write['version'] == a.get('version')}.", old, ref)

    ids = re.findall(r"\border\s*#?(\d+)\b", turn["task"], re.I)
    calls = {a["tool_call_id"]: (r, a) for n in ("tool.requested", "tool.called") for r, a in rows[n]}
    outcomes = {a["tool_call_id"]: (r, a) for n in ("tool.result", "tool.error") for r, a in rows[n]}
    for cid, (ref, call) in calls.items():
        if call["tool_name"] == "check_order_status" and len(ids) == 1:
            actual = call["arguments"].get("order_id")
            add("order_id_consistency", str(actual) == ids[0],
                f"Requested order {ids[0]}, queried {actual}.", prefix + ".task", ref)
        if cid not in outcomes:
            add("tool_result", False, "No result or error for the request.", ref)
            continue
        end, result = outcomes[cid]
        failed = bool(result.get("is_error") or result.get("error_type") or result.get("timed_out"))
        add("tool_execution", not failed, result.get("error_details") or
            ("Tool reported an error." if failed else "Tool completed."), ref, end)
        if failed:
            continue
        payload = result.get("result")
        add("tool_result", bool(payload), "Tool returned data." if payload else "Empty result.", end)
        messages = [(j, m) for j, row in enumerate(turn["timeline"])
                    for m in row.get("tool_messages", []) if m.get("tool_call_id") == cid]
        if messages:
            j, message = messages[-1]
            present = bool((message.get("content") or "").strip())
            add("model_tool_payload", present, "Model received data." if present else "Empty tool message.",
                end, f"{prefix}.timeline[{j}]")
        else:
            add("model_tool_payload", None, "No matching model input captured.", end)
        if call["tool_name"] == "check_order_status":
            eta = DAY.findall(str(payload))
            reply = DAY.findall(" ".join(turn["final_response"]))
            comparable = len(eta) == len(reply) == 1
            add("response_eta", eta[0].lower() == reply[0].lower() if comparable else None,
                f"Tool weekdays {eta}, reply weekdays {reply}.", end, prefix + ".final_response")

    reviews = rows["retail.message_reviewed"]
    for j, (ref, review) in enumerate(reviews):
        add("draft_review", review["passed"], "Draft accepted." if review["passed"] else "Draft rejected.", ref)
        if not review["passed"]:
            fixed = [r for r, a in reviews[j+1:] if a["passed"] and a["draft"] != review["draft"]
                     and a["draft"] in turn["final_response"]]
            add("draft_correction", bool(fixed), "Revised draft accepted and returned." if fixed
                else "No accepted revision returned.", ref, *fixed, prefix + ".final_response")
    emitted = [m for _, a in rows["retail.messages_emitted"] for m in a["messages"]]
    ok = bool(emitted) and emitted == turn["final_response"]
    add("final_response_emission", ok, "Emitted messages match the reply." if ok else "Missing or inconsistent emission.",
        prefix + ".final_response", *(r for r, _ in rows["retail.messages_emitted"]))
    for name in ("order_id_consistency", "tool_execution", "tool_result", "model_tool_payload",
                 "response_eta", "memory_consistency", "draft_review", "draft_correction"):
        if not any(c["check"] == name for c in results):
            add(name, "not_applicable", "No applicable comparison in this turn.")
    return results
