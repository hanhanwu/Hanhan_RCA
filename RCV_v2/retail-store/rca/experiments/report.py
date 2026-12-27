"""Build the offline iteration comparison after capture and audit."""
import json
import sys
from collections import Counter
from html import escape
from pathlib import Path

from .actions import ACTIONS
from .capture import OUTPUT, read, write
from .evaluate import evaluate, turn_index
from .decision import decide, directory, iteration_source

TEMPLATE = r"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Step 4 · Correction experiments</title>
<style>
*{box-sizing:border-box}body{margin:auto;max-width:1800px;padding:3vw;background:#f5f8f6;color:#152f29;font:15px/1.45 system-ui}
header,summary{font-weight:650}header,small{color:#526d62;font-size:13px}
header,nav{display:flex;align-items:center;gap:14px;flex-wrap:wrap}header{justify-content:space-between}
h1{font-size:clamp(26px,3vw,42px);letter-spacing:-.04em;margin:16px 0 6px}
p{color:#445e54;margin:8px 0 18px}nav{padding:10px 0 20px}
button,select{font:inherit;color:inherit;border:1px solid #bfd1c9;background:white;border-radius:8px;padding:7px 12px;cursor:pointer}
details{margin:12px 0;background:white;border:1px solid #d6e2db;border-radius:12px;overflow:hidden}
summary{cursor:pointer;padding:18px;font-size:17px}summary small{margin-right:8px}
summary span{float:right;background:#edf4f0;border-radius:12px;padding:3px 10px;font-size:13px}
details p{padding:0 18px}
.resolution,.ranking{margin:0 18px 16px;border-radius:8px;padding:12px 18px 12px 36px;background:#edf7f1}
.resolution details{background:transparent;border:0;margin:3px 0}
.resolution summary{padding:0;color:#14563e;font-size:14px}
.resolution details div{padding:4px 0 0 16px}
.resolution li+li,.ranking li+li{margin-top:6px}.resolution b{color:#14563e}
.ranking{background:#fff5dd}.ranking small{display:block}h3{margin:12px 18px;font-size:15px}.scroll{overflow:auto;max-height:76vh}
table{border-collapse:separate;border-spacing:0;width:100%;table-layout:fixed;min-width:1050px;font-size:14px}
th,td{text-align:left;vertical-align:top;padding:12px;border-right:1px solid #e2ebe5;border-bottom:1px solid #e2ebe5;overflow-wrap:anywhere}
thead th{background:#193e34;color:white;position:sticky;top:0;z-index:2}
th:first-child{width:14%;position:sticky;left:0;background:#eaf5ff;color:#183f60}
thead th:first-child{z-index:3;background:#d5ebff}tbody th[colspan]{background:#e5efe9;color:#183c30}
thead details{color:#193e34;font-weight:400;padding:0 10px 8px;margin:6px 0}
thead details summary{font-size:13px;padding:8px 0 0}
thead details p{padding:0;margin:8px 0 0}
th small{display:block;margin:4px 0;font-weight:400}thead small,thead a{color:#d0ebe0;font-size:12px}
pre{white-space:pre-wrap;font:12px/1.55 ui-monospace,monospace;margin:0}
.bad{background:#ffe6e9;color:#83172a}strong,.action{display:block;margin-bottom:8px;font-size:13px}
.change{box-shadow:inset 4px 0 #8535be}.action,nav b{color:#7525a7}
.action{background:#f5ebff;padding:8px;border-radius:6px}.na{background:#f3f5f4;color:#67776f}
nav span{padding:4px 9px;border-radius:6px;font-weight:600}
@media(max-width:760px){summary span{float:none;display:block;width:fit-content;margin-top:8px}}
</style>
<header>Retail support · Step 04 <span>Step 3 Model 1 · {{iteration}}</span></header>
<h1>Correction experiments</h1>
<p><b>{{totals}}</b></p>
<p>Proposals are generated independently from observations. Unsupported or repeated proposals count as failures and replay unchanged. Each attempt starts from a fresh replay with the original fault enabled. Only observable data can inform the correction. A pass requires a clean workflow, the expected answer and a passing healthy control.
Event IDs refer to Step 3. Empty initial memory can differ from the earlier shared session. A dash indicates an unavailable step or attempt. Record links require the local run folder.</p>
<nav><select aria-label="Scenario"><option value="">All scenarios</option></select>
<button type="button">Expand all</button><span class="bad">Error or failure</span><b>Corrective action</b></nav>
<main>{{cards}}</main>
<script>
const cards = [...document.querySelectorAll('main > details')], menu = document.querySelector('select'), button = document.querySelector('button');
for(const card of cards) menu.add(new Option('Scenario '+card.id.slice(-2),card.id));
menu.onchange=()=>{for(const c of cards){c.hidden=!!menu.value && c.id!==menu.value;c.open=!!menu.value&&!c.hidden}
button.hidden=!!menu.value;button.textContent='Expand all'};
button.onclick=()=>{const open=cards.some(c=>!c.open);for(const c of cards)c.open=open;button.textContent=open?'Collapse all':'Expand all'};
</script></html>
"""


def action_description(fix, audit):
    source = fix["source"]
    if source is None:
        return "Unsupported or repeated proposal · unchanged replay"
    action = ACTIONS[source]
    first = audit["operations"][0]
    before, after = first["before"], first["after"]
    if source == "latest_policy" and not any(d.get("effective_date") for d in before):
        action += " No dated alternative was available."
    elif source == "latest_policy" and before and after:
        action += f' {before[0]["source"]} → {after[0]["source"]}.'
    elif source == "newer_revision":
        action += f' Lookup revision {before["lookup"]}, list revision {before["listed"]}. Selected {after}.'
    elif source == "validate_snapshot":
        action = "Validate the acknowledged preference write and its version."
    elif source == "retry_conflict":
        action += f' Listed estimate · {before["listed"]}. Lookup · {before["lookup"]}. Retry · {after}.'
    elif source in ("ack_version", "order_intent", "ack_channel") and fix["stage"] != "Model input":
        if source == "ack_version":
            before, after = before[0], after[0]
        if isinstance(before, str) and before != after:
            action += f" {before} → {after}"
    if fix["stage"] == "Review":
        action += " Reject conflicts and request a revision."
    if fix["stage"] == "Reply":
        action += " Apply only at delivery, after review."
    if before == after and source != "latest_policy":
        action += " No change observed."
    return action


def align(events):
    counts = Counter()
    rows = {}
    after_tool = set()
    for eid, event in events.items():
        i, stage = turn_index(event), event["stage"]
        if stage in ("Tool result", "Tool error"):
            stage = "Tool outcome"
            after_tool.add(i)
        phase = stage == "Model input" and i in after_tool
        key = (i, stage, phase)
        counts[key] += 1
        rows[(*key, counts[key])] = (eid, event)
    return rows


def merge(order, rows):
    for pos, key in enumerate(rows):
        if key not in order:
            following = next((r for r in list(rows)[pos+1:] if r in order), None)
            order.insert(order.index(following) if following else len(order), key)


def column(folder, n, source):
    workflow = read(folder / "workflow.json")
    result = evaluate(folder, n)
    rows = align(workflow["events"])
    target = action = None
    if folder.name == "original":
        if workflow["actual"] != source["actual"] or workflow["requests"] != source["requests"]:
            raise ValueError(f"Baseline diverged: {folder}")
    else:
        fix = read(folder / "correction.json")
        target = next(k for k, (eid, _) in align(source["events"]).items() if eid == fix["location"])
        if target not in rows:
            raise ValueError(f"Missing intervention: {folder}")
        action = action_description(fix, read(folder / "audit.json"))
        if workflow["actual"] == source["expected"]:
            control = evaluate(folder / "regression", 1)
            result["regression"] = control["passed"]
            result["passed"] &= control["passed"]
        result["source_event"] = fix["location"]
        result["action_event"] = rows[target][0]
        write(folder / "result.json", result)
    return rows, target, action, result, folder


def cell(col, key):
    if not col or key not in col[0]:
        return '<td class="na">—</td>'
    rows, target, action, result, _ = col
    eid, event = rows[key]
    errors = result["errors"].get(eid, [])
    applied = key == target and not result.get("unsupported")
    classes = ("bad " if errors else "") + ("change" if applied else "")
    value = event["value"]
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, indent=2)
    label = f'<b class="action">{escape(action)}</b>' if applied else ""
    if event["stage"] == "Tool result" and target == key:
        label += "<b>Tool result</b>"
    error = f'<strong title="{escape(" / ".join(errors))}">{escape(errors[0])}</strong>' if errors else ""
    return f'<td class="{classes}">{label}{error}<pre>{escape(text)}</pre></td>'


def proposal_html(fix):
    action = fix["proposal"]
    reason = fix.get("reason")
    # Earlier proposals contain the rationale within the action sentence.
    if "reason" not in fix:
        for marker in ("—", ", since ", " to confirm ", " so the model receives ", ", which states ", ", so "):
            if marker not in action:
                continue
            before, _, after = action.partition(marker)
            if marker == "—":
                reason, end, suffix = after.partition("—")
                if not end:
                    reason = None
                    continue
                action = before + suffix
            elif marker == ", so ":
                reason, action = before, after
            else:
                action, reason = before, marker.lstrip(", ") + after
            break
    html = escape(action)
    if reason:
        html += ('<details><summary>Reason</summary>'
                 f'<div>{escape(reason)}</div></details>')
    return html


def outcome(decision, wins, source, number, folder):
    if wins:
        label = ("Attempt " if len(wins) == 1 else "Attempts ") + " and ".join(wins) + " passed"
        proposals = []
        for rank in wins:
            fix = read(folder / f"attempt_{rank}" / "correction.json")
            prefix = f"Attempt {rank} · " if len(wins) > 1 else ""
            proposals.append(prefix + proposal_html(fix))
        return label, ('<ul class="resolution">'
                       f'<li><b>Original LLM proposal</b> — {"<br>".join(proposals)}</li>'
                       f'<li><b>Root cause</b> — {escape(decision["root_cause"])}</li>'
                       f'<li><b>Solution</b> — {escape(decision["solution"])}</li></ul>')
    if not decision:
        return ("No pass" if source["suspects"] else "Control"), ""
    if decision.get("status") == "exhausted":
        return "No pass", "<p>Fewer than three workflow locations available.</p>"
    rows = []
    for item in decision["suspects"]:
        eid = item["location"]
        event = source["events"][eid]
        title = f'Turn {turn_index(event)+1} · {eid} · {event["stage"]}'
        rows.append(f'<li><b>{escape(title)}</b> — {escape(item["reason"])}'
                    f'<small>Evidence · {escape(", ".join(item["evidence"]))}</small></li>')
    return f"Iteration {number+1} ready", (
        f'<h3>Next three locations · Iteration {number+1}</h3><ol class="ranking">'
        + "".join(rows) + "</ol>")


def card(out, f):
    original = read(f)
    n = int(f.stem[-2:])
    root = out / f.stem
    baseline = column(root / "original", n, original)
    number = 1
    tables = []
    while True:
        source = iteration_source(root, original, number)
        folder = directory(root, number)
        cols = [baseline] + [column(folder / f'attempt_{s["rank"]}', n, source)
                             for s in source["suspects"]]
        wins = [str(i) for i, col in enumerate(cols) if i and col[3]["passed"]]
        decision = decide(root, original, number)
        status, summary = outcome(decision, wins, source, number, folder)
        tables.append(table(out, f, source, cols))
        if wins or not decision or not decision["suspects"]:
            break
        pending = directory(root, number + 1)
        if not all((pending / f"attempt_{rank}" / "detection.json").exists() for rank in (1, 2, 3)):
            break
        number += 1
    if number > 1:
        status = f"Iteration {number} · {status}"
        tables = [f"<h3>Iteration {i}</h3>{t}" for i, t in enumerate(tables, 1)]
    extra = ""
    check = root / "prevention_check"
    if (check / "workflow.json").exists():
        verdict = "passed" if evaluate(check, n)["passed"] else "failed"
        extra = (f'<p>Separate prevention check · {verdict}. Replayed the draft correction from Scenario 08. '
                 f'<a href="{f.stem}/prevention_check/audit.json">Audit</a> · '
                 f'<a href="{f.stem}/prevention_check/detection.json">Checks</a></p>')
    parts = [f'<details id="{f.stem}" {"open" if n == 2 else ""}><summary><small>{n:02}</small> '
             f'{escape(original["requests"][-1])}<span>{status}</span></summary>', summary,
             f'<p>Expected final answer · {escape(original["expected"])}</p>', extra,
             *reversed(tables), '</details>']
    return "".join(parts), wins, number, bool(decision and decision.get("suspects"))


def table(out, f, source, cols):
    cols += [None] * (4-len(cols))
    source_rows = align(source["events"])
    order = list(source_rows)
    for col in cols:
        if col:
            merge(order, col[0])
    parts = ['<div class="scroll"><table><thead><tr><th>Workflow</th>']
    for i, col in enumerate(cols):
        title = f"Attempt {i}" if i else "Original execution"
        if not col:
            parts.append(f'<th>{title}<small>Unavailable</small></th>')
            continue
        _, target, _, result, folder = col
        link = folder.relative_to(out)
        links = [("Record", "execution.json"), ("Trace", f'traces/{f.name}'), ("Checks", "detection.json")]
        if target:
            links.extend([("Action", "correction.json"), ("Audit", "audit.json")])
        if "regression" in result:
            links.append(("Control", "regression/result.json"))
        state = "Passed" if result["passed"] else "Failed" if result["errors"] else "Unverified"
        if result["unverifiable"]:
            state += " · checks incomplete"
        if result.get("regression") is False:
            state = "Regression failed"
        proposal = ""
        if target:
            fix = read(folder / "correction.json")
            if fix["source"] is None:
                state = "Unsupported · failed"
            proposal = (f'<details><summary>LLM proposal</summary>{escape(fix["proposal"])}'
                        f'<p>{escape(fix["reason"])}</p></details>')
        parts.append(f'<th>{title} · {state}{proposal}<small>' + " · ".join(
            f'<a href="{link}/{file}">{label}</a>' for label, file in links) + '</small></th>')
    parts.append('</tr></thead><tbody>')
    turn = None
    for key in order:
        if turn != key[0]:
            turn = key[0]
            parts.append(f'<tr><th colspan="5">Turn {turn+1} · {escape(source["requests"][turn])}</th></tr>')
        eid, event = source_rows.get(key, ("", {"stage": key[1]}))
        parts.append(f'<tr><th><small>{eid}</small>{escape(event["stage"])}</th>' +
                     "".join(cell(c, key) for c in cols) + '</tr>')
    parts.append('</tbody></table></div>')
    return "".join(parts)


def build(out):
    meta = read(out / "manifest.json")
    if meta.get("protocol") != "independent-v4":
        raise ValueError("Legacy results must be replayed before evaluation")
    src = OUTPUT / "step3_fault_localization" / meta["source_run"]
    cards = []
    meta.update(passed_attempts={}, completed_iterations={}, next_iterations={})
    for f in sorted(src.glob("execution_*.json")):
        markup, wins, number, pending = card(out, f)
        meta["completed_iterations"][f.stem] = number
        if pending:
            meta["next_iterations"][f.stem] = number + 1
        cards.append(markup)
        meta["passed_attempts"][f.stem] = wins
    results = list(out.glob("execution_*/**/attempt_*/result.json"))
    meta["attempts"] = len(results)
    meta["unsupported_attempts"] = sum(read(p)["unsupported"] for p in results)
    meta["correct_replies"] = sum("regression" in read(p) for p in results)
    meta["healthy_controls_passed"] = sum(read(p).get("regression", False) for p in results)
    meta["passed_scenarios"] = sum(bool(ranks) for ranks in meta["passed_attempts"].values())
    latest = max(meta["completed_iterations"].values())
    title = "Iteration 01" if latest == 1 else f"Iterations 1–{latest}"
    totals = (f'{meta["passed_scenarios"]} scenarios resolved · {len(meta["next_iterations"])} awaiting the next iteration'
              f' · {len(results)} attempts · {meta["unsupported_attempts"]} unsupported or repeated'
              f' · {meta["correct_replies"]} correct final replies')
    html = TEMPLATE.replace("{{iteration}}", title).replace("{{totals}}", totals).replace("{{cards}}", "".join(cards))
    (out / "report.html").write_text(html)
    meta["complete"] = True
    write(out / "manifest.json", meta)


if __name__ == "__main__":
    build(Path(sys.argv[1]))
