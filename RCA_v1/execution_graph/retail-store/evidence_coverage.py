"""Describe observable fields without judging task success or inferring payload loss."""

from execution_graph import COMPLETION, decode, model_messages

FIELDS = {
    COMPLETION: ("retail.llm.input", "retail.llm.output"),
    "retail.customer_message": ("content",),
    "retail.messages_emitted": ("messages",),
    "retail.message_reviewed": ("draft", "passed"),
    "retail.policy_retrieval": ("documents",),
    "retail.memory_write": ("key", "value"),
    "retail.memory_read": ("key", "value"),
    "retail.open_orders_loaded": ("value",),
    "tool.requested": ("arguments",),
    "tool.called": ("arguments",),
    "tool.result": ("result",),
    "tool.error": ("error_type", "error_details"),
}


def field_status(attrs, field):
    limitation = attrs.get(f"retail.capture.{field}")
    if limitation in ("truncated", "redacted", "unavailable", "unknown"):
        return limitation
    if field not in attrs:
        return "missing"
    if "[REDACTED]" in str(attrs[field]):
        return "redacted"
    if field in ("retail.llm.input", "retail.llm.output") and not isinstance(decode(attrs[field]), list):
        return "unknown"
    return "captured"


def coverage(graph):
    sources = dict.fromkeys(FIELDS, "unknown")
    records = {}
    handoffs = []
    for node, data in graph.nodes(data=True):
        if data["kind"] == "missing":
            records[node] = {"span": "missing"}
            continue
        resource = data.get("resource") or {}
        for source in resource.get("attributes", {}).get("retail.capture.sources", []):
            if source in sources:
                sources[source] = "instrumented"
        name = data["name"]
        if name not in FIELDS:
            continue
        sources[name] = "instrumented"
        attrs = data["attributes"]
        fields = {key: field_status(attrs, key) for key in FIELDS[name]}
        records[node] = fields
        edges = list(graph.out_edges(node, data=True))
        if name == "tool.called" and not any(e["kind"] == "tool_completed" for _, _, e in edges):
            fields["completion"] = "unknown"
        if name not in ("tool.result", "tool.error"):
            continue
        matches = [(target, e["evidence"]["message_index"]) for _, target, e in edges
                   if e["kind"] == "tool_output_to_model"]
        if not matches:
            handoffs.append({"source": node, "status": "unknown"})
        for target, index in matches:
            model = graph.nodes[target]
            message = model_messages(model)[index]
            status = field_status(model["attributes"], "retail.llm.input")
            if status == "captured":
                status = field_status(message, "content")
            record = {"source": node, "target": target, "message_index": index, "status": status}
            if status == "captured":
                record["empty"] = message["content"] == ""
            handoffs.append(record)
    return {"sources": sources, "records": records, "handoffs": handoffs}
