"""Select workflow steps and lay them out in recorded time order."""

from dataclasses import dataclass
from datetime import datetime
from html import escape
from textwrap import wrap

from execution_graph import COMPLETION, decode, drafts, model_choices, timed_nodes


@dataclass
class TimedRecord:
    node: str
    data: dict
    start: float
    end: float


LABELS = {
    "retail.customer_message": "Customer request",
    "compass.matcher.fill": "Match rules",
    "retail.messages_emitted": "Send reply",
    "compass.rule_ranker.prefill": "Prefill rules",
}


def timeline_records(graph):
    observed = timed_nodes(graph)
    if not observed:
        return []
    origin = datetime.fromisoformat(observed[0][1]["start"])

    def elapsed(timestamp):
        return round((datetime.fromisoformat(timestamp) - origin).total_seconds() * 1000, 3)

    return [
        TimedRecord(node, data, elapsed(data["start"]), elapsed(data.get("end") or data["start"]))
        for node, data in observed
    ]


def tool_name(graph, node):
    for target in graph.successors(node):
        data = graph.nodes[target]
        if data["name"] == "tool.called":
            return data["attributes"].get("tool_name")
    return None


def workflow_steps(graph, records):
    steps = []
    reviews = [record for record in records if record.data["name"] == "retail.message_reviewed"]
    reviewed = set()
    for record in records:
        data = record.data
        name = data["name"]
        label = LABELS.get(name)
        error = False
        if name == "retail.policy_retrieval" and decode(data["attributes"].get("documents")):
            label = "Retrieve policy"
        elif name == "retail.memory_read" and decode(data["attributes"].get("value")) is not None:
            label = "Read preference"
        elif name == COMPLETION and data["attributes"].get("retail.llm.streaming"):
            if any(message.get("tool_calls") for _, message in model_choices(data)):
                label = "Choose tools"
            else:
                label = "Draft reply" if drafts(data) else "Model response"
        elif name == "compass.tool_runner.run":
            tool = tool_name(graph, record.node)
            label = tool.replace("_", " ").capitalize() if tool else "Run tool"
            error = any(graph.nodes[target]["name"] == "tool.error"
                        for target in graph.successors(record.node))
        elif name == "compass.reviewer.review_message":
            label = "Automated review"
            review = next((
                item for item in reviews if item.node not in reviewed
                and item.data["span_id"] == data["parent_id"] and item.start >= record.end
            ), None)
            if review:
                reviewed.add(review.node)
                error = decode(review.data["attributes"].get("passed")) is False
                if error:
                    label = "Review rejected draft"
        elif name == "retail.message_reviewed" and record.node not in reviewed:
            error = decode(data["attributes"].get("passed")) is False
            label = "Review rejected draft" if error else "Automated review"
        if label:
            steps.append((record, label, error))
    if not steps:
        steps = [(record, record.data["name"], False) for record in records]
    return steps


def workflow_columns(steps):
    """Put overlapping steps in one column without changing their time bounds."""
    columns = []
    column_start = column_end = None
    for step in steps:
        record, _, _ = step
        if not columns or (record.start > column_start and record.start >= column_end):
            columns.append([])
            column_start = record.start
            column_end = record.end
        columns[-1].append(step)
        column_end = max(column_end, record.end)
    return columns


def render_workflow(graph, records, index):
    columns = workflow_columns(workflow_steps(graph, records))
    if not columns:
        return ""
    card_width, card_height = 122, 58
    column_gap, row_pitch, padding = 27, 70, 12
    width = 2 * padding + len(columns) * card_width + (len(columns) - 1) * column_gap
    height = 2 * padding + max(len(column) for column in columns) * row_pitch
    midpoint = height / 2
    marker = f"workflow-arrow-{index}"
    nodes = []
    edges = []
    for column_index, column in enumerate(columns):
        x = padding + column_index * (card_width + column_gap)
        for row, (record, label, error) in enumerate(column):
            y = midpoint + (row - (len(column) - 1) / 2) * row_pitch
            if column_index:
                edges.append(
                    f'<path d="M{x - column_gap / 2} {midpoint} V{y} H{x}"'
                    f' marker-end="url(#{marker})"/>'
                )
            if column_index < len(columns) - 1:
                edges.append(f'<path d="M{x + card_width} {y} H{x + card_width + column_gap / 2} V{midpoint}"/>')
            lines = wrap(label, width=18)
            shortened = lines[:2] if len(lines) < 3 else [lines[0], lines[1][:-1] + "…"]
            captions = "".join(
                f'<tspan x="{card_width / 2}" dy="{14 if row else 0}">{escape(line)}</tspan>'
                for row, line in enumerate(shortened)
            )
            duration = record.end - record.start
            subtitle = f"{duration:,.1f} ms" if duration > 0 else "Event"
            nodes.append(
                f'<g class="workflow-node" role="button" tabindex="0" aria-label="{escape(label)}"'
                f' data-clock-node="{escape(record.node)}" data-start="{record.start}" data-end="{record.end}"'
                f' data-error="{str(error).lower()}" transform="translate({x} {y - card_height / 2})">'
                f'<rect width="{card_width}" height="{card_height}" rx="7"/>'
                f'<text class="workflow-label" x="{card_width / 2}"'
                f' y="{19 if len(shortened) == 2 else 23}">{captions}</text>'
                f'<text class="workflow-duration" x="{card_width / 2}" y="49">{subtitle}</text></g>'
            )
    # The connectors describe the time order of columns. The raw evidence
    # dialog retains the graph's observed relationships for each record.
    return (
        '<div class="workflow-head"><h3>Workflow</h3><span>Recorded time order</span></div>'
        '<div class="scroll workflow-scroll">'
        f'<svg class="workflow-graph" width="{width}" height="{height}" viewBox="0 0 {width} {height}"'
        f' role="group" aria-label="Workflow in recorded time order">'
        f'<defs><marker id="{marker}" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="6"'
        ' markerHeight="6" orient="auto"><path d="M0 0L8 4L0 8Z" fill="#759883"/></marker></defs>'
        f'<g class="workflow-edges" aria-hidden="true">{"".join(edges)}</g>{"".join(nodes)}</svg></div>'
    )
