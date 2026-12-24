"""Save and query a self-contained directory of raw spans and turn graphs."""

import argparse
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

import networkx as nx

from evidence_coverage import coverage
from reference_data import resolve, validate
from execution_graph import build_graph, capture_turns, console_records, decode


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def source_turns(capture, console_trace):
    for case, number, turn in capture_turns(capture):
        yield case, number, turn["trace_id"], turn["session_id"], read_json(capture / turn["raw_trace"])
    if console_trace:
        path, trace_id = console_trace
        spans = [span for _, _, span in console_records(path, trace_id)]
        yield "live_trace", 1, trace_id, None, spans


def save_bundle(capture, output, *, console_trace=None, references=None):
    """Publish a complete new bundle without replacing an existing capture."""
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temp:
        bundle = Path(temp) / "bundle"
        for name in ("traces", "graphs", "coverage"):
            (bundle / name).mkdir(parents=True)
        if references is not None:
            write_json(bundle / "references.json", validate(read_json(references)))
        traces = {}
        sessions = {}
        starts = {}
        for case, number, trace_id, session_id, spans in source_turns(capture, console_trace):
            if not re.fullmatch(r"[A-Za-z0-9_-]+", trace_id) or trace_id in traces:
                raise ValueError(f"Invalid or duplicate trace ID: {trace_id}")
            raw_path = f"traces/{trace_id}.jsonl"
            graph_path = f"graphs/{trace_id}.json"
            graph = build_graph(enumerate(spans), source=raw_path, trace_id=trace_id, session_id=session_id)
            session_id = graph.graph["session_id"]
            turn_node = graph.graph["turn_span"]
            start = graph.nodes[turn_node]["start"] if turn_node else None
            starts[trace_id] = datetime.fromisoformat(start) if start else datetime.max.replace(tzinfo=timezone.utc)
            with (bundle / raw_path).open("w", encoding="utf-8") as stream:
                for span in spans:
                    stream.write(json.dumps(span, ensure_ascii=False) + "\n")
            write_json(bundle / graph_path, nx.node_link_data(graph, edges="edges"))
            coverage_path = f"coverage/{trace_id}.json"
            write_json(bundle / coverage_path, coverage(graph))
            traces[trace_id] = {
                "coverage": coverage_path,
                "trace_id": trace_id, "session_id": session_id, "scenario": case, "turn": number,
                "start": start, "raw_trace": raw_path, "graph": graph_path,
            }
            if session_id:
                sessions.setdefault(session_id, []).append(trace_id)
        for turns in sessions.values():
            turns.sort(key=lambda trace_id: (starts[trace_id], trace_id))
        write_json(bundle / "index.json", {"traces": traces, "sessions": sessions})
        write_json(bundle / "history.json", build_history(bundle))
        bundle.rename(output)


def lookup(bundle, *, trace_id=None, session_id=None):
    index = read_json(bundle / "index.json")
    traces = index["traces"]
    if trace_id is not None:
        return [traces[trace_id]]
    if session_id is not None:
        return [traces[turn] for turn in index["sessions"][session_id]]
    return list(traces.values())


def load_graph(bundle, entry):
    return nx.node_link_graph(read_json(bundle / entry["graph"]), edges="edges")


def coverage_for(bundle, trace_id):
    entry, = lookup(bundle, trace_id=trace_id)
    if "coverage" in entry:
        return read_json(bundle / entry["coverage"])
    return coverage(load_graph(bundle, entry))


def reference_for(bundle, trace_id, key):
    entry, = lookup(bundle, trace_id=trace_id)
    path = bundle / "references.json"
    return resolve(read_json(path) if path.exists() else [], key, entry.get("start"))


def build_history(bundle):
    """Index earlier observations without asserting that the agent used them."""
    from collections import defaultdict

    sessions = defaultdict(list)
    writes = defaultdict(list)
    reads = []
    history = {}
    for entry in lookup(bundle):
        trace = entry["trace_id"]
        graph = load_graph(bundle, entry)
        history[trace] = []
        for node, data in graph.nodes(data=True):
            name = data["name"]
            if name not in {"retail.customer_message", "retail.memory_read", "retail.memory_write"}:
                continue
            ref = {"trace_id": trace, "node": node}
            attrs = data["attributes"]
            time = datetime.fromisoformat(data["start"]) if data.get("start") else None
            if name == "retail.customer_message":
                if entry["session_id"]:
                    sessions[entry["session_id"]].append((time, ref))
                continue
            customer, key, version = (decode(attrs.get(k)) for k in ("customer_id", "key", "version"))
            scope = (decode(attrs.get("scope", "customer")), customer, key)
            if not customer or not key or not time:
                history[trace].append({"target": ref, "status": "unresolved", "reason": "missing identity, key or time"})
            elif name == "retail.memory_write":
                writes[scope].append((time, ref, version))
            else:
                reads.append((time, ref, scope, version))

    for messages in sessions.values():
        for time, target in messages:
            result = history[target["trace_id"]]
            for earlier, source in messages:
                if source["trace_id"] == target["trace_id"]:
                    continue
                if not time or not earlier or time == earlier:
                    result.append({"target": target, "status": "unresolved", "reason": "ambiguous turn order"})
                elif earlier < time:
                    result.append({"kind": "earlier_session_message", "source": source, "target": target})

    for time, target, scope, version in reads:
        result = history[target["trace_id"]]
        prior = sorted((w for w in writes[scope] if w[0] < time), key=lambda w: w[0])
        matches = [ref for _, ref, v in prior if version is not None and v == version]
        for _, source, _ in prior:
            result.append({"kind": "prior_memory_write", "source": source, "target": target})
        if len(matches) == 1:
            result.append({"kind": "same_memory_version", "source": matches[0], "target": target})
        else:
            result.append({"target": target, "status": "unresolved", "reason": "no unique write version"})
    return history


def history_for(bundle, trace_id):
    path = bundle / "history.json"
    return (read_json(path) if path.exists() else build_history(bundle))[trace_id]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    build = commands.add_parser("build", help="Create a bundle from a Step 4 capture.")
    build.add_argument("capture", type=Path)
    build.add_argument("bundle", type=Path)
    build.add_argument("--console-trace", nargs=2, metavar=("LOG", "TRACE_ID"))
    build.add_argument("--references", type=Path)
    for name in ("coverage", "reference"):
        command = commands.add_parser(name)
        command.add_argument("bundle", type=Path)
        command.add_argument("--trace-id", required=True)
        if name == "reference":
            command.add_argument("--key", required=True)
    history = commands.add_parser("history", help="Show earlier session messages and memory evidence.")
    history.add_argument("bundle", type=Path)
    history.add_argument("--trace-id", required=True)
    query = commands.add_parser("query", help="Find the raw and graph files for a trace or session.")
    query.add_argument("bundle", type=Path)
    filters = query.add_mutually_exclusive_group(required=True)
    filters.add_argument("--trace-id")
    filters.add_argument("--session-id")
    report = commands.add_parser("report", help="Render the saved graphs as standalone HTML.")
    report.add_argument("bundle", type=Path)
    report.add_argument("--output", type=Path, required=True)
    report.add_argument("--fixture-only", action="store_true", help="Include only Step 4 fixture turns.")
    args = parser.parse_args()

    try:
        if args.command == "build":
            console = (Path(args.console_trace[0]), args.console_trace[1]) if args.console_trace else None
            save_bundle(args.capture, args.bundle, console_trace=console, references=args.references)
            print(f"Saved evidence to {args.bundle}")
        elif args.command == "coverage":
            print(json.dumps(coverage_for(args.bundle, args.trace_id), indent=2))
        elif args.command == "reference":
            print(json.dumps(reference_for(args.bundle, args.trace_id, args.key), indent=2))
        elif args.command == "history":
            print(json.dumps(history_for(args.bundle, args.trace_id), indent=2))
        elif args.command == "query":
            entries = lookup(args.bundle, trace_id=args.trace_id, session_id=args.session_id)
            print(json.dumps(entries, indent=2))
        else:
            from execution_report import write_report

            graphs = [
                (entry["scenario"], entry["turn"], load_graph(args.bundle, entry))
                for entry in lookup(args.bundle)
                if not args.fixture_only or entry["scenario"] != "live_trace"
            ]
            write_report(graphs, args.output)
            print(f"Rendered {len(graphs)} saved turn graphs to {args.output}")
    except KeyError as error:
        parser.error(f"Unknown ID or missing required field: {error}")
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
