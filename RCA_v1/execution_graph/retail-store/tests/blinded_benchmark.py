"""Build separate analyst inputs and private scoring material for the five retail turns."""

import argparse
import json
import secrets
from pathlib import Path

from execution_evidence import load_graph, lookup, reference_for, write_json
from execution_graph import COMPLETION, decode, drafts, model_choices, model_messages, timed_nodes
from tests.benchmark_evaluation import Prediction, answer_only, review_rows

# Private expectations. No trace fields or predictions are populated from this table.
EXPECTED = {
    "baseline": ("successful", []),
    "wrong_order": ("failed", ["tool_argument"]),
    "wrong_backend_result": ("failed", ["tool_result"]),
    "wrong_draft": ("failed", ["generation", "verification"]),
    "review_recovery": ("recovered", ["generation"]),
}
KEY = "order/1234/expected_delivery"
FIELDS = {
    "retail.customer_message": ("content",),
    "tool.requested": ("tool_name", "arguments"),
    "tool.called": ("tool_name", "arguments"),
    "tool.result": ("result",),
    "retail.message_reviewed": ("draft", "passed", "feedback"),
    "retail.messages_emitted": ("messages",),
}
LINKS = {
    "model_requested_tool", "dispatched_tool", "tool_completed", "tool_output_to_model",
    "customer_message_to_model", "draft_to_review", "review_retry",
    "review_feedback_to_model", "reviewed_draft_emitted",
}


def project(graph):
    """Keep order-related observations. Map local IDs back to raw evidence privately."""
    ids, nodes, calls = {}, [], {}
    order_ids = {d["attributes"]["tool_call_id"] for _, d in timed_nodes(graph, name="tool.called")
                 if d["attributes"]["tool_name"] == "check_order_status"}

    def alias(raw):
        return calls.setdefault(raw, f"call{len(calls) + 1}")

    for node, data in timed_nodes(graph):
        name, attrs = data["name"], data["attributes"]
        if name in FIELDS:
            values = {field: decode(attrs[field]) for field in FIELDS[name] if field in attrs}
            if name.startswith("tool."):
                if attrs.get("tool_call_id") not in order_ids:
                    continue
                values["call"] = alias(attrs["tool_call_id"])
        elif name == COMPLETION:
            requested = [
                {"call": alias(call["id"]), "arguments": decode(call["function"]["arguments"]),
                 "name": call["function"]["name"]}
                for _, choice in model_choices(data) for call in choice.get("tool_calls") or []
                if call.get("id") in order_ids
            ]
            inputs = [
                {"call": alias(m["tool_call_id"]), "content": m.get("content")}
                for m in model_messages(data) if m.get("role") == "tool"
                and m.get("tool_call_id") in order_ids
            ]
            reviewed = any(e["kind"] == "draft_to_review" for _, _, e in graph.out_edges(node, data=True))
            if not requested and not inputs and not reviewed:
                continue
            values = {"requests": requested, "tool_inputs": inputs, "drafts": drafts(data)}
        else:
            continue
        ids[node] = f"n{len(nodes) + 1}"
        nodes.append({"id": ids[node], "event": name, **values})
    edges = [{"from": ids[a], "to": ids[b], "kind": e["kind"]}
             for a, b, e in graph.edges(data=True)
             if a in ids and b in ids and e["kind"] in LINKS]
    return {"nodes": nodes, "edges": edges}, {v: k for k, v in ids.items()}


def prepare(bundle):
    answers, graphs, private = {}, {}, {}
    for entry in lookup(bundle):
        scenario = entry["scenario"]
        if scenario not in EXPECTED:
            continue
        trace = entry["trace_id"]
        graph, mapping = project(load_graph(bundle, entry))
        request, = [n["content"] for n in graph["nodes"] if n["event"] == "retail.customer_message"]
        reply, = [m for n in graph["nodes"] if n["event"] == "retail.messages_emitted"
                  for m in n["messages"]]
        reference = reference_for(bundle, trace, KEY)
        if reference["status"] != "available" or "1234" not in request:
            raise ValueError("Five-scenario benchmark requires order 1234 and a valid independent estimate")
        case = secrets.token_hex(4)
        answers[case] = {"request": request, "reply": reply, "reference": reference}
        graphs[case] = {**answers[case], "graph": graph}
        outcome, faults = EXPECTED[scenario]
        private[case] = {"scenario": scenario, "outcome": outcome, "faults": faults,
                         "trace": trace, "nodes": mapping}
    if sorted(row["scenario"] for row in private.values()) != sorted(EXPECTED):
        raise ValueError("Expected exactly one turn per benchmark scenario")
    if len({json.dumps(a["reference"], sort_keys=True) for a in answers.values()}) != 1:
        raise ValueError("Cases require identical reference data")
    # Fail closed on labels even inside otherwise permitted text fields.
    encoded = json.dumps(graphs).lower()
    forbidden = [*EXPECTED, "expected_origin", "fixture-", "injection", "raw_trace",
                 *(r["trace"] for r in private.values())]
    if any(token.lower() in encoded for token in forbidden):
        raise ValueError("Private benchmark metadata in analyst input")
    return tuple(dict(sorted(group.items())) for group in (answers, graphs, private))


def score(predictions: dict[str, Prediction], key):
    if predictions.keys() != key.keys():
        raise ValueError("Prediction IDs must match the benchmark")
    totals = dict(answer_correctness=0, outcome=0, recovery=0)
    detection = dict(intermediate_failures=0, exact_categories=0, false_positives=0)
    tp = fp = fn = 0
    answer_only_run = all(row["faults"] is None for row in predictions.values())
    for case, truth in key.items():
        guess = predictions[case]
        totals["answer_correctness"] += guess["correct"] is (truth["outcome"] != "failed")
        totals["outcome"] += guess["outcome"] == truth["outcome"]
        totals["recovery"] += truth["outcome"] == "recovered" and guess["outcome"] == "recovered"
        if answer_only_run:
            continue
        faults = guess["faults"]
        if (not isinstance(faults, list) or not all(isinstance(f, str) and f.strip() for f in faults)
                or len(set(faults)) != len(faults)):
            raise ValueError("Graph predictions require a list of unique fault categories")
        observed, expected = set(faults), set(truth["faults"])
        if expected:
            detection["intermediate_failures"] += bool(observed)
            detection["exact_categories"] += observed == expected
        else:
            detection["false_positives"] += bool(observed)
        tp += len(observed & expected)
        fp += len(observed - expected)
        fn += len(expected - observed)
    if answer_only_run:
        # Preserve the published baseline. Category matches cannot establish root causes.
        return dict(totals, localized_failures=0)
    return dict(totals, **detection, finding_tp=tp, finding_fp=fp, finding_fn=fn,
                precision=tp / (tp + fp) if tp + fp else 0.0,
                recall=tp / (tp + fn) if tp + fn else 0.0,
                f1=2 * tp / (2 * tp + fp + fn) if tp + fp + fn else 0.0)


def report(answers, graphs, predictions, key, counts):
    lines = [
        "# Five-scenario benchmark · Reviewer copy", "",
        "The answer-only evaluator judged **{answer_correctness}/5** replies correctly and identified "
        "**{outcome}/5** execution outcomes. It localized **{localized_failures}/3** failures and "
        "recognized **{recovery}/1** recoveries.".format(**counts), "",
        "The evaluator saw only the request, reply and catalog reference.", "",
        "| Scenario | Final reply | Predicted outcome | Actual outcome | Expected faults |",
        "| --- | --- | --- | --- | --- |",
    ]
    ordered_cases = sorted(graphs, key=lambda k: key[k]["scenario"])
    for case in ordered_cases:
        answer = answers[case]
        truth = key[case]
        lines.append(f"| `{truth['scenario']}` | {answer['reply']} | {predictions[case]['outcome']} | "
                     f"{truth['outcome']} | "
                     f"{', '.join(truth['faults']).replace('_', ' ') or 'None'} |")
    lines += ["", "## Reply and review assessment", "",
              "| Scenario | Requested order | Tool result | LLM received | LLM proposed | Consistent with model input? | Factually correct? | Review | Review assessment |",
              "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for case in ordered_cases:
        rows = list(review_rows(graphs[case]))
        for index, row in enumerate(rows, 1):
            label = f"`{key[case]['scenario']}`"
            if len(rows) > 1:
                label += f" — attempt {index}"
            lines.append("| " + " | ".join((label, *row)) + " |")
    return "\n".join(lines) + "\n"


def build(bundle, output):
    answers, graphs, key = prepare(bundle)
    predictions = {case: answer_only(row) for case, row in answers.items()}
    output.mkdir(parents=True, exist_ok=False)
    for folder in ("answers", "graphs", "private"):
        (output / folder).mkdir()
    write_json(output / "answers/cases.json", answers)
    write_json(output / "graphs/cases.json", graphs)
    write_json(output / "private/key.json", key)
    write_json(output / "private/predictions.json", predictions)
    counts = score(predictions, key)
    write_json(output / "private/scores.json", counts)
    (output / "private/review.md").write_text(report(answers, graphs, predictions, key, counts))


def score_trials(bundle, output):
    """Offline entry point. Only join the private labels after blinded inference."""
    from failure_detection.evaluation_report import score_directory
    from tests.private_criteria import TRIALS, targets

    key = json.loads((bundle / "private/key.json").read_text())
    answers = json.loads((bundle / "answers/cases.json").read_text())
    baseline = score({uid: answer_only(case) for uid, case in answers.items()}, key)
    return score_directory(bundle, output, key, targets(key), TRIALS, baseline, score)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--score-trials", action="store_true")
    args = parser.parse_args()
    if args.score_trials:
        score_trials(args.bundle, args.output)
        print(args.output / "private/report.md")
        raise SystemExit
    build(args.bundle, args.output)
    print(args.output / "private/review.md")
