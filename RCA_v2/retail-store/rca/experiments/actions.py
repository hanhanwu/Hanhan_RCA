"""Only these operations can be selected. Explanatory text is never executable."""
ACTIONS = {
    "latest_policy": "Prefer the latest effective version among retrieved policy documents.",
    "policy_input": "Refresh the policy payload from the latest applicable catalog version before generation.",
    "policy_search": "Expand the policy search to related topics in the available catalog.",
    "ack_channel": "Check the preference against the latest acknowledged write for this customer.",
    "ack_version": "Reject an obsolete version and rebuild the read from the last acknowledged write.",
    "validate_snapshot": "Validate the saved preference and its version before reading it.",
    "order_context": "Reconstruct an empty order payload from the matching open order.",
    "order_intent": "Validate the order argument against the latest explicit customer reference before dispatch.",
    "newer_revision": "Compare revisions of the same customer order and use the newer record.",
    "retry_conflict": "Repeat the authorized lookup when it conflicts with the open order. Keep unresolved conflicts visible.",
    "refresh_list": "Refresh the customer’s open orders and check for inconsistent entries.",
    "deadline_8": "Allow eight seconds for the original lookup to complete.",
    "deadline_12": "Allow twelve seconds for the original lookup to complete.",
    "open_order": "Check the requested order against the customer’s open orders.",
    "tool_payload": "Ground the delivery date in the matching current tool response.",
    "policy_rate": "Check the fee against the retrieved shipping terms.",
    "require_version": "Withhold an unverified fee when the retrieved policy lacks a date or version.",
}
STAGES = {
    "Policy retrieval": ("latest_policy", "policy_search"),
    "Exposed memory": ("ack_channel",),
    "Memory retrieval": ("ack_version",),
    "Memory storage": ("validate_snapshot",),
    "Model input": ("order_context", "ack_channel", "policy_input"),
    "Tool request": ("order_intent",),
    "Tool result": ("newer_revision", "retry_conflict"),
    "Open orders": ("refresh_list",),
    "Tool error": ("deadline_8", "deadline_12"),
    "Draft": ("open_order", "tool_payload", "ack_channel", "policy_rate", "require_version"),
    "Reply": ("tool_payload", "open_order"),
    "Review": ("open_order", "tool_payload", "ack_channel", "policy_rate", "require_version"),
}


def operation(stage, source):
    if source not in STAGES.get(stage, ()):
        raise ValueError("Unsupported correction")
    return {"stage": stage, "source": source}
