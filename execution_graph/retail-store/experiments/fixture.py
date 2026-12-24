"""Single-customer fixture. Only the uncorrected component candidates come from the trace."""
import re
from pathlib import Path
from runpy import run_path

# Load the standalone catalog without initializing the Parlant domain.
_service = run_path(str(Path(__file__).resolve().parents[1] / "domains/orders/service.py"))
SAMPLE_ORDERS = _service["SAMPLE_ORDERS"]
DEMO_CUSTOMER_ID = _service["DEMO_CUSTOMER_ID"]


def day(text):
    return text.split("expected ")[1].rstrip(".")


def observe(case):
    steps = {}
    attempt = 0
    for node in case["graph"]["nodes"]:
        event = node["event"]
        if node.get("requests"):
            request, = node["requests"]
            if request["name"] != "check_order_status":
                raise ValueError("Unexpected tool")
            role, value = "Selection", request["arguments"]["order_id"]
        elif event == "tool.requested":
            role, value = "Request", node["arguments"]["order_id"]
        elif event == "tool.called":
            role, value = "Lookup", node["arguments"]["order_id"]
        elif event == "tool.result":
            role, value = "Delivery", day(node["result"])
        elif node.get("drafts"):
            attempt += 1
            role, value = f"Draft {attempt}", day(node["drafts"][0])
        elif event == "retail.message_reviewed":
            role = f"Review {attempt}"
            value = "Accept" if node["passed"] else "Reject"
        elif event == "retail.messages_emitted":
            role, value = "Reply", day(node["messages"][0])
        else:
            continue
        if role in steps:
            raise ValueError("Ambiguous operation")
        steps[role] = [node["id"], value]
    edges = {(e["from"], e["to"], e["kind"]) for e in case["graph"]["edges"]}
    kinds = ["model_requested_tool", "dispatched_tool", "tool_completed",
             "tool_output_to_model", "draft_to_review"]
    if attempt == 2:
        kinds.extend(["review_retry", "draft_to_review"])
    kinds.append("reviewed_draft_emitted")
    ids = [pair[0] for pair in steps.values()]
    if not set(zip(ids[:-1], ids[1:], kinds, strict=True)) <= edges:
        raise ValueError("Missing dependency evidence")
    return steps


def execute(request, control, changes):
    catalog = {k: v.expected_delivery for k, v in SAMPLE_ORDERS.items()
               if v.customer_id == DEMO_CUSTOMER_ID}
    selected = control["Lookup"][1]
    cache = {**catalog, selected: control["Delivery"][1]}
    order = re.search(r'order (\d+)', request).group(1) if "Bind" in changes else selected
    delivery = (catalog if "Refresh" in changes else cache)[order]
    candidate = control["Draft 1"][1]
    # A faithful formatter follows any changed lookup. A divergent candidate
    # represents a separate free-text source, independent of the lookup.
    if candidate == control["Delivery"][1] or "Ground" in changes:
        candidate = delivery
    check = "Check" in changes or control["Review 1"][1] == "Reject"
    values = {"Selection": order, "Request": order, "Lookup": order, "Delivery": delivery}
    for attempt in (1, 2):
        values[f"Draft {attempt}"] = candidate
        accepted = not check or candidate == delivery
        values[f"Review {attempt}"] = "Accept" if accepted else "Reject"
        if accepted:
            values["Reply"] = candidate
            break
        candidate = delivery
    return {role: [f"t{i}", value] for i, (role, value) in enumerate(values.items(), 1)}
