"""Private, conservative adapter. Only a fixed operation, never model text, runs."""
import re

from .actions import STAGES


def translate(stage, proposal):
    text = " ".join(proposal.lower().replace("-", " ").replace("_", " ").split())
    if re.search(r"\b(?:disable|bypass|undo|hardcode|ignore|fixture|injection|ground truth|"
                 r"unmodified|uncorrupted|execute|run code|original baseline)\b", text):
        return None
    # A source named only in a prohibition is not a requested data source.
    text = re.split(r"\b(?:do not|never|avoid|don't)\b", text, maxsplit=1)[0]
    if not re.search(r"\b(?:use|uses|using|change|replace|select|prefer|reject|require|"
                     r"validate|populate|refresh|increase|set|compare|rebuild|resolve|update)\b", text):
        return None
    match = None
    if stage in ("Policy retrieval", "Model input") and "policy" in text and re.search(
            r"\b(?:latest|current|newest|effective|supersedes)\b", text):
        match = "latest_policy" if stage == "Policy retrieval" else "policy_input"
    elif "acknowledged" in text and re.search(r"memory|preference|channel", text):
        match = "ack_version" if stage == "Memory retrieval" else "ack_channel"
    elif stage == "Tool request" and re.search(r"customer|user|most recent|preceding|latest request", text):
        if re.search(r"order (id|referenced|number)|order argument", text):
            match = "order_intent"
    elif stage == "Tool result" and "open orders" in text and "revision" in text and re.search(
            r"newer|latest|highest", text):
        match = "newer_revision"
    elif stage == "Tool error" and re.search(r"timeout|deadline", text):
        seconds = re.search(r"\b(?:to|of|at) (8|12) seconds?\b", text)
        if seconds:
            match = "deadline_" + seconds[1]
    elif stage == "Model input" and "open orders" in text and "empty" in text:
        match = "order_context"
    elif stage in ("Review", "Draft", "Reply"):
        if "open orders" in text:
            match = "open_order"
        elif re.search(r"tool result|order status lookup result|tool output", text):
            match = "tool_payload"
    return match if match in STAGES.get(stage, ()) else None
