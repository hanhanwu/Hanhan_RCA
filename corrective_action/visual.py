"""Render static, offline Layer 4 reports from saved evidence."""
from html import escape
import argparse
import json
import re
import subprocess
from failure_detection.llm import DeepInfra
from resolution_verification import html as verification
from .paths import HERE, MODEL_TRIALS

from .narrative import workflow, evidence, generate_brief

OUT = HERE / "reports"
LABEL = {"Selection":"Select", "Lookup":"Dispatch", "Delivery":"Tool", "Input":"Draft input",
         "Draft 1":"Draft", "Review 1":"Review", "Draft 2":"Retry", "Review 2":"Recheck", "Reply":"Answer"}
TARGET = {"Ground":"Draft 1", "Bind":"Selection", "Check":"Review 1", "Refresh":"Delivery"}


# Presentation labels for fixture operations. Keep the ledger IDs stable.
ACTIONS = {
    "Ground": ("Copy lookup date", "The agent copies the delivery date from the order lookup into the first draft."),
    "Check": ("Verify draft date", "The reviewer compares the draft with the lookup and requests a new draft if the dates differ."),
    "Bind": ("Use requested order", "The agent takes the order number directly from the customer’s message."),
    "Refresh": ("Read catalog date", "The lookup reads the delivery date directly from the catalog instead of using a saved copy."),
}


def trial_label(changes):
    if set(changes) == {"Ground", "Check"}:
        return "Copy and verify date"
    return " + ".join(ACTIONS[op][0] for op in changes) or "Original"


def original(name, report):
    nodes, reference = workflow(name)
    order = re.findall(r"order (\d+)", nodes[0]["content"], re.I)
    if len(order) == 1:
        report.setdefault("order", order[0])
    refs = reference.get("references", [])
    if reference["status"] == "available" and len(refs) == 1 and refs[0]["key"] == f"order/{report.get('order')}/expected_delivery":
        report.setdefault("expected", refs[0]["value"])
    steps = {}
    attempt = 0
    for n in nodes:
        event = n["event"]
        if n.get("requests"):
            role, value = "Selection", n["requests"][0]["arguments"]["order_id"]
        elif event == "tool.called":
            role, value = "Lookup", n["arguments"]["order_id"]
        elif event == "tool.result":
            role, value = "Delivery", n["result"].split("expected ")[1].rstrip(".")
        elif n.get("drafts"):
            attempt += 1
            if "tool_inputs" not in n:
                steps["Input"] = [n["id"], "Missing"]
            elif not n["tool_inputs"][0]["content"]:
                steps["Input"] = [n["id"], "Empty"]
            role, value = f"Draft {attempt}", n["drafts"][0].split("expected ")[1].rstrip(".")
        elif event == "retail.message_reviewed":
            role, value = f"Review {attempt}", "Accept" if n["passed"] else "Reject"
        elif event == "retail.messages_emitted":
            role, value = "Reply", n["messages"][0].split("expected ")[1].rstrip(".")
        else:
            continue
        steps[role] = [n["id"], value]
    if report["trials"]:
        control = report["trials"][0]["steps"]
        for key, pair in steps.items():
            if pair != report["original"][key] or pair[1] != control[key][1]:
                raise ValueError(f"Control mismatch {name} {key}")
    return steps


def tone(role, values, r):
    value = values[role][1]
    if role in ("Selection", "Lookup"):
        return ("good" if value == r["order"] else "bad") if r.get("order") else ""
    if role == "Input":
        return "bad" if value == "Empty" else ""
    if r["gap"]:
        if r.get("expected") and role in ("Delivery", "Reply"):
            return "good" if value == r["expected"] else "bad"
        return ""
    if role == "Delivery" and values["Lookup"][1] != r["order"]:
        return ""
    if role.startswith("Review"):
        if values["Delivery"][1] != r["expected"] or values["Lookup"][1] != r["order"]:
            return ""
        match = values["Draft "+role[-1]][1] == values["Delivery"][1]
        return "good" if match == (value == "Accept") else "bad"
    if role.startswith("Draft") and value == values["Delivery"][1] != r["expected"]:
        return ""
    return "good" if value == r["expected"] else "bad"


def node(role, steps, r, intervention=False):
    if role not in steps:
        return '<span class="skip">—</span>'
    ref, text = steps[role]
    color = tone(role, steps, r)
    mark = {"good":"✓ ", "bad":"× ", "":""}[color]
    return (f'<span class="node {color} {"change" if intervention else ""}" '
            f'title="{LABEL[role]} · {escape(ref)}">{mark}{escape(text)}</span>')


def diagram(r, before):
    runs = r["trials"][1:]
    roles = [k for k in LABEL if k in before or any(k in t["steps"] for t in runs)]
    explanations = "".join(
        f"<div><b>{ACTIONS[op][0]}</b> — {ACTIONS[op][1]}</div>"
        for op in dict.fromkeys(c for t in runs for c in t["changes"])
    )
    rows = [explanations, '<div class="scroll"><div class="flow" style="--cols:'+str(len(roles))+'">',
            '<small>What we tested</small>', *(f'<small>{LABEL[k]}</small>' for k in roles)]
    for t in [None, *runs]:
        changes = t["changes"] if t else []
        steps = t["steps"] if t else before
        if t and t.get("error"):
            raise ValueError("Invalid trial "+t["id"])
        rows.append('<b>'+trial_label(changes)+'</b>')
        rows.extend(node(k, steps, r, any(TARGET[c] == k for c in changes)) for k in roles)
    return "".join(rows)+'</div></div>'


def hypotheses(r, before, captions):
    conclusions = {c["id"]: c for c in r["conclusions"]}
    if len(captions) != len(conclusions):
        raise ValueError("Hypothesis count changed")
    if not captions:
        return '<p>No hypotheses or interventions. The control reproduced the original path.</p>'
    rows = []
    decisions = r["investigations"]
    if decisions.keys() != conclusions.keys():
        raise ValueError("Investigation coverage mismatch")
    for row in sorted(captions, key=lambda item: item.id):
        hid = row.id
        caption = escape(row.label)
        decision = decisions[hid]
        c = conclusions[hid]
        tested = [t for t in r["trials"] if len(t["changes"]) == 1 and
                  hid in r["proposals"][t["changes"][0]]["hypotheses"]]
        if [t["id"] for t in tested] != decision["trials"] or bool(tested) != (decision["decision"] == "Tested"):
            raise ValueError("Investigation and trial mismatch")
        for t in tested or [None]:
            status = c["status"].replace("Supported at component level", "Component supported")
            role = TARGET[t["changes"][0]] if t else row.focus
            old = node(role, before, r)
            if t:
                op = t["changes"][0]
                links = r["proposals"][op]["hypotheses"]
                action = ACTIONS[op][0]
                if len(links) > 1:
                    ids = " and ".join(escape(h.upper()) for h in links)
                    action += f" · One test for {ids}"
                new = node(role, t["steps"], r, True)
                if t["first_change"] is None:
                    action += " · Same result as the original"
                detail = f"<small><b>Tested</b> · {action}</small>"
            else:
                new = '<span class="node">No trial</span>'
                detail = f'<small><b>{escape(decision["decision"])}</b> · {escape(decision["reason"])}</small>'
            rows.append(f'''<div class="hyp" title="{escape(c["hypothesis"])}">
            <div><b>{escape(hid.upper())} &nbsp; {caption}</b>{detail}</div>
            <div class="pair"><small>{LABEL[role]}</small>{old} → {new}</div>
            <small>{status}</small></div>''')
    return "".join(rows)


def page(title, body):
    css = (HERE/"visual.css").read_text()
    return f'''<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>{escape(title)}</title>
<style>{css}</style><body><main>{body}</main></body></html>'''


def render(name, r, before, brief, verified):
    heading, observation, question, cause = map(escape, (
        brief.heading, brief.observation, brief.question, brief.cause))
    captions = brief.captions
    title = name.replace("_"," ").capitalize()
    scope = "Original evidence only · No trials" if r["gap"] else "Deterministic fixture · No live agent replay"
    outline = '<span class="outline">Step where we applied the change</span>' if r["trials"][1:] else ""
    return page(title, f'''<nav><a href="index.html">← All cases</a><span>{scope}</span></nav>
    <header>Layers 4–5 &nbsp; / &nbsp; {title} &nbsp; · &nbsp; {r["outcome"]}</header><h1>{heading}</h1>
    <h2>01 &nbsp; Hypotheses and experiments</h2>
    <div class="legend"><span class="good">✓ Correct</span><span class="bad">× Incorrect</span>
    {outline}<span>Gray · unverified</span><span>— No step</span></div>
    <div class="actions">{diagram(r,before)}</div>
    <p class="hint">The last column shows what the evidence supports.</p>
    {hypotheses(r,before,captions)}
    <h2>02 &nbsp; What happened?</h2><p>{observation}</p>
    <h2>03 &nbsp; {question}</h2><p>{cause}</p>
    <aside><dl>
    <dt>Recommended solution</dt><dd>{escape(brief.recommended_solution)}</dd>
    <dt>Remaining uncertainty</dt><dd>{escape(brief.remaining_uncertainty)}</dd>
    <dt>Next experiment</dt><dd>{escape(brief.next_experiment)}</dd>
    </dl></aside>
    {verified}
    <footer><a href="{name}.png">PNG preview</a> · <a href="../MODEL_RESULTS.md#{name.replace('_','-')}">Full report</a> ·
    <a href="../../root_cause_inference/demo/{name}.json">Original evidence</a> · <a href="../README.md#local-run-data">Local run data</a></footer>''')


def build(client=None):
    reports = json.loads(MODEL_TRIALS.read_text())
    ledger = verification.load()
    names = {r["case"]: k.replace("_"," ").capitalize() for k,r in reports.items()}
    briefs = {}
    for name, report in reports.items():
        before = original(name, report)
        data = evidence(report, before, *workflow(name))
        brief = generate_brief(client, report, data)
        briefs[name] = brief
        verified = verification.section(ledger, report, names, trial_label, brief)
        yield name, render(name, report, before, brief, verified)
    links = "".join(f'<a class="case" href="{k}.html"><b>{k.replace("_"," ").capitalize()}</b>'
                    f'<span>{escape(v.heading)}</span><small>{len(v.captions)} hypotheses →</small></a>'
                    for k,v in briefs.items())
    yield "index", page("Retail investigations", f"""<header>Layers 4–5 &nbsp; / &nbsp; Retail investigations</header>
    <h1>What changed after correction?</h1><p>Choose a case to compare paths.</p>{links}""")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", help="Request missing reports from DeepInfra")
    parser.add_argument("--previews", action="store_true", help="Render PNGs with local Chrome")
    args = parser.parse_args()
    pages = dict(build(DeepInfra() if args.live else None))
    OUT.mkdir(exist_ok=True)
    for name, html in pages.items():
        (OUT/f"{name}.html").write_text(html)
    if args.previews:
        subprocess.run(["node", str(HERE / "previews.mjs")], check=True)
