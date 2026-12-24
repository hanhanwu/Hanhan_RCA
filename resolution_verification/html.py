"""Render measured facts separately from model commentary."""
import json
from html import escape

from .run import RESULT, fingerprint


def load():
    data = json.loads(RESULT.read_text())
    if data["source"] != fingerprint():
        raise ValueError("Refresh Layer 5 before publishing changed trials")
    return data


def table(headings, rows):
    head = "".join(f"<th>{escape(h)}</th>" for h in headings)
    body = "".join("<tr>" + "".join(f"<td>{escape(str(v))}</td>" for v in row)
                   + "</tr>" for row in rows)
    return f'<table class="checks"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>'


CHECK = {"lookup_order":"Lookup uses requested order", "reply_order":"Reply uses requested order",
         "draft_day":"Every draft matches record", "first_draft":"First draft matches lookup",
         "reply_day":"Reply matches record", "draft_input":"Draft input contains lookup result",
         "versioned_value":"Date and version match one record"}
ENV = {"agent":"Actual agent", "versioned_lookup":"Versioned lookup", "fixture":"Simulation"}


def box(text, color=""):
    return f'<span class="node {color}">{escape(text)}</span>'


def experiment(run, label):
    plan = run["plan"]
    spec = plan["spec"]
    tests = " · ".join(CHECK[k] for k in spec["checks"])
    status = run["status"]
    color = {"Passed":"good","Failed":"bad"}.get(status, "")
    html = ['<div class="route">', box(ENV[spec["environment"]]), '→',
            box(spec["inputs"]), '→', box(tests), '→', box(status, color), '</div>']
    if run.get("reason"):
        html.append(f'<p class="hint">{escape(run["reason"])}</p>')
    for a in run["attempts"]:
        html.append('<div class="route">'+escape(a["id"])+"".join(
            box(CHECK[k]+(" ✓" if ok else " ×"), "good" if ok else "bad")
            for k,ok in a["checks"].items())+"</div>")
    html.append("<details><summary>Requested test conditions</summary><p>"+
                escape(plan["next_experiment"])+f'</p>Minimum runs · {spec["minimum_runs"]} · '+
                escape(label(spec["operations"]) if spec["operations"] else "Observe current behavior")+
                "</details>")
    return "".join(html)


def paths(report, result, label, selected=None):
    from corrective_action.visual import LABEL, TARGET, node
    rows = result["resolutions"]
    if not rows:
        return "<p>No simulation ran for this case.</p>" if report["gap"] else "<p>Original behavior retained.</p>"
    trials = report["trials"]
    if selected:
        trials = [trials[0], next(t for t in trials if t["id"] == selected)]
    roles = [k for k in LABEL if k != "Selection" and any(k in t["steps"] for t in trials)]
    if any("Bind" in t["changes"] for t in trials):
        roles[0] = "Selection"
    out = [f'<div class="scroll"><div class="flow verify" style="--cols:{len(roles)}">',
           '<small>Simulation · reused</small>', *(f'<small>{LABEL[k]}</small>' for k in roles),
           '<small>Verdict</small>']
    verdicts = {r["id"]:r for r in rows}
    for t in trials:
        row = verdicts.get(t["id"], {})
        status = row.get("status", "Recovered" if report["outcome"] == "recovered" else
                         "Correct" if t["success"] else "Failed")
        targets = {TARGET[op] for op in t["changes"]}
        out.append("<b>"+escape(label(t["changes"]))+"</b>")
        out.extend(node(k, t["steps"], report, k in targets) for k in roles)
        out.append("<b>"+escape(status)+"</b>")
    out.append("</div></div>")
    if selected:
        return "".join(out)
    if any(r.get("criteria",{}).get("Check")=="untested" for r in rows):
        out.append('<small>Copying prevented the error. The combined test gave the reviewer no mistake to catch.</small>')
    out.append("<details><summary>Trial evidence</summary>"+table(["Test","Trial","Criteria"],[
        (label(r["changes"]),r["id"],", ".join(label([k])+" — "+v for k,v in r.get("criteria",{}).items()))
        for r in rows])+"</details>")
    return "".join(out)


def cell(x):
    if x["status"] == "skipped":
        return box("Skipped")
    if x["status"] == "inconclusive":
        return box("Unknown")
    if x["status"] == "failed":
        return box("× Regression", "bad")
    source = " · new" if x["source"] == "new" else " · reused"
    if not x["after"]["success"]:
        return box("× Still wrong"+source, "bad")
    return box(("✓ Correct" if x["before"]["success"] else "✓ Fixed")+source, "good")


def grid(rows, names, label):
    configs = list(dict.fromkeys(tuple(x["changes"]) for x in rows))
    targets = list(dict.fromkeys(x["target"] for x in rows))
    cells = {(x["target"],tuple(x["changes"])):x for x in rows}
    out = ['<div class="scroll"><table class="checks matrix"><thead><tr><th>Test case</th>']
    out.extend("<th>"+escape(label(ops))+"</th>" for ops in configs)
    out.append("</tr></thead><tbody>")
    details = []
    for uid in targets:
        name = names.get(uid,uid)
        out.append("<tr><th>"+escape(name)+"</th>")
        for ops in configs:
            x = cells[uid,ops]
            out.append('<td data-check="'+escape(uid)+'">'+cell(x)+'</td>')
            trace = " → ".join(d["observed"][1] for d in x.get("diff",[])
                               if d["observed"] and d["role"] not in ("Selection","Request"))
            details.append((name,label(ops),x.get("source","—"),trace or x["reason"], x["reason"] if trace else ""))
        out.append("</tr>")
    out.append("</tbody></table></div><details><summary>Execution paths and skipped checks</summary>"+
               table(["Case","Correction","Source","Lookup → date → draft → review → reply","Result"],details)+"</details>")
    return "".join(out)


def followup(test, label, number):
    from corrective_action.visual import TARGET, LABEL, node
    op = test["operation"]
    out = [f'<h3>{number} · {escape(label([op]))} · {escape(test["status"])}</h3>',
           '<p>Repeat the error on other orders, then apply only this change.</p>']
    for a in test["attempts"]:
        if "after" not in a:
            out.append(f'<p>{escape(a["reason"])}</p>')
            continue
        roles = [k for k in LABEL if k not in ("Selection","Input")
                 and (k in a["before"] or k in a["after"])]
        if op == "Bind":
            roles[0] = "Selection"
        ref = dict(order=a["order"], expected=a["expected"], gap=None)
        out.append(f'<div class="scroll"><div class="flow verify" style="--cols:{len(roles)}">')
        out.append(f'<b>Order {escape(a["order"])}</b>')
        out.extend(f'<small>{LABEL[k]}</small>' for k in roles)
        out.append(f'<small>Due {escape(a["expected"])}</small>')
        for key,title in (("before","Original"), ("after","Corrected")):
            out.append(f"<b>{title}</b>")
            out.extend(node(k,a[key],ref,key=="after" and k==TARGET[op]) for k in roles)
            out.append("<b>"+(escape(a["status"]) if key=="after" else "")+"</b>")
        out.append("</div></div>")
    return "".join(out)


def section(data, report, names, label, brief):
    result = data["cases"][report["case"]]
    run = result["experiment"]
    plan = run["plan"]
    if (plan["next_experiment"] != brief.next_experiment or plan["solution"] != brief.recommended_solution
            or plan["cause"] != brief.cause or plan["uncertainty"] != brief.remaining_uncertainty):
        raise ValueError("Refresh the experiment for the current Layer 4 recommendation")
    investigation = result["investigation"]
    selected = investigation["selected"]
    best = next((r for r in result["resolutions"] if r["id"] == selected), None)
    out = ['<section id="verification">']
    if best:
        title = "Verified solution" if best["status"] == "Verified fix" else "Successful mitigation"
        out.append(f'<h2>04 &nbsp; {title} · Simulation only</h2>')
        out.append('<strong>'+escape(label(best["changes"]))+'</strong>')
        out.append(paths(report,result,label,selected))
    elif report["outcome"] == "successful" and not report["gap"]:
        out.append('<h2>04 &nbsp; No correction needed</h2>')
    else:
        out.append('<h2>04 &nbsp; No verified solution</h2>')
    status = ENV[plan["spec"]["environment"]]+' · '+run["status"]
    out.append('<small>'+escape(status)+'</small>')
    out.append('<details class="history"><summary>View all experiments and results</summary>')
    out.append('<h3>Original simulations from Layer 4</h3>'+paths(report,result,label))
    if result["pending"]:
        out.append(f'<small>{result["pending"]} additional proposals remain untested.</small>')
    out.append('<h3>1 · Requested experiment</h3>'+experiment(run,label))
    for i,test in enumerate(investigation["history"],2):
        out.append(followup(test,label,i))
    out.append('<small>'+escape(investigation["stop"])+'</small>')
    rows = [data["matrix"][i] for i in result["checks"]]
    counts = result["counts"]
    scope = "These corrections on other cases" if result["resolutions"] else "Corrections on this case"
    out.append(f'<h3>Regression checks · {scope}</h3>')
    out.append('<p>'+ " · ".join(f"{counts.get(s,0)} {s}" for s in
                               ("passed","failed","skipped","inconclusive"))+"</p>")
    if result["effects"].get("Existing failure remains"):
        out.append('<small>Still wrong means the original error remained. Only new errors count as regressions.</small>')
    if result["gap"]:
        out.append('<p>'+escape(result["gap"])+'</p>')
    out.append(grid(rows,names,label)+'</details>')
    summary = investigation["findings"]
    out.append('<h2>05 &nbsp; Final causal findings</h2>')
    out.append('<p><b>'+("Evidence gap" if report["gap"] else "What happened")+
               '</b> &nbsp; '+escape(summary["finding"])+'</p>')
    if report["outcome"] == "recovered" and best:
        out.append('<p><b>Recovery</b> &nbsp; Review caught the wrong date. The correction prevented it in the first draft.</p>')
    if any(r["status"]=="Successful mitigation" and r["changes"]==["Check"] for r in result["resolutions"]):
        out.append('<p><b>Safeguard</b> &nbsp; Checking the date caught the error after drafting. The first draft was still wrong.</p>')
    out.append('<p><b>Still unknown</b> &nbsp; '+escape(summary["uncertainty"])+'</p></section>')
    return "".join(out)
