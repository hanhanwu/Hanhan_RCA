"""Render a local Step 3 run with python -m rca.localization_report RUN_DIRECTORY."""
import json
import sys
from html import escape
from pathlib import Path

from .report import read


TEMPLATE = r"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Step 3 · Fault localization</title>
<style>
{{css}}
.outcomes{display:grid;grid-template-columns:1fr 1fr;border-top:1px solid #d6e2db}
.outcomes div{padding:16px 20px}.outcomes small{display:block;margin-bottom:5px}
.outcomes div+div{border-left:1px solid #d6e2db}
table{min-width:900px}thead th:first-child{width:16%}thead th:nth-child(2){width:32%}
thead th:nth-child(3){width:72px}thead th:last-child{width:19%}
td{color:#243e36}pre{white-space:pre-wrap;margin:0;font-size:12px}
.rank1{--ink:#a71e39;--bg:#ffeff2}.rank2{--ink:#a74306;--bg:#fff1e5}.rank3{--ink:#795900;--bg:#fff9da}
.pin{background:var(--ink);color:white;display:inline-block;font-weight:700;text-decoration:none;border-radius:6px;padding:6px 12px}
tbody tr:not(.rank0) th{background:var(--bg);border-left:4px solid var(--ink)}
td a{display:block;margin-bottom:6px;color:#166653}
tr:target{outline:3px solid #187562;outline-offset:-3px}
tr{scroll-margin-top:18vh}code{margin-top:8px;color:#536d62}
</style>
<header><small>Retail support · Step 03</small><small>{{total}} scenarios · {{failed}} final mismatches</small></header>
<h1>Fault localization</h1>
<aside>{{model}}</aside>
<nav><button aria-pressed="true">All scenarios</button><button aria-pressed="false">Final mismatches</button>
<select aria-label="Scenario"><option value="">Choose scenario</option></select></nav>
<aside>Follow an evidence link to inspect the recorded event. Ranks indicate hypotheses awaiting verification.</aside>
<main>{{cards}}</main>
<script>
const cards=[...document.querySelectorAll('.case')], select=document.querySelector('select');
const buttons=[...document.querySelectorAll('button')];
for(const card of cards){
 const title=card.querySelector('summary');
 select.add(new Option(title.firstChild.textContent+' · '+title.childNodes[1].textContent,card.id));
}
function filter(mode){
 buttons.forEach((b,i)=>b.setAttribute('aria-pressed',String(i===mode)));
 for(const c of cards){
   c.hidden=mode===2?c.id!==select.value:mode===1&&c.dataset.failed!=='1';
   c.open=!c.hidden&&mode!==0;
 }
}
buttons.forEach((b,i)=>b.onclick=()=>{select.value='';filter(i)});
select.onchange=()=>filter(select.value?2:0);
function reveal(){
 const target=document.getElementById(location.hash.slice(1));
 if(!target)return;
 const card=target.closest('.case');
 if(!card)return;
 if(card.hidden){select.value=card.id;filter(2)}
 card.open=true;
 target.scrollIntoView({block:'center'});
}
window.addEventListener('hashchange',reveal);
reveal();
</script></html>
"""


def card(key, data, opened):
    failed = data["failed"]
    events = data["events"]
    suspects = {s["location"]: s for s in data["suspects"]}
    label = "Mismatch" if failed else "Matched"
    parts = [f'<details class="case" id="{key}" data-failed="{int(failed)}" {"open" if opened else ""}>',
             f'<summary><small>{key[-2:]}</small>{escape(data["requests"][-1])}'
             f'<span class="badge {"error" if failed else ""}">{label}</span></summary>',
             '<div class="outcomes"><div><small>Expected final answer</small>',
             escape(data["expected"]), '</div><div><small>Actual final answer</small>',
             escape(data["actual"]), '</div></div>']
    turn = None
    for eid, event in events.items():
        index = int(event["path"].split("]")[0].split("[")[1])
        if index != turn:
            if turn is not None:
                parts.append('</tbody></table></div>')
            turn = index
            parts.append(f'<h3><small>Turn {turn+1}</small>{escape(data["requests"][turn])}</h3>'
                         '<div class="scroll"><table><thead><tr><th>Workflow</th>'
                         '<th>Recorded execution</th><th>Rank</th><th>Rank reason</th><th>Evidence</th>'
                         '</tr></thead><tbody>')
        suspect = suspects.get(eid)
        rank = suspect["rank"] if suspect else 0
        marker = reason = links = ""
        if suspect:
            marker = f'<span class="pin">#{rank}</span>'
            reason = escape(suspect["reason"])
            if "lambdamart" in suspect:
                features = suspect["lambdamart"]
                reason += (f'<br><small>LambdaMART {suspect["score"]:.4f} · '
                           f'Ochiai {features["ochiai"]:.4f} · '
                           f'{"First anomaly" if features["first"] else "Later anomaly"}'
                           f'{" · Score tie, ordered by event" if suspect["tied"] else ""}</small>')
            if "ochiai" in suspect:
                stat = suspect["ochiai"]
                reason += (f'<br><small>Ochiai {suspect["score"]:.4f} · {escape(stat["feature"])}'
                           f' · {stat["f"]}/{stat["F"]} failures · {stat["p"]} successes</small>')
            if "factors" in suspect:
                factors = suspect["factors"]
                reason += (f'<br><small>Score {suspect["score"]:.3f} · Evidence {factors["evidence"]:.2f}'
                           f' · Origin {factors["origin"]:.2f} · Impact {factors["impact"]:.2f}</small>')
            links = "".join(f'<a href="#{key}-{ref}" title="{escape(events[ref]["path"])}">'
                            f'{ref} · {escape(events[ref]["stage"])}</a>' for ref in suspect["evidence"])
        value = event["value"]
        detail = escape(value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, indent=2))
        parts.append(f'<tr id="{key}-{eid}" class="rank{rank}"><th><small>{eid}</small>{escape(event["stage"])}</th>'
                     f'<td><pre>{detail}</pre><code>{escape(event["path"])}</code></td>'
                     f'<td>{marker}</td><td>{reason}</td><td>{links}</td></tr>')
    parts.append('</tbody></table></div>')
    if failed and not suspects:
        parts.append('<p>No supported location identified.</p>')
    parts.append('</details>')
    return "".join(parts)


def build(directory):
    meta = read(directory / "manifest.json")
    if not meta["complete"]:
        raise ValueError("Incomplete localization")
    cases = {k: read(directory / f"{k}.json") for k in meta["executions"]}
    first = next((k for k, d in cases.items() if d["failed"]), None)
    cards = "".join(card(k, d, k == first) for k, d in cases.items())
    # Embed the Step 2 stylesheet so the exported report also works offline.
    css = Path(__file__).with_name("report.html").read_text().split("<style>")[1].split("</style>")[0]
    label = meta.get("label", "Model 1 · LLM analysis · " + meta["model"])
    return (TEMPLATE.replace("{{css}}", css).replace("{{model}}", escape(label))
            .replace("{{total}}", str(len(cases))).replace("{{failed}}", str(sum(d["failed"] for d in cases.values())))
            .replace("{{cards}}", cards))


if __name__ == "__main__":
    directory = Path(sys.argv[1])
    (directory / "report.html").write_text(build(directory))
