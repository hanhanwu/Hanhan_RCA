"""Model 2. Rank observed inconsistencies before loading any evaluation data."""
import argparse
import re
from collections import defaultdict
from pathlib import Path

from . import localization_report, localize, metrics, runs
from .detection import run
from .detection.checks import DAY

METHOD = "model2_trace_comparison"
ORDER = re.compile(r"\border\s*#?(\d+)\b", re.I)
REVISION = re.compile(r"record revision (\d+)", re.I)


def unique(pattern, text):
    values = set(pattern.findall(text.lower()))
    return next(iter(values)) if len(values) == 1 else None


def signature(trace):
    """Conservative matching within a caller-selected compatible application version."""
    return (tuple(q.casefold().strip() for q in trace["requests"]),
            [(e["stage"], e["value"]) for e in trace["events"].values()
             if e["stage"] in ("Open orders", "Memory storage")])


def has_input(rows, turn, cid):
    return any(e["stage"] == "Model input" and e["path"].split(".")[0] == turn
               and any(m.get("tool_call_id") == cid for m in e["value"]["tool_messages"])
               for e in rows.values())


def history_evidence(events, peers):
    """Align by turn, tool name and occurrence, ignoring generated call identifiers."""
    def operations(rows):
        seen = defaultdict(int)
        for eid, e in rows.items():
            if e["stage"] != "Tool request":
                continue
            v = e["value"]
            key = (e["path"].split(".")[0], v["tool_name"])
            seen[key] += 1
            yield (*key, seen[key]), (eid, v)

    references = [dict(operations(p["events"])) for p in peers]
    for key, (eid, request) in operations(events):
        if not references or not all(key in r for r in references):
            continue
        args = [r[key][1]["arguments"] for r in references]
        if all(a == args[0] for a in args) and request["arguments"] != args[0]:
            yield eid, f"Arguments differ from {len(args)} matched successful lookup(s)."
        if not has_input(events, key[0], request["tool_call_id"]) and all(
                has_input(p["events"], key[0], ref[key][1]["tool_call_id"])
                for p, ref in zip(peers, references)):
            result = next((i for i, e in events.items() if e["stage"] == "Tool result"
                           and e["path"].split(".")[0] == key[0]
                           and e["value"].get("tool_call_id") == request["tool_call_id"]), None)
            if result:
                yield result, f"No recorded handoff to model input after this result, unlike {len(peers)} matched lookup(s)."


def rank(trace, history=()):
    events = trace["events"]
    key = signature(trace)
    peers = [p for p in history if signature(p) == key]
    deviations = dict(history_evidence(events, peers))
    by_turn = defaultdict(list)
    for eid, event in events.items():
        by_turn[int(event["path"].split("]")[0][6:])].append(eid)
    commits = {}
    previous = None
    candidates = {}

    for index, ids in by_turn.items():
        task = trace["requests"][index]
        target = unique(ORDER, task)
        if ORDER.search(task):
            previous = (target, ids[0]) if target else None
        follow = not ORDER.search(task) and not target and previous and re.search(r"\b(that|this|same) order\b", task, re.I)
        if follow:
            target = previous[0]
        groups = defaultdict(list)
        for eid in ids:
            groups[events[eid]["stage"]].append(eid)

        def value(eid):
            return events[eid]["value"]

        def add(eid, reason, refs=(), strength=1., origin=1., affected=()):
            if eid in deviations and deviations[eid] != reason:
                strength = min(1., strength + .1)
                reason += " " + deviations[eid]
            downstream = [i for i in ids[ids.index(eid)+1:]
                          if events[i]["stage"] in ("Model input", "Draft", "Review", "Reply")]
            impact = len(set(affected).intersection(downstream)) / max(1, len(downstream))
            score = round(.4 * strength + .35 * origin + .25 * impact, 6)
            if eid not in candidates or candidates[eid]["score"] < score:
                candidates[eid] = dict(location=eid, reason=reason, score=score,
                    evidence=list(dict.fromkeys([eid, *refs, *affected])),
                    factors=dict(evidence=strength, origin=origin, impact=impact))

        draft = groups["Draft"][-1] if groups["Draft"] else None
        text = value(draft) if draft else ""
        reviews = [i for i in groups["Review"] if draft and ids.index(i) > ids.index(draft)]
        replies = [i for i in groups["Reply"] if text in value(i)["messages"]]
        accepted = [i for i in reviews if value(i)["passed"]]
        tail = accepted + replies

        def propagation(reason, refs):
            if not draft or (reviews and not accepted):
                return []
            add(draft, reason, refs, .9, .5, tail)
            if accepted:
                add(accepted[-1], "Review accepted the inconsistent draft.", [draft, *refs], .7, .3, replies)
            return [draft, *tail]

        for eid in groups["Policy retrieval"]:
            policy = value(eid)
            dates = [c["effective_date"] for c in policy.get("candidates", [])
                     if c.get("effective_date") and c["effective_date"] <= policy.get("as_of", "")]
            for doc in policy.get("documents", []):
                date = doc.get("effective_date")
                if dates and date and date < max(dates):
                    inputs = [i for i in groups["Model input"] if doc["source"] in str(value(i))]
                    add(eid, f"Selected policy dated {date} despite an applicable version dated {max(dates)}.",
                        affected=inputs)
                    for i in inputs:
                        add(i, "The model received the older policy.", [eid], .9, .5)

        for eid in ids:
            stage = events[eid]["stage"]
            v = value(eid)
            if stage == "Memory write" and v.get("commit_status") == "acknowledged":
                commits[v["scope"], v["key"]] = eid
            if stage != "Exposed memory":
                continue
            same = [i for i in ids if events[i]["path"] == events[eid]["path"]]
            commit = commits.get((v["scope"], v["key"]))
            chain = ([commit] if commit else []) + same
            for a, b in zip(chain, chain[1:]):
                if any(value(a).get(k) != value(b).get(k) for k in ("version", "value")):
                    reason = f"{events[b]['stage']} differs from {events[a]['stage'].lower()} for {v['key']}."
                    impact = []
                    if v.get("value") and str(v["value"]).casefold() in text.casefold():
                        impact = propagation("Draft repeats inconsistent memory.", [a, b])
                    add(b, reason, [a], affected=impact)
                    break

        orders = {unique(ORDER, s): (eid, s) for eid in groups["Open orders"] for s in value(eid)["value"]}
        results = {value(i)["tool_call_id"]: i for i in ids if events[i]["stage"] in ("Tool result","Tool error")}
        for request in groups["Tool request"]:
            call = value(request)
            cid = call["tool_call_id"]
            order = str(call["arguments"].get("order_id", ""))
            result = results.get(cid)
            if target and order and order != target:
                refs = [ids[0]] + ([previous[1]] if follow else [])
                impact = []
                if result and value(result).get("result"):
                    day = unique(DAY, str(value(result)["result"]))
                    if order == unique(ORDER, text) or (day and day == unique(DAY, text)):
                        impact = propagation(f"Draft uses evidence from order {order} instead of {target}.",
                                             [request, result])
                add(request, f"Request refers to order {target}, but the lookup targets {order}.",
                    refs, .9 if follow else 1., affected=impact)
            elif request in deviations:
                add(request, deviations[request], strength=.55, origin=.7)
            if not result:
                add(request, "No matching result or error followed the request.")
                continue
            if result in deviations:
                add(result, deviations[result], [request], .55, .7)
            outcome = value(result)
            if events[result]["stage"] == "Tool error" or outcome.get("is_error") or not outcome.get("result"):
                add(result, outcome.get("error_details") or "Tool failed or returned no data.", [request],
                    affected=[draft, *tail] if draft and re.search(r"timed out|timeout", text, re.I) else [])
                continue
            payload = str(outcome["result"])
            day = unique(DAY, payload)
            returned = unique(ORDER, payload)
            if order and returned and order != returned:
                add(result, f"Lookup requested {order} but returned {returned}.", [request])
            if order in orders:
                source, record = orders[order]
                old, new = unique(REVISION, payload), unique(REVISION, record)
                if old and new and int(old) < int(new):
                    impact = propagation("Draft repeats the older delivery estimate.", [source, result]) if (
                        day and day == unique(DAY, text) and day != unique(DAY, record)) else []
                    add(result, f"Tool returned revision {old}. Open orders has revision {new} for order {order}.",
                        [source, request], affected=impact)
            messages = [(i, m.get("content") or "") for i in groups["Model input"]
                        if ids.index(i) > ids.index(result) for m in value(i)["tool_messages"]
                        if m.get("tool_call_id") == cid]
            if messages:
                model_input, content = messages[-1]
                if not content.strip() or (day and unique(DAY, content) and unique(DAY, content) != day):
                    impact = propagation("Draft omits or changes the recorded estimate.", [result, model_input]) if (
                        day and unique(DAY, text) != day) else []
                    add(model_input, "Model input lost or changed the matching tool payload.", [result], affected=impact)
                    continue
            if day and unique(DAY, text) and day != unique(DAY, text) and (accepted or not reviews):
                add(draft, f"Draft says {unique(DAY, text)} but the tool returned {day}.", [result], affected=tail)
                if accepted:
                    add(accepted[-1], "Review accepted the contradictory estimate.", [result, draft], .7, .3, replies)

    ranked = sorted(candidates.values(), key=lambda c: (-c["score"], int(c["location"][1:])))
    return [dict(rank=i, **item) for i, item in enumerate(ranked[:3], 1)]


def benchmark(root, successes=(), reuse_first_attempts=False):
    source = root / runs.CAPTURE
    records = run.load(source)
    history = []
    for path in successes:
        if path.resolve().is_relative_to(root.resolve()):
            raise ValueError("Use only independent historical successes outside the benchmark run")
        history.append(localize.observations(runs.read(path)["turns"]))
    out = root / runs.LOCALIZATION / METHOD
    out.mkdir(parents=True)
    label = "Model 2 · Trace comparison · " + (
        f"{len(history)} historical traces available" if history else "Current execution only")
    meta = dict(model=METHOD, label=label, source_run=root.name, executions=list(records),
                reuse_first_attempts=reuse_first_attempts, complete=False)
    runs.write(out / "manifest.json", meta)
    cases = {}
    for name, turns in records.items():
        with metrics.measure(out, name, "localize"):
            trace = localize.observations(turns)
            cases[name] = dict(**trace, suspects=rank(trace, history))
    # Labels and detector findings are downstream inputs for reporting and correction only.
    truth = runs.read(source / "ground_truth.json")
    for name, data in cases.items():
        expected = truth[name]["turns"][-1]["expected_reply"]
        findings = []
        for method, field in (("deterministic", "checks"), ("lm_judge", "judgments")):
            path = root / runs.DETECTION / method / f"{name}.json"
            if path.exists():
                record = runs.read(path)
                if record["execution_id"] != name:
                    raise ValueError("Mismatched detector record")
                findings.extend(dict(method=method, turn=t["turn_id"], **item)
                                for t in record["turns"] for item in t[field]
                                if item["status"] in ("fail", "unverifiable"))
        runs.write(out / f"{name}.json", dict(**data, expected=expected, findings=findings,
                                             failed=data["actual"] != expected))
    runs.write(out / "manifest.json", dict(meta, complete=True))
    metrics.record(out, None)
    (out / "report.html").write_text(localization_report.build(out))
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--success", action="append", type=Path, default=[],
                        help="Independent verified successful execution JSON from a compatible version. Repeatable.")
    parser.add_argument("--reuse-first-attempts", action="store_true",
                        help="Score matching first choices with frozen Model 1 outcomes after ranking.")
    args = parser.parse_args()
    print(benchmark(args.root.resolve(), args.success, args.reuse_first_attempts))
