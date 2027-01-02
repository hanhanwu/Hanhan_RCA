"""Single outbound boundary for retail model calls. Never serialize a replay plan."""
import json
import re

from .evidence import check_evidence
from .experiments.actions import ACTIONS

ALIASES = {
    "check_order_status": "order status lookup",
    "save_delivery_update_preference": "delivery preference write",
    "delivery-update-preference": "delivery preference read",
    "store-policies": "store policy read",
}
PRIVATE = re.compile(r"\b(?:" + "|".join(map(re.escape, ACTIONS)) +
                     r")\b|Traceback \(most recent|\.py:\d|\b(?:async )?def \w+\(|"
                     r"\bclass \w+[:(]|\x60{3}|exception\.stacktrace|\b(?:source_code|fixture_mode|"
                     r"scenario_name|injected_fault|ground_truth|stale_memory|stale_policy|"
                     r"wrong_backend_result|missing_tool_result|stale_order_in_follow_up|"
                     r"wrong_order|wrong_draft|review_recovery|stale_version|tool_timeout)\b", re.I)


def _check_fields(value, *, localization=False):
    if isinstance(value, dict):
        for key, item in value.items():
            if key == "expected" and not localization:
                raise ValueError("Only localization receives the expected reply")
            if key.lower() in {"choices", "functions", "function", "code", "implementation",
                               "stacktrace", "action", "operation", "source_code", "fixture"}:
                raise ValueError("Private implementation field in model input")
            if key in {"tool_name", "tool_id"} and item.removeprefix("built-in:") not in ALIASES:
                raise ValueError("Unknown retail tool in evidence")
            _check_fields(item)
    elif isinstance(value, list):
        for item in value:
            _check_fields(item)
    elif isinstance(value, str) and value.lstrip().startswith(("{", "[", '"')):
        try:
            nested = json.loads(value)
        except ValueError:
            return
        _check_fields(nested)


def messages_for(prompt, data, *, localization=False):
    check_evidence(data)
    _check_fields(data, localization=localization)
    content = json.dumps(data, ensure_ascii=False).replace("built-in:", "")
    for name, label in ALIASES.items():
        content = content.replace(name + "()", label).replace(name, label)
    text = prompt + content
    if PRIVATE.search(text) or any(description.casefold() in text.casefold() for description in ACTIONS.values()):
        raise ValueError("Private implementation detail in model input")
    return [dict(role="system", content=prompt), dict(role="user", content=content)]
