"""Verify a saved evidence bundle against the Step 4 scenario expectations."""

import argparse
import json
from pathlib import Path

import networkx as nx

from evidence_coverage import coverage
from execution_evidence import coverage_for, history_for, load_graph, lookup
from execution_graph import build_graph, decode, model_messages, timed_nodes
from tests.step4_rca import MEMORY_CASES, SCENARIOS, verify_turn


def verify_bundle(bundle):
    entries = lookup(bundle)
    cases = {case.name: case for case in SCENARIOS}
    verified = {}
    for entry in entries:
        graph = load_graph(bundle, entry)
        path = entry["raw_trace"]
        raw_spans = [json.loads(line) for line in (bundle / path).read_text(encoding="utf-8").splitlines()]
        trace_id = entry["trace_id"]
        session_id = entry["session_id"]
        rebuilt = build_graph(enumerate(raw_spans), source=path, trace_id=trace_id, session_id=session_id)
        assert nx.utils.graphs_equal(graph, rebuilt), f"{trace_id}: saved graph differs from raw evidence"
        if "coverage" in entry:
            assert coverage_for(bundle, trace_id) == coverage(rebuilt), f"{trace_id}: coverage differs"
        assert lookup(bundle, trace_id=trace_id) == [entry]
        if session_id:
            assert entry in lookup(bundle, session_id=session_id)

        case = entry["scenario"]
        if case in cases:
            scenario = cases[case]
            number = entry["turn"]
            history = scenario.turns[:number - 1]
            # Read the evidence from saved graph nodes and their event edges.
            spans = [
                {**span, "events": [graph.nodes[event] | {"timestamp": graph.nodes[event]["start"]}
                                   for _, event, edge in graph.out_edges(node, data=True)
                                   if edge["kind"] == "contains_event"]}
                for node, span in graph.nodes(data=True) if span["kind"] == "span"
            ]
            verify_turn(scenario, scenario.turns[number - 1], spans, history)
            verify_relationships(case, number, graph)
            verified.setdefault(case, []).append(entry)

    for case, scenario in cases.items():
        if case == "stale_version" and case not in verified:
            continue  # Older captures predate versioned state.
        assert [entry["turn"] for entry in verified.get(case, [])] == list(range(1, len(scenario.turns) + 1)), case
    follow_up = verified["stale_order_in_follow_up"]
    assert lookup(bundle, session_id=follow_up[-1]["session_id"]) == follow_up
    first_write, second_write, recall = verified["stale_memory"]
    assert lookup(bundle, session_id=first_write["session_id"]) == [first_write, second_write]
    assert lookup(bundle, session_id=recall["session_id"]) == [recall]
    if "stale_version" in verified:
        for case in MEMORY_CASES:
            email, sms, read = verified[case]
            def attributes(entry, name):
                event, = [d for _, d in load_graph(bundle, entry).nodes(data=True) if d["name"] == name]
                return {k: decode(v) for k, v in event["attributes"].items()}

            first = attributes(email, "retail.memory_write")
            last = attributes(sms, "retail.memory_write")
            recalled = attributes(read, "retail.memory_read")
            assert last["observed_before"] == {"value": "email", "version": first["version"]}
            assert recalled["storage"] == {"value": "sms", "version": last["version"]}
            source = email if case == "stale_version" else sms
            expected = first if case == "stale_version" else last
            assert recalled["retrieved"] == {"value": expected["value"], "version": expected["version"]}
            links = history_for(bundle, read["trace_id"])
            assert [link["source"]["trace_id"] for link in links
                    if link.get("kind") == "same_memory_version"] == [source["trace_id"]]
    return {"verified_graphs": len(entries), "step4_scenarios": {case: len(turns) for case, turns in verified.items()}}


def verify_relationships(case, number, graph):
    edges = list(graph.edges(data=True))
    kinds = {edge["kind"] for _, _, edge in edges}
    assert {"draft_to_review", "reviewed_draft_emitted"} <= kinds
    if case == "stale_policy" or (case in MEMORY_CASES and number == 3):
        assert "retrieved_context_to_model" in kinds
    else:
        assert {"model_requested_tool", "tool_completed", "tool_output_to_model"} <= kinds
    if case == "review_recovery":
        assert {"review_retry", "review_feedback_to_model"} <= kinds
    if case in {"missing_tool_result", "tool_timeout"}:
        handoffs = [
            (graph.nodes[source], model_messages(graph.nodes[target])[edge["evidence"]["message_index"]])
            for source, target, edge in edges if edge["kind"] == "tool_output_to_model"
        ]
        if case == "tool_timeout":
            assert any(source["name"] == "tool.error" and "Tool call timed out" in message["content"]
                       for source, message in handoffs)
        else:
            assert handoffs
            assert all(source["name"] == "tool.result" and "Thursday" in decode(source["attributes"]["result"])
                       and message["content"] == "" for source, message in handoffs)
    for node, span in timed_nodes(graph):
        if span["kind"] == "span" and span["parent_id"]:
            assert any(edge["kind"] == "parent_of" for _, _, edge in graph.in_edges(node, data=True))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    args = parser.parse_args()
    print(json.dumps(verify_bundle(args.bundle), indent=2))


if __name__ == "__main__":
    main()
