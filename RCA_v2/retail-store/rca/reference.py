"""Collect independent local reference executions in restartable batches."""
import argparse
import os
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx

from tests.reference_scenarios import cases, settings
from tests.step4_rca import capture_server, send_turn, turn_spans
from . import anomalies, jsonl, localize, runs
from .collector import collect
from .evidence import check_evidence

BASE = runs.OUTPUT.parent / "reference_data"


def capture(root, i):
    os.environ["OTEL_BSP_SCHEDULE_DELAY"] = "100"
    # Bound session count and log size per engine. Memory cases write their own state.
    for chunk in (range(10), range(10, 17), range(17, 20)):
        pending = [j for j in chunk if not (root / "executions" / f"ref_{i:02}_{j:02}.json").exists()]
        if pending:
            try:
                capture_chunk(root, i, pending)
            except httpx.HTTPError as error:
                raise RuntimeError(f"Reference batch {i}: {error}") from error


def capture_chunk(root, i, pending):
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        mode = work / "scenario"
        mode.write_text("baseline")
        runs.write(mode.with_suffix(".batch"), settings(i))
        with capture_server(work, work, fixture_mode=mode) as (client, log):
            for j, case in enumerate(cases(i)):
                name = f"ref_{i:02}_{j:02}"
                path = root / "executions" / f"{name}.json"
                if j not in pending:
                    continue
                turns = []
                session = None
                for action, prompt, reset in case.turns:
                    mode.write_text(action)
                    session, events = send_turn(client, prompt, expected_status=None,
                                                session_id=None if reset else session)
                    spans = turn_spans(log, session, prompt=prompt)
                    ref = dict(turn_id=len(turns)+1, trace_id=spans[0]["context"]["trace_id"],
                               raw_trace=f"traces/{name}_{len(turns)+1}.json")
                    runs.write(root / ref["raw_trace"], spans)
                    turns.append(asdict(collect(prompt, session, events, spans, ref)))
                check_evidence(turns)
                trace = localize.observations(turns)
                print(name, case.family, trace["actual"], flush=True)
                if (trace["actual"] == case.expected) != (not case.origin or case.recovery):
                    raise ValueError(f"Unexpected outcome {name}")
                runs.write(path, dict(execution_id=name, turns=turns))


def generate(root, batches, workers):
    for folder in ("executions", "traces", "anomalies"):
        (root / folder).mkdir(parents=True, exist_ok=True)
    pending = []
    for i in batches:
        if not all((root / "executions" / f"ref_{i:02}_{j:02}.json").exists()
                   for j, _ in enumerate(cases(i))):
            pending.append(i)
    if pending:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            list(pool.map(capture, [root] * len(pending), pending))


def origins(case, trace, batch):
    """Match fixture interventions to captured events independently of the extractor."""
    if not case.origin:
        return []
    index = len(case.turns) - 1 - int(case.recovery and case.family != "draft")
    events = [(eid, row["stage"], row["value"]) for eid, row in trace["events"].items()
              if row["path"].startswith(f"turns[{index}].")]
    other = batch["days"][1]

    def match(stage, predicate):
        ids = [eid for eid, kind, value in events if kind == stage and predicate(value)]
        if len(ids) != 1:
            raise ValueError(f"Expected one {stage} intervention in {case.family}, got {ids}")
        return ids[0]

    def dropped(value):
        calls = {v["tool_call_id"] for _, stage, v in events if stage == "Tool result" and v["result"]}
        return any(m["tool_call_id"] in calls and m["content"] == "" for m in value["tool_messages"])

    predicates = {
        "Policy retrieval": lambda v: v["documents"][0]["source"] == "shipping_v1.md",
        "Tool request": lambda v: v["arguments"]["order_id"] == batch["orders"][1],
        "Tool result": lambda v: f"expected {other}. Record revision 1." in v["result"],
        "Tool error": lambda v: v["timed_out"] and v["error_type"] == "TimeoutError",
        "Draft": lambda v: v == f"Your order is expected {other}.",
        "Exposed memory": lambda v: v["value"] == "email",
        "Memory retrieval": lambda v: v["value"] == "email",
        "Model input": dropped,
    }
    if case.family == "memory":
        match("Memory storage", lambda v: v["value"] == "sms")
    locations = [match(case.origin, predicates[case.origin])]
    if case.family == "revision_payload":
        locations.append(match("Model input", dropped))
    return locations


def consolidate(root, names, turn_count):
    """Pack checkpoints without changing execution contents or trace lookup keys."""
    files = []
    traces = []
    for name in names:
        record = runs.read(root / "executions" / f"{name}.json")
        for k, turn in enumerate(record["turns"], 1):
            key = f"traces/{name}_{k}.json"
            if turn["raw_trace"] != key or turn["turn_id"] != k:
                raise ValueError(f"Unexpected trace key in {name}")
            traces.append(dict(execution_id=name, turn_id=k, trace_id=turn["trace_id"], raw_trace=key))
    if len(traces) != turn_count:
        raise ValueError("Trace count mismatch")

    def trace_rows():
        for info in traces:
            yield dict(**info, spans=runs.read(root / info["raw_trace"]))

    def records(folder):
        for name in names:
            record = runs.read(root / folder / f"{name}.json")
            if record["execution_id"] != name:
                raise ValueError(f"Mismatched {folder} row for {name}")
            yield record

    for folder in ("executions", "anomalies"):
        jsonl.write(root / f"{folder}.jsonl", lambda: records(folder))
        files.extend(root / folder / f"{name}.json" for name in names)
    jsonl.write(root / "traces.jsonl", trace_rows)
    files.extend(root / info["raw_trace"] for info in traces)
    return files


def cleanup(files):
    for path in files:
        path.unlink()
    for folder in {path.parent for path in files}:
        if not any(folder.iterdir()):
            folder.rmdir()


def finalize(root):
    outcomes, labels, groups = {}, {}, {}
    mechanisms = Counter()
    coverage = defaultdict(Counter)
    totals = Counter()
    seen = set()
    observations = 0
    for i in range(15):
        for j, case in enumerate(cases(i)):
            name = f"ref_{i:02}_{j:02}"
            record = runs.read(root / "executions" / f"{name}.json")
            turns = record["turns"]
            check_evidence(record)
            if record["execution_id"] != name or [t["task"] for t in turns] != [t[1] for t in case.turns]:
                raise ValueError(f"Reference mismatch for {name}")
            for k, turn in enumerate(turns, 1):
                tid = turn["trace_id"]
                if tid in seen or turn["raw_trace"] != f"traces/{name}_{k}.json":
                    raise ValueError(f"Duplicate or invalid trace in {name}")
                spans = runs.read(root / turn["raw_trace"])
                if not spans or any(s["context"]["trace_id"] != tid for s in spans):
                    raise ValueError(f"Missing or mismatched spans for {name}")
                seen.add(tid)
            trace = localize.observations(turns)
            failed = trace["actual"] != case.expected
            if not trace["actual"] or failed != bool(case.origin and not case.recovery):
                raise ValueError(f"Unexpected final answer for {name}")
            labels[name] = origins(case, trace, settings(i))
            outcome = "failed" if failed else "recovered" if labels[name] else "healthy"
            outcome_row = dict(outcome=outcome, expected_reply=case.expected)
            if case.recovery:
                if case.family == "draft":
                    if not any(e["stage"] == "Review" and not e["value"]["passed"]
                               for e in trace["events"].values()):
                        raise ValueError(f"Missing rejected draft for {name}")
                    mechanism = "review"
                else:
                    previous = turns[-2]["final_response"]
                    if not previous or previous == [case.expected]:
                        raise ValueError(f"Missing earlier failure for {name}")
                    mechanism = "follow_up"
                outcome_row["recovery"] = mechanism
                mechanisms[mechanism] += 1
            outcomes[name] = outcome_row
            totals[outcome] += 1
            # Both ingredients of a combined fault must stay in the same fold.
            groups[name] = ("revision_payload" if case.family in ("revision", "payload")
                            else "healthy_order" if case.family.startswith("healthy_") else case.family)
            entry = anomalies.record_for(name, trace)
            runs.write(root / "anomalies" / f"{name}.json", entry)
            rows = entry["anomalies"]
            observations += len(rows)
            for feature in {row["feature"] for row in rows}:
                coverage[feature][outcome] += 1
    if totals != {"healthy": 75, "failed": 150, "recovered": 75}:
        raise ValueError(f"Unexpected reference population {totals}")
    runs.write(root / "outcomes.json", outcomes)
    runs.write(root / "fault_origins.json", labels)
    runs.write(root / "groups.json", groups)
    runs.write(root / "coverage.json", dict(sorted(coverage.items())))
    files = consolidate(root, outcomes, len(seen))
    runs.write(root / "manifest.json", dict(complete=True, source="local_fixture", storage="jsonl",
               extractor_version=anomalies.VERSION, executions=len(outcomes), turns=len(seen),
               observations=observations, outcomes=totals, recoveries=mechanisms,
               batches=[settings(i) for i in range(15)]))
    cleanup(files)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", default="v1")
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--batches", type=int, nargs="+", choices=range(15), default=range(15))
    args = parser.parse_args()
    if args.workers < 1:
        parser.error("Use at least one worker")
    if not args.version.isidentifier():
        parser.error("Use a simple dataset name")
    root = BASE / args.version
    if (root / "manifest.json").exists():
        parser.error("Frozen reference dataset. Select a new version.")
    generate(root, sorted(set(args.batches)), args.workers)
    if set(args.batches) == set(range(15)):
        finalize(root)
