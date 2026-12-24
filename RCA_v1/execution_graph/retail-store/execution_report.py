"""Render a self-contained HTML report from retail execution graphs."""

import json
from collections import defaultdict
from html import escape

from execution_graph import COMPLETION, decode, drafts, model_messages, timed_nodes
from execution_playback import render_workflow, timeline_records
from execution_report_template import REPORT_TEMPLATE

COMPARISON_ERROR_STEPS = {
    "wrong_order": "Tool call",
    "wrong_backend_result": "Tool result",
    "wrong_draft": "Draft",
}
TITLES = {
    "wrong_order": "Wrong order ID",
    "wrong_backend_result": "Wrong backend result",
    "wrong_draft": "Wrong draft",
    "review_recovery": "Automated review and retry",
    "live_trace": "Parallel calls · live",
}
STAGES = (
    "Customer request", "Tool call", "Tool result", "Model input",
    "Draft", "Review", "Reply",
)


def title(name):
    return TITLES.get(name, name.replace("_", " ").capitalize())


def display(value):
    if isinstance(value, str):
        return value or "(empty)"
    return json.dumps(value, ensure_ascii=False) if value is not None else "None"


def tool_arguments(attributes):
    args = decode(attributes.get("arguments"))
    values = (
        ", ".join(f"{key} {display(value)}" for key, value in args.items())
        if isinstance(args, dict) else display(args)
    )
    return f"{attributes.get('tool_name', 'Tool')} · {values}"


def payload(attributes, field):
    value = decode(attributes.get(field))
    if isinstance(value, list) and all(isinstance(item, str) for item in value):
        return "\n".join(value)
    return display(value)


def comparison_steps(graph):
    """Select recorded checkpoints for the overview."""
    stages = defaultdict(list)
    for node, data in timed_nodes(graph):
        attrs = data["attributes"]
        name = data["name"]
        if name == "retail.customer_message":
            stages["Customer request"].append((node, payload(attrs, "content"), ""))
        elif name == "tool.called":
            stages["Tool call"].append((node, tool_arguments(attrs), ""))
        elif name == "tool.result":
            stages["Tool result"].append((node, payload(attrs, "result"), ""))
        elif name == "tool.error":
            stages["Tool result"].append((node, display(attrs.get("error_type")), "flag"))
        elif name == COMPLETION and attrs.get("retail.llm.streaming"):
            for _, _, edge in graph.in_edges(node, data=True):
                if edge["kind"] == "tool_output_to_model":
                    index = edge["evidence"]["message_index"]
                    value = model_messages(data)[index].get("content")
                    stages["Model input"].append((node, display(value), "flag" if value == "" else ""))
            stages["Draft"].extend((node, text, "") for text in drafts(data))
        elif name == "retail.message_reviewed":
            passed = decode(attrs["passed"])
            stages["Review"].append((node, "Passed" if passed else "Rejected", "pass" if passed else "flag"))
        elif name == "retail.messages_emitted":
            stages["Reply"].append((node, payload(attrs, "messages"), ""))
    return stages


def recovery_steps(graph):
    steps = []
    for node, data in timed_nodes(graph):
        if data["name"] == COMPLETION and data["attributes"].get("retail.llm.streaming"):
            steps.extend(("Draft", node, text, "") for text in drafts(data))
        elif data["name"] == "retail.message_reviewed":
            attrs = data["attributes"]
            passed = decode(attrs["passed"])
            steps.append(("Review", node, "Passed" if passed else "Rejected", "pass" if passed else "flag"))
            if feedback := decode(attrs.get("feedback")):
                steps.append(("Feedback", node, display(feedback), ""))
        elif data["name"] == "retail.messages_emitted":
            steps.append(("Reply", node, payload(data["attributes"], "messages"), ""))
    return steps


def evidence_button(node, label, tone=""):
    marker = '<span class="error-label">Error</span>' if tone == "error" else ""
    return (f'<button type="button" class="evidence {tone}" data-node="{escape(node)}">'
            f'{marker}{escape(label)}</button>')


def render_comparison(graphs):
    by_case = {case: graph for case, _, graph in graphs if case in COMPARISON_ERROR_STEPS}
    columns = [
        (title(case), comparison_steps(by_case[case]), error_step)
        for case, error_step in COMPARISON_ERROR_STEPS.items() if case in by_case
    ]
    if not columns:
        return ""
    headers = "".join(f"<th scope=col>{escape(label)}</th>" for label, _, _ in columns)
    rows = []
    for stage in STAGES:
        if not any(steps[stage] for _, steps, _ in columns):
            continue
        cells = "".join(
            "<td>" + "".join(
                evidence_button(node, text, "error" if stage == error_step else tone)
                for node, text, tone in steps[stage]
            ) + "</td>"
            for _, steps, error_step in columns
        )
        rows.append(f"<tr><th scope=row>{escape(stage)}</th>{cells}</tr>")
    return (
        '<section id="comparison"><h2>Same Friday reply</h2><div class="scroll">'
        f'<table class="comparison"><thead><tr><th scope=col>Recorded step</th>{headers}'
        f'</tr></thead><tbody>{"".join(rows)}</tbody></table></div></section>'
    )


def render_recovery(graph):
    steps = recovery_steps(graph)
    cards = "".join(
        f'<li><span>{escape(label)}</span>{evidence_button(node, value, tone)}</li>'
        for label, node, value, tone in steps
    )
    return (
        f'<section id="recovery"><h2>{title("review_recovery")}</h2>'
        f'<ol class="flow">{cards}</ol></section>'
    )


def render_timeline(graph, records):
    if not records:
        return ""
    duration = max(record.end for record in records) or 1
    rows = []
    for record in records:
        node, data, start, end = record.node, record.data, record.start, record.end
        label = data["name"]
        kind = data["kind"]
        bar = (f'<span class="bar {kind}" style="--start:{100 * start / duration:.4f}%;'
               f'--width:{100 * (end - start) / duration:.4f}%"></span>')
        rows.append(
            f'<tr data-clock-node="{escape(node)}" data-start="{start}" data-end="{end}">'
            f'<th scope=row>{evidence_button(node, label)}</th>'
            f'<td><div class="track">{bar}<span class="timeline-playhead" aria-hidden="true"></span></div></td>'
            f'<td class="ms">{start:,.1f}</td><td class="ms">{end:,.1f}</td></tr>'
        )
    gaps = "".join(
        evidence_button(node, f"Uncaptured parent · {data['span_id']}")
        for node, data in graph.nodes(data=True) if data["kind"] == "missing"
    )
    return (
        f'<div class="gaps">{gaps}</div><div class="scroll playback-timeline"><table class="timeline">'
        '<thead><tr><th scope=col>Trace record</th><th scope=col>Timeline</th>'
        '<th scope=col>Start (ms)</th><th scope=col>End (ms)</th></tr></thead>'
        f'<tbody>{"".join(rows)}</tbody></table></div>'
    )


def render_playback_controls():
    return (
        '<div class="playback" aria-label="Trace playback">'
        '<div class="playback-toolbar">'
        '<button type="button" id="trace-play" class="play-primary">Play</button>'
        '<button type="button" id="trace-previous">Previous step</button>'
        '<button type="button" id="trace-next">Next step</button>'
        '<label for="trace-speed">Speed</label><select id="trace-speed">'
        '<option value="0.1">0.1×</option><option value="0.25">0.25×</option>'
        '<option value="0.5">0.5×</option><option value="1" selected>1×</option>'
        '<option value="2">2×</option></select>'
        '<label class="trace-loop"><input type="checkbox" id="trace-loop"> Loop</label>'
        '<output id="trace-clock" for="trace-seek" aria-live="off"></output></div>'
        '<label class="sr-only" for="trace-seek">Trace time</label>'
        '<input id="trace-seek" type="range" min="0" max="0" value="0" step="any">'
        '</div>'
    )


def record_index(graphs):
    records = {}
    for _, _, graph in graphs:
        for node, data in graph.nodes(data=True):
            records[node] = {**data, "relationships": []}
        for source, target, data in graph.edges(data=True):
            for endpoint, neighbor, direction in ((source, target, "→"), (target, source, "←")):
                records[endpoint]["relationships"].append({
                    "node": neighbor, "name": graph.nodes[neighbor]["name"],
                    "direction": direction, **data,
                })
    # Escape angle brackets so trace strings cannot end the JSON script element.
    return json.dumps(records, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")


def write_report(graphs, output, *, note=None):
    scenarios = defaultdict(list)
    for name, number, graph in graphs:
        scenarios[name].append((number, graph))
    comparison = render_comparison(graphs)
    recovery = next((render_recovery(graph) for case, _, graph in graphs if case == "review_recovery"), "")
    turns_for_report = []
    sessions = defaultdict(list)
    for name, turns in scenarios.items():
        for number, graph in turns:
            label = title(name)
            if len(turns) > 1:
                label += f" · turn {number}"
            if session := graph.graph["session_id"]:
                sessions[session].append((len(turns_for_report), label))
            turns_for_report.append((label, graph))

    options = []
    panels = []
    for index, (label, graph) in enumerate(turns_for_report):
        options.append(f'<option value="{index}">{escape(label)}</option>')
        trace = escape(graph.graph["trace_id"])
        session = graph.graph["session_id"]
        spans = sum(data["kind"] == "span" for _, data in graph.nodes(data=True))
        events = sum(data["kind"] == "event" for _, data in graph.nodes(data=True))
        hidden = " hidden" if index else ""
        records = timeline_records(graph)
        duration = max((record.end for record in records), default=0)
        related = "".join(
            f' <button type="button" data-related-turn="{target}">{escape(target_label)}</button>'
            for target, target_label in sessions.get(session, ()) if target != index
        )
        if related:
            related = f'<p class="related-turns">Other turns in this session{related}</p>'
        panels.append(
            f'<div data-trace="{index}" data-duration="{duration}"{hidden}>'
            f'<p class="meta">{spans} spans · {events} events · Session {escape(session or "Unknown")}'
            f'<br>Trace {trace}</p>{related}'
            f'{render_workflow(graph, records, index)}'
            f'{render_timeline(graph, records)}</div>'
        )
    sections = [
        ("comparison", "Friday comparison", comparison),
        ("recovery", title("review_recovery"), recovery),
        ("traces", "Full traces",
         '<section id="traces"><h2>Full traces</h2><label for="trace-picker">Turn</label>'
         f'<select id="trace-picker">{"".join(options)}</select>'
         f'{render_playback_controls()}{"".join(panels)}</section>'),
    ]
    nav = "".join(f'<a href="#{anchor}">{label}</a>' for anchor, label, body in sections if body)
    caption = f'<p class="meta">{escape(note)}</p>' if note else ""
    html = REPORT_TEMPLATE.replace(
        "<!-- BODY -->", f'{caption}<nav aria-label="Report sections">{nav}</nav>' +
        "".join(body for _, _, body in sections), 1,
    )
    document = html.replace("<!-- RECORDS -->", record_index(graphs), 1)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(document, encoding="utf-8")
