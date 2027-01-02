"""Observable anomalies shared by Step 3 localizers. No outcome labels."""
import argparse
import hashlib
import json
import re
from collections import defaultdict
from pathlib import Path

from . import jsonl, localize, runs
from .detection import run
from .detection.checks import DAY

VERSION = "1.1"
FOLDER = "shared_anomalies"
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


def extract(trace, history=()):
    events = trace["events"]
    key = signature(trace)
    peers = [p for p in history if signature(p) == key]
    deviations = dict(history_evidence(events, peers))
    by_turn = defaultdict(list)
    for eid, event in events.items():
        by_turn[int(event["path"].split("]")[0][6:])].append(eid)
    commits = {}
    previous = None
    rows = []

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

        def add(eid, feature, reason, refs=(), strength=1., origin=1., affected=(), rejected=False):
            if eid in deviations and deviations[eid] != reason:
                strength = min(1., strength + .1)
                reason += " " + deviations[eid]
            downstream = [i for i in ids[ids.index(eid)+1:]
                          if events[i]["stage"] in ("Model input", "Draft", "Review", "Reply")]
            impact = len(set(affected).intersection(downstream)) / max(1, len(downstream))
            rows.append(dict(event_id=eid, stage=events[eid]["stage"], feature=feature,
                             reason=reason, evidence=list(dict.fromkeys([eid, *refs, *affected])),
                             rejected=rejected,
                             factors=dict(evidence=strength, origin=origin, impact=impact)))

        draft = groups["Draft"][-1] if groups["Draft"] else None
        text = value(draft) if draft else ""
        reviews = [i for i in groups["Review"] if draft and ids.index(i) > ids.index(draft)]
        replies = [i for i in groups["Reply"] if text in value(i)["messages"]]
        accepted = [i for i in reviews if value(i)["passed"]]
        tail = accepted + replies

        def propagation(reason, refs):
            if not draft or (reviews and not accepted):
                return []
            add(draft, "draft_repeated_upstream_error", reason, refs, .9, .5, tail)
            if accepted:
                add(accepted[-1], "review_accepted_contradiction", "Review accepted the inconsistent draft.", [draft, *refs], .7, .3, replies)
            return [draft, *tail]

        for eid in groups["Policy retrieval"]:
            policy = value(eid)
            dates = [c["effective_date"] for c in policy.get("candidates", [])
                     if c.get("effective_date") and c["effective_date"] <= policy.get("as_of", "")]
            for doc in policy.get("documents", []):
                date = doc.get("effective_date")
                if dates and date and date < max(dates):
                    inputs = [i for i in groups["Model input"] if doc["source"] in str(value(i))]
                    add(eid, "policy_version_outdated", f"Selected policy dated {date} despite an applicable version dated {max(dates)}.",
                        affected=inputs)
                    for i in inputs:
                        add(i, "policy_input_outdated", "The model received the older policy.", [eid], .9, .5)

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
                    for field in ("version", "value"):
                        if value(a).get(field) != value(b).get(field):
                            add(b, f"memory_{field}_mismatch", reason, [a], affected=impact)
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
                add(request, "order_argument_mismatch", f"Request refers to order {target}, but the lookup targets {order}.",
                    refs, .9 if follow else 1., affected=impact)
            elif request in deviations:
                add(request, "historical_argument_mismatch", deviations[request], strength=.55, origin=.7)
            if not result:
                add(request, "tool_result_missing", "No matching result or error followed the request.")
                continue
            if result in deviations:
                add(result, "historical_handoff_missing", deviations[result], [request], .55, .7)
            outcome = value(result)
            if events[result]["stage"] == "Tool error" or outcome.get("is_error") or not outcome.get("result"):
                add(result, "tool_error", outcome.get("error_details") or "Tool failed or returned no data.", [request],
                    affected=[draft, *tail] if draft and re.search(r"timed out|timeout", text, re.I) else [])
                continue
            payload = str(outcome["result"])
            day = unique(DAY, payload)
            # Keep rejected contradictions even when the final draft was corrected.
            for earlier in groups["Draft"]:
                if not day or ids.index(earlier) <= ids.index(result):
                    continue
                review = next((i for i in ids[ids.index(earlier)+1:]
                               if events[i]["stage"] in ("Review", "Draft")), None)
                estimate = unique(DAY, value(earlier))
                if (review in groups["Review"] and not value(review)["passed"]
                        and estimate and estimate != day):
                    add(earlier, "draft_contradiction",
                        f"Draft says {estimate} but the tool returned {day}.",
                        [result, review], rejected=True)
            returned = unique(ORDER, payload)
            if order and returned and order != returned:
                add(result, "result_order_mismatch", f"Lookup requested {order} but returned {returned}.", [request])
            if order in orders:
                source, record = orders[order]
                old, new = unique(REVISION, payload), unique(REVISION, record)
                if old and new and int(old) < int(new):
                    impact = propagation("Draft repeats the older delivery estimate.", [source, result]) if (
                        day and day == unique(DAY, text) and day != unique(DAY, record)) else []
                    add(result, "record_revision_outdated", f"Tool returned revision {old}. Open orders has revision {new} for order {order}.",
                        [source, request], affected=impact)
            messages = [(i, m.get("content") or "") for i in groups["Model input"]
                        if ids.index(i) > ids.index(result) for m in value(i)["tool_messages"]
                        if m.get("tool_call_id") == cid]
            if messages:
                model_input, content = messages[-1]
                if not content.strip() or (day and unique(DAY, content) and unique(DAY, content) != day):
                    impact = propagation("Draft omits or changes the recorded estimate.", [result, model_input]) if (
                        day and unique(DAY, text) != day) else []
                    feature = "tool_payload_missing" if not content.strip() else "tool_payload_changed"
                    add(model_input, feature, "Model input lost or changed the matching tool payload.", [result], affected=impact)
                    continue
            if day and unique(DAY, text) and day != unique(DAY, text) and (accepted or not reviews):
                add(draft, "draft_contradiction", f"Draft says {unique(DAY, text)} but the tool returned {day}.", [result], affected=tail)
                if accepted:
                    add(accepted[-1], "review_accepted_contradiction", "Review accepted the contradictory estimate.", [result, draft], .7, .3, replies)

    return sorted(rows, key=lambda row: int(row["event_id"][1:]))


def record_for(name, trace, previous=None):
    source = json.dumps([trace["requests"], trace["events"]]).encode()
    key = dict(execution_id=name, extractor_version=VERSION,
               source_sha256=hashlib.sha256(source).hexdigest())
    if previous and all(previous.get(k) == v for k, v in key.items()):
        return previous
    return dict(**key, anomalies=extract(trace))


class Cache:
    """Keep one run in memory and commit changed records together."""
    def __init__(self, root):
        self.out = root / runs.LOCALIZATION / FOLDER
        self.path = self.out / "anomalies.jsonl"
        self.previous = {}
        self.records = {}
        if self.path.exists():
            for record in jsonl.read(self.path):
                name = record["execution_id"]
                if name in self.previous:
                    raise ValueError(f"Duplicate anomaly record {name}")
                self.previous[name] = record

    def get(self, name, trace):
        record = record_for(name, trace, self.previous.get(name))
        self.records[name] = record
        return record["anomalies"]

    def save(self):
        self.out.mkdir(parents=True, exist_ok=True)
        if not self.path.exists() or self.previous != self.records:
            jsonl.write(self.path, self.records.values)
        counts = {name: len(r["anomalies"]) for name, r in self.records.items()}
        manifest = dict(extractor_version=VERSION, executions=counts, total=sum(counts.values()))
        path = self.out / "manifest.json"
        if not path.exists() or runs.read(path) != manifest:
            runs.write(path, manifest)
        return self.out


def build(root):
    cache = Cache(root)
    for name, turns in run.load(root / runs.CAPTURE).items():
        cache.get(name, localize.observations(turns))
    return cache.save()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    print(build(parser.parse_args().root.resolve()))
