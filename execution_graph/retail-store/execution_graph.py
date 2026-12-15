"""Build version 1 execution graphs from saved OpenTelemetry spans, offline.

Graph attributes describe the execution. Nodes represent spans, events, or an
uncaptured parent. A raw reference identifies the source file, span index, and
optional event index. Edge kind identifies the relationship, with the field or
records used to establish it in evidence.
"""

import argparse
import json
import re
from collections import defaultdict
from pathlib import Path

import networkx as nx

SCHEMA_VERSION = 1
COMPLETION = "retail.llm.completion"
TOOL_EVENTS = {"tool.requested", "tool.called", "tool.result", "tool.error"}


def decode(value):
    """Decode a known JSON-encoded attribute and retain other values as-is."""
    if isinstance(value, str):
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            pass
    return value


def span_node(trace_id, span_id):
    return f"{trace_id}/{span_id}"


def build_graph(records, *, source, trace_id, session_id=None):
    """Build a MultiDiGraph for one trace from indexed raw span records."""
    graph = nx.MultiDiGraph(
        schema_version=SCHEMA_VERSION, trace_id=trace_id, session_id=session_id,
        turn_span=None, outcome=None, reply_emitted=None,
    )
    turns = []
    for index, span in records:
        context = span["context"]
        if context["trace_id"] != trace_id:
            continue
        span_id = context["span_id"]
        node = span_node(trace_id, span_id)
        if node in graph:
            raise ValueError(f"Duplicate span {node} in {source}")
        attrs = span["attributes"]
        ref = {"file": str(source), "span_index": index}
        graph.add_node(
            node, kind="span", name=span["name"], span_id=span_id,
            parent_id=span.get("parent_id"), start=span.get("start_time"),
            end=span.get("end_time"), status=span.get("status"),
            attributes=attrs, raw_ref=ref, resource=span.get("resource"),
            span_kind=span.get("kind"), context=context, links=span.get("links", []),
        )
        if span["name"] == "compass.engine.process":
            turns.append(node)
        for event_index, event in enumerate(span.get("events", [])):
            event_node = f"{node}/event/{event_index}"
            graph.add_node(
                event_node, kind="event", name=event["name"], span_id=span_id,
                start=event["timestamp"], attributes=event["attributes"],
                raw_ref={**ref, "event_index": event_index},
            )
            add_edge(graph, node, event_node, "contains_event", field="events")

    if not graph:
        raise ValueError(f"Trace {trace_id} was not found in {source}")
    if len(turns) > 1:
        raise ValueError(f"Expected one Compass turn in trace {trace_id}, found {len(turns)}")
    if turns:
        turn = turns[0]
        attrs = graph.nodes[turn]["attributes"]
        recorded_session = attrs.get("session_id")
        if session_id and recorded_session and session_id != recorded_session:
            raise ValueError(f"Session mismatch for trace {trace_id}")
        graph.graph.update(
            turn_span=turn, session_id=recorded_session or session_id,
            outcome=attrs.get("outcome"), reply_emitted=attrs.get("reply_emitted"),
        )

    for node, data in list(graph.nodes(data=True)):
        if data["kind"] != "span":
            continue
        if parent_id := data["parent_id"]:
            parent = span_node(trace_id, parent_id)
            if parent not in graph:
                graph.add_node(parent, kind="missing", name="Uncaptured parent", span_id=parent_id)
            add_edge(graph, parent, node, "parent_of", field="parent_id")
        for link in data["links"]:
            context = link["context"]
            linked = span_node(context["trace_id"], context["span_id"])
            if linked in graph:
                add_edge(graph, linked, node, "span_link", link=link)

    link_tools(graph)
    link_model_context(graph)
    link_reviews(graph)
    return graph


def add_edge(graph, source, target, kind, **evidence):
    graph.add_edge(source, target, kind=kind, evidence=evidence)


def model_messages(data):
    messages = decode(data["attributes"].get("retail.llm.input"))
    return messages if isinstance(messages, list) else []


def model_choices(data):
    choices = decode(data["attributes"].get("retail.llm.output"))
    for choice in choices if isinstance(choices, list) else []:
        yield choice.get("index", 0), choice.get("delta") or choice.get("message") or {}


def drafts(data):
    by_choice = defaultdict(list)
    for index, message in model_choices(data):
        if isinstance(message.get("content"), str):
            by_choice[index].append(message["content"])
    return ["".join(parts) for parts in by_choice.values()]


def timed_nodes(graph, *, name=None):
    return sorted(
        ((node, data) for node, data in graph.nodes(data=True)
         if data.get("start") and (name is None or name == data["name"])),
        key=lambda item: (item[1]["start"], item[0]),
    )


def link_tools(graph):
    calls = defaultdict(lambda: defaultdict(list))
    outputs = defaultdict(set)
    inputs = defaultdict(list)
    for node, data in timed_nodes(graph):
        if data["name"] in TOOL_EVENTS:
            call_id = data["attributes"].get("tool_call_id")
            if call_id:
                calls[call_id][data["name"]].append(node)
        if data["name"] != COMPLETION:
            continue
        for _, message in model_choices(data):
            for call in message.get("tool_calls") or []:
                if call_id := call.get("id"):
                    outputs[call_id].add(node)
        for index, message in enumerate(model_messages(data)):
            if message.get("role") == "tool" and (call_id := message.get("tool_call_id")):
                inputs[call_id].append((node, index))

    for call_id, events in calls.items():
        requested = events["tool.requested"]
        started = events["tool.called"]
        finished = events["tool.result"] + events["tool.error"]
        for before, after, kind in (
            (sorted(outputs[call_id]), requested or started, "model_requested_tool"),
            (requested, started, "dispatched_tool"),
            (started, finished, "tool_completed"),
        ):
            # Ambiguous reused IDs remain visible in the raw events.
            if len(before) == len(after) == 1:
                if graph.nodes[before[0]]["start"] <= graph.nodes[after[0]]["start"]:
                    add_edge(graph, before[0], after[0], kind, tool_call_id=call_id)
        if len(finished) == 1:
            result = finished[0]
            for node, message_index in inputs[call_id]:
                if graph.nodes[result]["start"] <= graph.nodes[node]["start"]:
                    add_edge(graph, result, node, "tool_output_to_model",
                             tool_call_id=call_id, message_index=message_index)


def link_model_context(graph):
    sources = defaultdict(list)
    for name, tool, field, key in (
        ("retail.policy_retrieval", "store-policies", "documents", "store_policies"),
        ("retail.memory_read", "delivery-update-preference", "value", "saved_delivery_update_channel"),
    ):
        for node, data in timed_nodes(graph, name=name):
            if value := decode(data["attributes"].get(field)):
                encoded = f"built-in:{tool}() returned: " + repr({key: value})
                sources[(tool, encoded)].append(node)

    customer_messages = timed_nodes(graph, name="retail.customer_message")
    for node, data in timed_nodes(graph, name=COMPLETION):
        messages = model_messages(data)
        user_indices = [index for index, message in enumerate(messages)
                        if message.get("role") == "user"]
        if user_indices and len(customer_messages) == 1:
            index = user_indices[-1]
            customer, event = customer_messages[0]
            if (event["start"] <= data["start"]
                    and decode(event["attributes"]["content"]) == messages[index].get("content")):
                add_edge(graph, customer, node, "customer_message_to_model", message_index=index)
        for index, message in enumerate(messages):
            call_id = message.get("tool_call_id")
            if message.get("role") != "tool" or not (call_id or "").startswith("call_context_"):
                continue
            result = decode(message.get("content"))
            if not isinstance(result, dict) or result.get("is_error") is not False:
                continue
            tool, value = result.get("tool"), result.get("result")
            if not isinstance(tool, str) or not isinstance(value, str):
                continue
            candidates = [source for source in sources[(tool, value)]
                          if graph.nodes[source]["start"] <= data["start"]]
            if len(candidates) == 1:
                add_edge(graph, candidates[0], node, "retrieved_context_to_model",
                         message_index=index, retriever=tool, tool_call_id=call_id)


def link_reviews(graph):
    completions = dict(timed_nodes(graph, name=COMPLETION))
    reviews = timed_nodes(graph, name="retail.message_reviewed")
    for (node, data), (next_node, _) in zip(reviews, reviews[1:]):
        attrs = data["attributes"]
        if decode(attrs.get("passed")) is not False:
            continue
        step = span_node(graph.graph["trace_id"], graph.nodes[next_node]["span_id"])
        feedback = decode(attrs.get("feedback"))
        candidates = [
            completion for completion, model in completions.items()
            if model["parent_id"] == graph.nodes[step]["span_id"]
            and data["start"] <= model["start"] and drafts(model)
        ]
        if len(candidates) == 1:
            model = candidates[0]
            add_edge(graph, node, model, "review_retry", next_review=next_node)
            if isinstance(feedback, str) and feedback:
                for index, message in enumerate(model_messages(completions[model])):
                    if feedback in str(message.get("content", "")):
                        add_edge(graph, node, model, "review_feedback_to_model", message_index=index)
    for node, data in reviews:
        draft = decode(data["attributes"].get("draft"))
        candidates = [
            completion for completion, model in completions.items()
            if model["parent_id"] == data["span_id"] and model["end"]
            and model["end"] <= data["start"] and draft in drafts(model)
        ]
        if len(candidates) == 1:
            add_edge(graph, candidates[0], node, "draft_to_review", field="draft")
    for node, data in timed_nodes(graph, name="retail.messages_emitted"):
        messages = decode(data["attributes"].get("messages"))
        if not isinstance(messages, list):
            continue
        for index, message in enumerate(messages):
            candidates = [
                review for review, event in reviews
                if event["start"] <= data["start"]
                and decode(event["attributes"].get("passed")) is True
                and decode(event["attributes"].get("draft")) == message
            ]
            if len(candidates) == 1:
                add_edge(graph, candidates[0], node, "reviewed_draft_emitted", message_index=index)


def capture_turns(capture):
    manifest = json.loads((capture / "scenarios.json").read_text())
    for case in manifest:
        for turn_number, turn in enumerate(case["turns"], start=1):
            yield case["name"], turn_number, turn


def capture_graphs(capture):
    """Yield (scenario name, turn number, graph). Labels stay outside the graph."""
    for case, number, turn in capture_turns(capture):
        spans = json.loads((capture / turn["raw_trace"]).read_text())
        yield case, number, build_graph(
            enumerate(spans), source=turn["raw_trace"], trace_id=turn["trace_id"],
            session_id=turn["session_id"],
        )


def console_records(path, trace_id):
    """Yield matching spans with their original record indices and line numbers."""
    output = path.read_text()
    decoder = json.JSONDecoder()
    previous_offset = 0
    line_number = 1
    for index, match in enumerate(re.finditer(r'^\{\n    "name":', output, re.MULTILINE)):
        line_number += output.count("\n", previous_offset, match.start())
        previous_offset = match.start()
        try:
            span, _ = decoder.raw_decode(output, match.start())
        except json.JSONDecodeError:
            continue
        if span["context"]["trace_id"] == trace_id:
            yield index, line_number, span


def console_graph(path, trace_id):
    """Read a trace from the existing OpenTelemetry console exporter."""
    matches = list(console_records(path, trace_id))
    records = [(index, span) for index, _, span in matches]
    lines = {index: line for index, line, _ in matches}
    graph = build_graph(records, source=path.name, trace_id=trace_id)
    for _, data in graph.nodes(data=True):
        if ref := data.get("raw_ref"):
            ref["line"] = lines[ref["span_index"]]
    return graph


def main():
    from execution_report import write_report

    parser = argparse.ArgumentParser(description="Render saved retail execution graphs offline.")
    parser.add_argument("capture", type=Path, help="Directory containing a Step 4 scenarios.json.")
    parser.add_argument("--output", type=Path, required=True, help="Path to the HTML report.")
    parser.add_argument("--console-trace", nargs=2, metavar=("LOG", "TRACE_ID"))
    args = parser.parse_args()
    graphs = list(capture_graphs(args.capture))
    if args.console_trace:
        log, trace_id = args.console_trace
        graphs.append(("live_trace", 1, console_graph(Path(log), trace_id)))
    write_report(graphs, args.output)
    print(f"Rendered {len(graphs)} turn graphs to {args.output}")


if __name__ == "__main__":
    main()
