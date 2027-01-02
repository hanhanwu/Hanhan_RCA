"""Derive turn evidence exclusively from its exported spans, in original array order."""
import hashlib
import json
from datetime import datetime

from .sources import source

LLM = "retail.llm.completion"
PURPOSES = {
    "compass.rule_ranker.rank": "rule_ranking",
    "compass.rule_ranker.prefill": "cache_warming",
    "compass.reviewer.review_message": "message_review",
    "compass.tool_runner.run": "tool_execution",
    "compass.compacter.check": "compaction_check",
    "persistence.find_similar_documents": "similarity_search",
    "retail.retrieve_store_policies": "policy_retrieval",
    "retail.recall_delivery_update_preference": "memory_read",
    "compass.engine.process": "process_turn",
    "compass.responder.respond": "produce_response",
}
STAGES = {"loaded.rule": "loaded", "match.rank.yes": "ranked",
          "match.rank.no": "ranked", "rule.selected": "selected"}


def decode(value):
    if isinstance(value, str):
        try:
            return json.loads(value)
        except ValueError:
            pass
    return value


def digest(value):
    if value is None:
        return None
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(encoded.encode()).hexdigest()


def timing(start, end):
    duration = None
    if start and end:
        duration = round((datetime.fromisoformat(end) - datetime.fromisoformat(start)).total_seconds()*1000, 3)
    return {"start_time": start, "end_time": end, "duration_ms": duration}


def model_evidence(attrs, parent):
    inputs = {k: decode(v) for k, v in attrs.items()
              if k in ("retail.llm.input", "retail.llm.tools", "retail.llm.tool_choice",
                       "gen_ai.request.model", "retail.llm.streaming")}
    messages = inputs.get("retail.llm.input")
    output = decode(attrs.get("retail.llm.output"))
    choices = output if isinstance(output, list) else []
    parts = [c.get("message") or c.get("delta") or {} for c in choices if isinstance(c, dict)]
    calls = [call for part in parts for call in part.get("tool_calls") or []]
    content = "".join(str(p.get("content") or "") for p in parts)
    purpose = PURPOSES.get(parent, "model_completion")
    if parent == "compass.loop.step":
        if calls:
            purpose = "tool_selection"
        elif content:
            purpose = "response_generation"
    summary = {"model": attrs.get("gen_ai.request.model"),
               "message_count": len(messages) if isinstance(messages, list) else None}
    if purpose == "rule_ranking" and isinstance(messages, list):
        for message in messages:
            prompt = str(message.get("content"))
            if "- Rule: ###" in prompt:
                summary["candidate_rule"] = prompt.rsplit("- Rule: ###", 1)[1].split("###")[0].strip()
    return {"purpose": purpose, "input_summary": summary,
            "output_summary": {"content": decode(content) if content else None, "tool_calls": calls}
            if output is not None else None,
            "input_hash": digest(inputs) if messages is not None else None, "output_hash": digest(output)}


def evidence(span, parent):
    name = span["name"]
    if name == LLM:
        return model_evidence(span["attributes"], parent)
    purpose = PURPOSES.get(name, name.removeprefix("compass.").replace(".", "_"))
    inputs, outputs = [], []
    for event in span["events"]:
        kind, data = event["name"], event["attributes"]
        if kind.startswith("retail."):
            data = {k: decode(v) for k, v in data.items()}
        if kind == "tool.called":
            inputs.append({"tool": data["tool_name"], "arguments": decode(data["arguments"])})
        elif kind in ("retail.customer_message", "retail.open_orders_loaded"):
            inputs.append(data)
        elif kind == "loaded.entity":
            outputs.append(data)
        elif kind.startswith(("retail.", "tool.result", "tool.error", "tool.requested",
                              "match.rank.", "compaction.", "loaded.glossary", "action.")):
            outputs.append({"event": kind, "data": {k: v for k, v in data.items() if k != "tool_call_id"}})
    result = {}
    if name == "compass.engine.load_components":
        types = sorted({d["entity_type"] for d in outputs})
        purpose = "record_loaded_rules" if "rule" in types else "record_loaded_components"
        summary = {kind: sum(d["entity_type"] == kind for d in outputs) for kind in types}
        outputs.sort(key=lambda d: (d["entity_type"], d["parlant_id"]))
    else:
        summary = outputs or None
    if name == "compass.tool_runner.run":
        result["handlers"] = [source(d["tool"]) for d in inputs]
    return dict(result, purpose=purpose, input_summary=inputs or None, output_summary=summary,
                input_hash=digest(inputs or None), output_hash=digest(outputs or None))


USAGE = {"input_tokens": "gen_ai.usage.input_tokens", "output_tokens": "gen_ai.usage.output_tokens",
         "reported_cost_usd": "gen_ai.usage.cost_usd", "cache_hit": "gen_ai.cache_hit",
         "retry_count": "gen_ai.retry_count"}


def link_effort_rules(decisions, lifecycle, operations):
    """Only infer a prompt association when both sides have a unique matching title."""
    titles = {}
    for rule in lifecycle["loaded"]:
        titles.setdefault(rule.get("title"), set()).add(rule["rule_id"])
    for decision in decisions:
        if decision["event"] != "action.raise_effort":
            continue
        links = []
        for rule_id in decision.get("rule_ids", []):
            title = next((t for t, ids in titles.items() if ids == {rule_id}), None)
            if title is None:
                continue
            prefix = f"Title: {title}" if title else "Condition:"
            matches = []
            for op in operations:
                candidate = (op["input_summary"] or {}).get("candidate_rule") if op["purpose"] == "rule_ranking" else None
                if candidate and (candidate.splitlines()[0] == prefix or
                                  (not title and candidate.startswith(prefix))):
                    matches.append({"rule_id": rule_id, "candidate": candidate,
                                    "span_index": op["span_index"],
                                    "basis": "inferred_unique_title" if title else "inferred_only_untitled_condition"})
            if len(matches) == 1:
                links.extend(matches)
        decision["triggering_rules"] = links


def enrich(spans):
    by_id = {s["context"]["span_id"]: i for i, s in enumerate(spans)}
    children = [[] for _ in spans]
    operations = []
    lifecycle = {"loaded": [], "ranked": [], "selected": []}
    decisions = []
    for i, span in enumerate(spans):
        parent_id = span.get("parent_id")
        p = by_id.get(parent_id)
        parent = spans[p]["name"] if p is not None else None
        if p is not None:
            children[p].append(i)
        attrs = span.get("attributes", {})
        operations.append({
            "span_index": i, "span_id": span["context"]["span_id"], "operation": span["name"],
            "parent": {"span_index": p, "span_id": parent_id, "operation": parent},
            "child_indexes": children[i], "timing": timing(span.get("start_time"), span.get("end_time")),
            "purpose_basis": "inferred_from_parent_and_output" if span["name"] == LLM
            else "inferred_from_operation_and_events",
            "status": span.get("status"), "source": source(span["name"]),
            "resource_usage": {k: attrs.get(v) for k, v in USAGE.items()} if span["name"] == LLM else None,
            **evidence(span, parent),
        })
        for j, event in enumerate(span["events"]):
            name = event["name"]
            ref = {"span_index": i, "event_index": j, "timestamp": event["timestamp"], "event": name}
            if name in STAGES:
                lifecycle[STAGES[name]].append({**ref, **event["attributes"]})
            elif name.startswith(("action.", "compaction.")) or name == "retail.message_reviewed":
                data = event["attributes"]
                if name.startswith("retail."):
                    data = {k: decode(v) for k, v in data.items()}
                decisions.append({**ref, **data})
    link_effort_rules(decisions, lifecycle, operations)
    decisions.sort(key=lambda row: row["timestamp"])
    for stage in lifecycle.values():
        stage.sort(key=lambda row: row["timestamp"])
    calls = [o["resource_usage"] for o in operations if o["operation"] == LLM]
    usage = {"model_calls": len(calls)}
    for field in USAGE:
        values = [c[field] for c in calls]
        usage["cache_hits" if field == "cache_hit" else field] = (
            sum(values) if values and all(isinstance(v, (int, float)) for v in values) else None)
    starts = [s["start_time"] for s in spans if s.get("start_time")]
    ends = [s["end_time"] for s in spans if s.get("end_time")]
    summary = {"span_count": len(spans), "timing": timing(min(starts, default=None), max(ends, default=None)),
               "engine": next((o["span_index"] for o in operations if o["operation"] == "compass.engine.process"), None)}
    return dict(operations=operations, rule_lifecycle=lifecycle, runtime_decisions=decisions,
                resource_usage=usage, execution_summary=summary)
