"""Build the offline iteration comparison after capture and audit."""
import json
import sys
from collections import Counter
from html import escape
from pathlib import Path

from .. import metrics, runs
from .agent import PROTOCOL
from .capture import read, write
from .evaluate import check_replay, evaluate, turn_index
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
.recovered{background:#ffdfb5;color:#843700}
.bad{background:#ffe6e9;color:#83172a}strong,.action{display:block;margin-bottom:8px;font-size:13px}
.change{box-shadow:inset 4px 0 #8535be}.action,nav b{color:#7525a7}
.action{background:#f5ebff;padding:8px;border-radius:6px}.na{background:#f3f5f4;color:#67776f}
.matrix .passed{color:#126341}.matrix .failed{color:#a31e37}.matrix{overflow:auto}.matrix table{min-width:600px;background:white}
.matrix details{margin:0;border:0}.matrix summary{font-size:14px;padding:0}
.matrix td,.matrix th{padding:9px}.matrix p{padding:0;font-size:13px;margin-bottom:0}
.matrix a{color:inherit}.matrix td{vertical-align:top}
nav span{padding:4px 9px;border-radius:6px;font-weight:600}
@media(max-width:760px){summary span{float:none;display:block;width:fit-content;margin-top:8px}}
</style>
<header>Retail support · Step 04 <span>{{localizer}} · {{iteration}}</span></header>
<h1>Correction experiments</h1>
<p><b>{{totals}}</b></p>
<p>Each frozen proposal is compiled into a restricted query. Fidelity compares the recorded change with the proposal. Workflow success is scored separately. Each attempt starts from a fresh replay with the original fault enabled. Only observable data can inform the correction. Top-1 counts clean passes at the first location. Top-3 counts each scenario once if any of its first three locations passes cleanly. Recoveries earn no credit. Clean passes and verified recoveries require the expected reply and a passing healthy control. Orange marks a recovered error. Red marks an unresolved error or failure.
Event IDs refer to Step 3. Empty initial memory can differ from the earlier shared session. A dash indicates an unavailable step or attempt. Record links require the local run folder.</p>
<h2>Attempt outcomes and fidelity</h2>
<p>Expand a fidelity rating to see how the intervention followed the proposal. A faithful correction can leave earlier errors unresolved.</p>
<div class="matrix">{{matrix}}</div>
<nav><select aria-label="Scenario"><option value="">All scenarios</option></select>
<button type="button">Expand all</button><span class="bad">Unresolved error or failure</span><span class="recovered">Recovered</span><b>Corrective action</b></nav>
<main>{{cards}}</main>
<script>
const cards = [...document.querySelectorAll('main > details')], menu = document.querySelector('select'), button = document.querySelector('button');
for(const a of document.querySelectorAll('.matrix a'))a.onclick=()=>{
 const card=document.getElementById(a.hash.slice(1));menu.value=card.id;menu.onchange();card.open=true};
for(const card of cards) menu.add(new Option('Scenario '+card.id.slice(-2),card.id));
menu.onchange=()=>{for(const c of cards){c.hidden=!!menu.value && c.id!==menu.value;c.open=!!menu.value&&!c.hidden}
button.hidden=!!menu.value;button.textContent='Expand all'};
button.onclick=()=>{const open=cards.some(c=>!c.open);for(const c of cards)c.open=open;button.textContent=open?'Collapse all':'Expand all'};
</script></html>
"""


def action_description(fix, audit):
    if not audit["operations"]:
        return "No change recorded"
    row = audit["operations"][0]
    names = {"orders": "open orders", "requests": "customer requests", "history": "previous lookups",
             "results": "current lookup result", "reads": "retrieved preference",
             "commits": "acknowledged writes", "catalog": "eligible policy documents"}
    source = names[row["relation"]]
    values = json.dumps(row["evidence"], ensure_ascii=False)
    return f"Used {source} · {values}"


ICONS = {"Faithful": "✅", "Partial": "🟠", "No effect": "🔴", "Unsupported": "⚪", "Blocked": "⛔"}


def fidelity_table(out, meta):
    ranks = range(1, 4)
    headings = "".join(f"<th>Attempt {rank}</th>" for rank in ranks)
    parts = [f"<table><thead><tr><th>Scenario</th>{headings}</tr></thead><tbody>"]
    counts = Counter()
    for name, total in meta["completed_iterations"].items():
        for i in range(1, total+1):
            root = directory(out/name, i)
            if not (root/"attempt_1").exists():
                continue
            label = name[-2:] + (f" · Round {i}" if total > 1 else "")
            parts.append(f'<tr><th><a href="#{name}">{label}</a></th>')
            for rank in ranks:
                folder = root/f"attempt_{rank}"
                if not folder.exists():
                    parts.append('<td>—</td>')
                    continue
                verdict = read(folder/"fidelity.json")
                review = meta.get("audit_review", {}).get(str(folder.relative_to(out)))
                if review and review["digest"] == verdict["digest"]:
                    verdict = review
                rating = verdict["rating"]
                counts[rating] += 1
                result = read(folder/"result.json")["outcome"]
                proposal = read(folder/"proposal.json")
                location = escape(proposal["location"] + " · " + proposal["stage"])
                parts.append(f'<td><b class="{result}">{escape(result.title())}</b> · {location}'
                             f'<details><summary>{ICONS[rating]} {rating}</summary>'
                             f'<p>{escape(verdict["reason"])}</p></details></td>')
            parts.append('</tr>')
    meta["fidelity"] = dict(counts)
    return "".join(parts) + "</tbody></table>"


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


def column(folder, n, source, *, saved=False):
    workflow = read(folder / "workflow.json")
    if saved:
        check_replay(folder)
        result = read(folder / "result.json")
    else:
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
        result["no_effect"] = not bool(read(folder / "audit.json")["operations"])
        result["source_event"] = fix["location"]
        result["action_event"] = rows[target][0]
        if not saved:
            write(folder / "result.json", result)
    return rows, target, action, result, folder


def cell(col, key):
    if not col or key not in col[0]:
        return '<td class="na">—</td>'
    rows, target, action, result, _ = col
    eid, event = rows[key]
    errors = result["errors"].get(eid, [])
    applied = key == target and not result.get("unsupported") and not result.get("no_effect")
    recovered = result.get("recovery", {}).get("error") == eid
    state = "recovered " if recovered else "bad " if errors else ""
    classes = state + ("change" if applied else "")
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


@metrics.experiment(lambda out, f: out / f.stem)
def card(out, f, *, benchmark=False):
    original = read(f)
    n = int(f.stem[-2:])
    root = out / f.stem
    if benchmark and not original["suspects"]:
        return f'<p>Scenario {n:02} · Abstained</p>', [], 1, False
    baseline = column(root / "original", n, original)
    number = 1
    tables = []
    while True:
        source = iteration_source(root, original, number)
        folder = directory(root, number)
        cols = [baseline]
        for suspect in source["suspects"]:
            attempt = folder / f'attempt_{suspect["rank"]}'
            saved = benchmark and suspect["rank"] == 1 and (attempt / "result.json").exists()
            cols.append(column(attempt, n, source, saved=saved))
        wins = [str(i) for i, col in enumerate(cols) if i and col[3]["outcome"] in ("passed", "recovered")]
        if benchmark:
            decision = None
            status = " · ".join(f'{i} {col[3]["outcome"]}' for i, col in enumerate(cols[1:], 1))
            summary = ""
        else:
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
            links.extend([("Program", "correction.json"), ("Retries", "compilation.json"),
                          ("Audit", "audit.json"), ("Initial assessment", "fidelity.json")])
        if "regression" in result:
            links.append(("Control", "regression/result.json"))
        state = "Passed" if result["passed"] else "Failed" if result["errors"] else "Unverified"
        if result.get("recovery"):
            info = result["recovery"]
            state = (f'🔵 Recovered<small>Timeout at {info["error"]} · verified fallback '
                     f'from {info["source"]} at {info["fallback"]}</small>')
        if result["unverifiable"]:
            state += " · checks incomplete"
        if result.get("regression") is False:
            state = "Regression failed"
        proposal = ""
        if target:
            fix = read(folder / "correction.json")
            if fix["source"] is None:
                state = "Unsupported · failed"
            program = escape(json.dumps(fix["program"], ensure_ascii=False, indent=2))
            trials = read(folder / "compilation.json")
            detail = trials[-1].get("gap") or trials[-1].get("error")
            note = f"Generation calls · {len(trials)}"
            if detail:
                note += " · Unresolved critique or validation feedback · " + escape(detail)
            proposal = (f'<details><summary>LLM proposal</summary>{escape(fix["proposal"])}'
                        f'<p>{escape(fix["reason"])}</p></details>'
                        f'<details><summary>Generated query</summary><pre>{program}</pre><p>{note}</p></details>')
        parts.append(f'<th>{title} · {state}{proposal}<small>' + " · ".join(
            f'<a href="{link}/{file}">{label}</a>' for label, file in links) + '</small></th>')
    parts.append('</tr></thead><tbody>')
    turn = None
    for key in order:
        if turn != key[0]:
            turn = key[0]
            parts.append(f'<tr><th colspan="{len(cols)+1}">Turn {turn+1} · {escape(source["requests"][turn])}</th></tr>')
        eid, event = source_rows.get(key, ("", {"stage": key[1]}))
        parts.append(f'<tr><th><small>{eid}</small>{escape(event["stage"])}</th>' +
                     "".join(cell(c, key) for c in cols) + '</tr>')
    parts.append('</tbody></table></div>')
    return "".join(parts)


def build(out):
    meta = read(out / "manifest.json")
    if meta.get("protocol") != PROTOCOL:
        raise ValueError("Legacy results must be replayed before evaluation")
    src = runs.rankings(out)
    benchmark = meta.get("scope") == "benchmark"
    cards = []
    meta.update(passed_attempts={}, recovered_attempts={}, completed_iterations={}, next_iterations={})
    for f in sorted(src.glob("execution_*.json")):
        if benchmark and not read(f)["failed"]:
            continue
        markup, wins, number, pending = card(out, f, benchmark=benchmark)
        meta["completed_iterations"][f.stem] = number
        if pending:
            meta["next_iterations"][f.stem] = number + 1
        cards.append(markup)
        root = directory(out/f.stem, number)
        recovered = [rank for rank in wins if read(root/f"attempt_{rank}"/"result.json").get("recovery")]
        meta["recovered_attempts"][f.stem] = recovered
        meta["passed_attempts"][f.stem] = [rank for rank in wins if rank not in recovered]
    results = list(out.glob("execution_*/**/attempt_*/result.json"))
    meta["attempts"] = len(results)
    trials = [read(p.parent/"compilation.json") for p in results]
    meta["generation_calls"] = sum(map(len, trials))
    meta["unresolved_reviews"] = sum("gap" in t[-1] or "error" in t[-1] for t in trials)
    meta["unsupported_attempts"] = sum(read(p)["unsupported"] for p in results)
    meta["correct_replies"] = sum("regression" in read(p) for p in results)
    meta["healthy_controls_passed"] = sum(read(p).get("regression", False) for p in results)
    meta["passed_scenarios"] = sum(bool(ranks) for ranks in meta["passed_attempts"].values())
    meta["recovered_scenarios"] = sum(bool(ranks) and not meta["passed_attempts"][name]
                                      for name, ranks in meta["recovered_attempts"].items())
    meta["resolved_scenarios"] = meta["passed_scenarios"] + meta["recovered_scenarios"]
    latest = max(meta["completed_iterations"].values(), default=1)
    title = "Iteration 01" if latest == 1 else f"Iterations 1–{latest}"
    totals = (f'{meta["resolved_scenarios"]} scenarios resolved · {meta["passed_scenarios"]} clean passes · 🔵 {meta["recovered_scenarios"]} recovered · {len(meta["next_iterations"])} awaiting the next iteration'
              f' · {len(results)} attempts · {meta["unsupported_attempts"]} unsupported or repeated'
              f' · {meta["correct_replies"]} correct final replies')
    if benchmark and cards:
        title = "Initial rankings"
        scores = metrics.compare(runs.root_for(out.resolve()), out.name)
        meta["comparison"] = scores
        rates = [f'Top-{k} {scores[f"top{k}_passes"]}/{scores["failed_executions"]} '
                 f'({scores[f"top{k}_pass_rate"]:.2%})' for k in (1, 3)]
        counts = Counter(read(p)["outcome"] for p in results)
        totals = " · ".join([*rates, f"{len(results)} attempts", f'{counts["passed"]} passed',
                             f'{counts["recovered"]} recovered', f'{counts["failed"]} failed'])
    matrix = fidelity_table(out, meta)
    totals += f' · {meta["fidelity"].get("Faithful", 0)} faithful · {meta["fidelity"].get("Partial", 0)} partial'
    label = {"model1_llm": "Model 1 · LLM analysis", "model2_trace_comparison": "Model 2 · Trace comparison",
             "model3_statistical": "Model 3 · Ochiai",
             "model4_lambdamart": "Model 4 · LambdaMART"}
    template = TEMPLATE.replace("{{localizer}}", escape(label.get(out.name, out.name)))
    html = template.replace("{{matrix}}", matrix).replace("{{iteration}}", title).replace("{{totals}}", totals).replace("{{cards}}", "".join(cards))
    (out / "report.html").write_text(html)
    meta["complete"] = True
    write(out / "manifest.json", meta)


if __name__ == "__main__":
    build(Path(sys.argv[1]))
