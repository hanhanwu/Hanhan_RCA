"""Offline Step 2 evaluation. Run with python -m rca.report [run-directory]."""
import json
import sys
from collections import Counter, defaultdict
from html import escape
from pathlib import Path

OUTPUT = Path(__file__).resolve().parents[2] / "output"
# Reviewed fixture fault locations. These are never inferred from detector judgments.
FAULT = {
    "baseline": None, "stale_policy": "Policy", "stale_memory": "Memory",
    "stale_version": "Memory", "wrong_order": "Tool call",
    "wrong_backend_result": "Tool result", "tool_timeout": "Tool result",
    "missing_tool_result": "Model input", "wrong_draft": "Draft",
    "review_recovery": "Draft", "stale_order_in_follow_up": "Tool call",
}
STAGE = {
    "order_id_consistency": "Tool call", "tool_execution": "Tool result",
    "tool_result": "Tool result", "model_tool_payload": "Model input",
    "response_eta": "Reply", "memory_consistency": "Memory", "draft_review": "Review",
    "draft_correction": "Recovery", "final_response_emission": "Reply",
    "intermediate_errors": "Intermediate steps", "policy_compliance": "Policy",
    "intent": "Reply", "intent_understanding": "Request", "response_correctness": "Reply", "recovery": "Recovery",
}
STATUS = {"pass": "Pass", "fail": "Fail", "not_applicable": "N/A", "no_need": "No Need", "unverifiable": "Unverifiable"}


def read(path):
    return json.loads(path.read_text())


def compare(expected, actual, key):
    groups = defaultdict(list)
    for item in actual:
        groups[item[key]].append(item)
    if groups.keys() != expected.keys():
        raise ValueError("Missing or unexpected criteria")
    for name, labels in expected.items():
        for label, item in zip(labels if isinstance(labels, list) else [labels],
                               groups[name], strict=True):
            yield name, label, item


def finding(name, item):
    value = item["status"]
    color = "red" if value == "fail" else "neutral"
    text = STATUS[value]
    if name in ("draft_correction", "recovery") and value == "pass":
        color, text = "blue", "Pass · Recovered"
    refs = "".join(f"<code>{escape(ref)}</code>" for ref in item["evidence"])
    title = name.replace("_", " ").capitalize().replace("eta", "ETA")
    return (f'<details class="finding {color}"><summary>{title} <strong>{text}</strong></summary>'
            f'<p>{escape(item["reason"])}</p>{refs}</details>')


def workflow(turn, expected, fault, origin):
    rows = {}
    for event in turn["timeline"]:
        name, a = event["name"], event.get("attributes", {})
        if name == "retail.policy_retrieval" and a["documents"]:
            rows["Policy"] = ", ".join(d["source"] for d in a["documents"])
            if a.get("candidates"):
                versions = ", ".join(f'{d["source"]} ({d["effective_date"]})' for d in a["candidates"])
                rows["Policy"] += f' selected on {a["as_of"]}. Available versions · {versions}'
        elif name == "retail.memory_read" and a.get("value"):
            rows["Memory"] = f"Stored {a['storage']['value']} · read {a['value']}"
        elif name == "tool.called":
            rows["Tool call"] = f"{a['tool_name']}({', '.join(map(str, a['arguments'].values()))})"
        elif name == "retail.memory_write":
            rows["Memory write"] = f"{a['value']} · {a['commit_status']}"
        elif name == "tool.result":
            rows["Tool result"] = str(a["result"])
        elif name == "tool.error":
            rows["Tool result"] = a["error_details"]
        elif name == "retail.message_reviewed":
            rows.setdefault("Draft", a["draft"])
            rows["Review"] = rows.get("Review", "") + ("Accepted" if a["passed"] else "Rejected → ")

    if "Tool result" in rows:
        ids = {r["attributes"]["tool_call_id"] for r in turn["timeline"] if r["name"] == "tool.called"}
        messages = [m for r in turn["timeline"] for m in r.get("tool_messages", [])
                    if m["tool_call_id"] in ids]
        if messages:
            rows["Model input"] = "Payload present" if messages[-1].get("content") else "Empty payload"
    if fault and fault not in rows:
        raise ValueError(f"Missing fixture stage {fault}")
    rows["Intermediate steps"] = "Error" if fault else "No error"
    rows["Reply"] = " ".join(turn["final_response"])
    rows["Recovery"] = ""
    for stage, detail in rows.items():
        content = escape(detail)
        if stage == fault:
            content = f'<b class="error">{escape(origin)}</b>' + (f"<br>{content}" if content else "")
        if stage == "Reply":
            correct = expected["expected_reply"]
            if correct != detail:
                content = f'<b class="error">{content}</b><br>Expected · {escape(correct)}'
            else:
                content += ' <span class="match">✓ Expected</span>'
        yield stage, content


def render_turn(turn, case, index, pairs, counts):
    cells = defaultdict(lambda: [[], []])
    failures = defaultdict(list)
    for method, findings in enumerate(pairs):
        for name, label, item in findings:
            if label == "fail":
                failures[STAGE[name]].append(name.replace("_", " ").replace("eta", "ETA"))
            counts[method][item["status"]] += 1
            if name in ("draft_correction", "recovery") and item["status"] == "pass":
                counts[method]["recovered"] += 1
            cells[STAGE[name]][method].append(finding(name, item))
    fault = FAULT[case["name"]] if index == len(case["turns"]) - 1 else None
    rows = dict(workflow(turn, case["turns"][index], fault, case["expected_origin"]))
    for stage in cells:
        rows.setdefault(stage, "")
    order = ["Request", "Policy", "Memory", "Tool call", "Memory write", "Tool result", "Model input",
             "Draft", "Review", "Intermediate steps", "Reply", "Recovery"]
    html = [f'<h3><small>Turn {index+1}</small> {escape(turn["task"])}</h3>',
            '<div class="scroll"><table><thead><tr><th>Recorded workflow · ground truth</th>'
            '<th>Deterministic</th><th>LLM judge</th></tr></thead><tbody>']
    for stage in order:
        if stage not in rows:
            continue
        style = ' class="fault"' if stage == fault else ""
        expected = ""
        if failures[stage]:
            labels = ", ".join(failures[stage])
            expected = f'<div class="error"><b>Expected failure · {escape(labels)}</b></div>'
        html.append(f'<tr><th{style}><small>{stage}</small>{expected}{rows[stage]}</th>')
        for group in cells[stage]:
            html.append('<td>' + (''.join(group) or '—') + '</td>')
        html.append('</tr>')
    return "".join(html) + "</tbody></table></div>"


def build(run):
    meta = read(run / "manifest.json")
    source = run.parents[1] / "step1_execution_traces" / meta["source_run"]
    manifest = read(source / "manifest.json")
    if not meta["complete"] or not manifest["complete"]:
        raise ValueError("Incomplete capture or detection run")
    truth = read(source / "ground_truth.json")
    methods = ("deterministic", "lm_judge")
    reference = "step2_lm_judge_ground_truth.json"
    legacy = f"step2_lm_judge_ground_truth_v{meta['prompt_version']}.json"
    if meta["prompt_version"] in ("1", "2") and (source / legacy).exists():
        reference = legacy
    refs = [read(source / "step2_deterministic_ground_truth.json"), read(source / reference)]
    entries = manifest["executions"]
    cards, totals = [], [Counter(), Counter()]
    opened = False
    recovered_cases = flagged_cases = 0
    for entry in entries:
        filename = Path(entry["file"]).name
        key = Path(filename).stem
        case = truth[key]
        files = [source / entry["file"], *(run / m / filename for m in methods)]
        docs = [read(f) for f in files]
        if any(d["execution_id"] != key for d in docs):
            raise ValueError(key)
        turns = [d["turns"] for d in docs] + [r[key]["turns"] for r in refs]
        counts = [Counter(), Counter()]
        body = []
        for i, (turn, det, lm, de, le, _) in enumerate(zip(*turns, case["turns"], strict=True)):
            if any(t["turn_id"] != i+1 for t in (turn, det, lm, de, le)):
                raise ValueError("Turn mismatch")
            pairs = (compare(de["expected_checks"], det["checks"], "check"),
                     compare(le["expected_judgments"], lm["judgments"], "criterion"))
            body.append(render_turn(turn, case, i, pairs, counts))
        for total, local in zip(totals, counts):
            total.update(local)
        failed = sum(c["fail"] for c in counts)
        flagged_cases += bool(failed)
        badge = f'{failed} failed check' + ('s' if failed != 1 else '')
        links = " · ".join(f'<a href="{escape(str(f.relative_to(run, walk_up=True)))}">{label}</a>'
                           for f, label in zip(files, ["Execution", "Checks", "Judgments"]))
        title = escape(case["name"].replace("_", " ").capitalize())
        recovered = any(c["recovered"] for c in counts)
        recovered_cases += int(recovered)
        cards.append(f'<details class="case" id="{key}" data-failed="{int(bool(failed))}" '
                     f'data-recovered="{int(recovered)}" {"open" if failed and not opened else ""}>'
                     f'<summary><small>{key.split("_")[-1]}</small>{title}'
                     f'<span class="badge {"error" if failed else ""}">{badge}</span></summary>'
                     + "".join(body) + f'<footer>{links}</footer></details>')
        opened = opened or bool(failed)
    stats = []
    for title, number in [("Scenarios flagged", flagged_cases),
                          ("Deterministic fails", totals[0]["fail"]),
                          ("LLM judge fails", totals[1]["fail"]),
                          ("Recovery flagged", recovered_cases)]:
        stats.append(f'<div><small>{title}</small><b>{number}</b></div>')
    template = Path(__file__).with_name("report.html").read_text()
    return (template.replace("{{stats}}", "".join(stats))
            .replace("{{reference}}", reference)
            .replace("{{run}}", escape(run.name)).replace("{{source}}", escape(source.name))
            .replace("{{scope}}", f'{len(cards)} scenarios · {sum(e["turns"] for e in entries)} turns')
            .replace("{{cards}}", "".join(cards)))


if __name__ == "__main__":
    directory = (Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else
                 max((OUTPUT / "step2_failure_detection").glob("*/manifest.json")).parent)
    path = directory / "report.html"
    path.write_text(build(directory))
    print(path)
