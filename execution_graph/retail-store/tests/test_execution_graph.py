import json

from execution_graph import build_graph, span_node
from execution_playback import timeline_records, workflow_columns, workflow_steps

TRACE = "trace"


def span(span_id, *, parent=None, start=0, end=9, name="span", events=(), attributes=None):
    return {
        "name": name, "context": {"trace_id": TRACE, "span_id": span_id},
        "parent_id": parent, "start_time": timestamp(start), "end_time": timestamp(end),
        "attributes": attributes or {}, "events": list(events),
    }


def event(name, second, **attributes):
    return {"name": name, "timestamp": timestamp(second), "attributes": attributes}


def timestamp(second):
    return f"2026-12-13T00:00:{second:02d}.000000Z"


def test_parallel_tools_keep_distinct_handoffs_and_empty_content():
    spans = [
        span("input", parent="turn", start=7, name="retail.llm.completion", attributes={
            "retail.llm.input": json.dumps([
                {"role": "tool", "tool_call_id": "a", "content": ""},
                {"role": "tool", "tool_call_id": "b", "content": "result B"},
            ]),
        }),
        span("a", parent="turn", start=2, end=6, events=[
            event("tool.called", 2, tool_call_id="a"),
            event("tool.result", 6, tool_call_id="a", result="result A"),
        ]),
        span("b", parent="turn", start=3, end=5, events=[
            event("tool.called", 3, tool_call_id="b"),
            event("tool.result", 5, tool_call_id="b", result="result B"),
        ]),
        span("turn", parent="remote", name="compass.engine.process", attributes={"session_id": "s"}),
    ]
    graph = build_graph(enumerate(spans), source="capture.json", trace_id=TRACE)

    assert graph.graph["session_id"] == "s"
    assert graph.nodes[span_node(TRACE, "remote")]["kind"] == "missing"
    assert not graph.has_edge(span_node(TRACE, "a"), span_node(TRACE, "b"))
    assert not graph.has_edge(span_node(TRACE, "b"), span_node(TRACE, "a"))
    model = span_node(TRACE, "input")
    handoffs = [
        (graph.nodes[source]["raw_ref"], edge["evidence"])
        for source, _, edge in graph.in_edges(model, data=True)
        if edge["kind"] == "tool_output_to_model"
    ]
    assert sorted(handoffs, key=lambda item: item[1]["message_index"]) == [
        ({"file": "capture.json", "span_index": 1, "event_index": 1},
         {"tool_call_id": "a", "message_index": 0}),
        ({"file": "capture.json", "span_index": 2, "event_index": 1},
         {"tool_call_id": "b", "message_index": 1}),
    ]
    assert json.loads(graph.nodes[model]["attributes"]["retail.llm.input"])[0]["content"] == ""


def test_partial_capture_leaves_out_unrecorded_tool_handoff():
    graph = build_graph(enumerate([
        span("tool", parent="turn", events=[event("tool.called", 2, tool_call_id="a")]),
        span("input", parent="turn", start=7, name="retail.llm.completion", attributes={
            "retail.llm.input": json.dumps([{"role": "tool", "tool_call_id": "a", "content": ""}]),
        }),
    ]), source="partial.json", trace_id=TRACE)

    assert graph.graph["turn_span"] is None
    assert graph.nodes[span_node(TRACE, "turn")]["kind"] == "missing"
    assert {edge["kind"] for _, _, edge in graph.edges(data=True)} == {"parent_of", "contains_event"}


def test_workflow_branches_overlapping_steps_and_keeps_their_timestamps():
    graph = build_graph(enumerate([
        span("turn", name="compass.engine.process"),
        span("plan", parent="turn", start=1, end=2, name="retail.llm.completion",
             attributes={"retail.llm.streaming": True,
                         "retail.llm.output": json.dumps([{"delta": {"tool_calls": [{"id": "a"}]}}])}),
        span("a", parent="turn", start=2, end=5, name="compass.tool_runner.run",
             events=[event("tool.called", 2, tool_name="check_order_status")]),
        span("b", parent="turn", start=3, end=6, name="compass.tool_runner.run",
             events=[event("tool.called", 3, tool_name="track_shipment")]),
        span("draft", parent="turn", start=6, end=7, name="retail.llm.completion",
             attributes={"retail.llm.streaming": True,
                         "retail.llm.output": json.dumps([{"delta": {"content": "Thursday"}}])}),
    ]), source="capture.json", trace_id=TRACE)

    columns = workflow_columns(workflow_steps(graph, timeline_records(graph)))
    assert [[label for _, label, _ in column] for column in columns] == [
        ["Choose tools"], ["Check order status", "Track shipment"], ["Draft reply"],
    ]
    assert [(record.start, record.end) for record, _, _ in columns[1]] == [(2000, 5000), (3000, 6000)]


def test_partial_workflow_uses_only_observed_timed_records():
    graph = build_graph(enumerate([
        span("child", parent="uncaptured", start=3, end=5, name="observed operation"),
    ]), source="partial.json", trace_id=TRACE)

    steps = workflow_steps(graph, timeline_records(graph))
    assert [(record.node, record.start, record.end, label) for record, label, _ in steps] == [
        (span_node(TRACE, "child"), 0, 2000, "observed operation"),
    ]
