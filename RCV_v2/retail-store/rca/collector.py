"""Project observable decisions from Parlant spans, keeping raw evidence references."""
import json

from .schema import TurnRecord


def decode(value):
    if isinstance(value, str):
        try:
            return json.loads(value)
        except ValueError:
            pass
    return value


def timeline(spans):
    rows = []
    for span in spans:
        span_id = span["context"]["span_id"]
        if span["name"] == "retail.llm.completion":
            attrs = span["attributes"]
            messages = decode(attrs.get("retail.llm.input")) or []
            rows.append(dict(
                timestamp=span["start_time"], span_id=span_id, name=span["name"],
                model=attrs.get("gen_ai.request.model"),
                tool_messages=[m for m in messages if isinstance(m, dict) and m.get("role") == "tool"],
                output=decode(attrs.get("retail.llm.output")),
                status=span["status"],
            ))
        for index, event in enumerate(span["events"]):
            name = event["name"]
            if name.startswith(("retail.", "tool.")) or name == "exception":
                attrs = {k: decode(v) if name.startswith("retail.") or k in ("arguments", "result")
                         else v for k, v in event["attributes"].items()}
                rows.append(dict(timestamp=event["timestamp"], span_id=span_id,
                                 event_index=index, name=name, attributes=attrs))
    return sorted(rows, key=lambda row: row["timestamp"])


def collect(task, expected, session, events, spans, reference):
    rows = timeline(spans)
    replies = [e["data"]["message"] for e in events
               if e["kind"] == "message" and e["source"] == "ai_agent"]
    statuses = [e["data"]["status"] for e in events if e["kind"] == "status"]
    outcome = {
        "status": statuses[-1] if statuses else None,
        "response": replies,
        "observations": [
            {"timeline_index": i, "name": row["name"], "data": row["attributes"]}
            for i, row in enumerate(rows)
            if row["name"].startswith(("tool.result", "tool.error", "retail.memory_"))
        ],
    }
    return TurnRecord(task=task, expected_outcome=expected, session_id=session, timeline=rows, final_response=replies,
                      actual_outcome=outcome, **reference)
