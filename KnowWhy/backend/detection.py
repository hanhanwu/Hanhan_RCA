"""Parallel live capture using the retail fixture and the original judge contracts."""

import os
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, as_completed
from dataclasses import asdict
from multiprocessing import get_context
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
from time import perf_counter

from rca import metrics, runs
from rca.detection import judge
from rca.detection.checks import detect
from rca.evidence import check_evidence
from rca.run import (
    SCENARIOS,
    Execution,
    append_trace,
    build_references,
    capture_server,
    collect,
    send_turn,
    turn_spans,
    verify_turn,
)


def verify_response(observed, name):
    # A deployed correction can change the draft, tool inputs and final reply.
    # Check trace consistency independently of whether the answer is correct.
    emitted = []
    approved = []
    for event in observed.timeline:
        if event["name"] == "retail.messages_emitted":
            emitted.extend(event["attributes"]["messages"])
        elif event["name"] == "retail.message_reviewed":
            review = event["attributes"]
            if review["passed"] is True:
                approved.append(review["draft"])
    if len(observed.final_response) != 1 or emitted != observed.final_response or approved != emitted:
        raise ValueError(f"Inconsistent response trace in {name}")


def capture_one(output, number):
    # capture_server patches process-wide environment variables. Never share it
    # between threads. All turns of a conversation stay in one fixture.
    case = SCENARIOS[number - 1]
    name = f"execution_{number:02}"
    verified = []
    record = Execution(name, [])
    bundle = {"execution_id": name, "turns": []}
    with metrics.measure(output, name, "capture"), TemporaryDirectory() as directory:
        work = Path(directory)
        mode = work / "scenario"
        mode.write_text(case.name)
        deployed = (output.parent / "baseline-programs.json").exists()
        audit = mode.with_suffix(".observations")
        if deployed:
            audit.touch()
        try:
            with capture_server(work, work, fixture_mode=mode) as (client, log):
                session = None
                for index, turn in enumerate(case.turns):
                    previous = session
                    session, events = send_turn(
                        client,
                        turn.prompt,
                        expected_status=None,
                        session_id=None if turn.new_session else session,
                    )
                    spans = turn_spans(log, session, prompt=turn.prompt)
                    reference = append_trace(output, bundle, session, spans)
                    observed = collect(turn.prompt, session, events, spans, reference)
                    check_evidence(asdict(observed))
                    metrics.fixture(observed.resource_usage)
                    if turn.new_session and previous == session:
                        raise ValueError(f"Session mismatch in {name}")
                    if deployed:
                        verify_response(observed, name)
                    else:
                        if observed.final_response != [turn.reply]:
                            raise ValueError(f"Fixture mismatch in {name}")
                        verify_turn(case, turn, spans, case.turns[:index])
                    verified.append("verified")
                    record.turns.append(observed)
            if deployed:
                expected = runs.read(output.parent / "baseline-faults.json")[name]
                if (audit.read_text().splitlines() != expected
                        or mode.read_text() != case.name
                        or mode.with_suffix(".operations").exists()):
                    raise ValueError(f"Fault injection mismatch in {name}")
        finally:
            if (work / "server.log").exists():
                copyfile(work / "server.log", output / f"{name}.log")
        runs.write(output / "executions" / f"{name}.json", asdict(record))
    return name, verified


def evaluate(output, name, turns, model, key):
    with metrics.measure(output, name, "deterministic"):
        checks = detect(turns)
    runs.write(
        output / "deterministic" / f"{name}.json",
        {"execution_id": name, "turns": checks},
    )
    usage = []
    with metrics.measure(output, name, "lm_judge"):
        judgments = judge.judge(turns, model, key, usage)
    runs.write(
        output / "lm_judge" / f"{name}.json", {"execution_id": name, "turns": judgments}
    )
    return usage


def pipeline(root, emit):
    # Three multi-turn scenarios plus two waves of four short conversations.
    # Leave CPU capacity for the web server, Docker and judge requests.
    workers = min(7, max(1, (os.cpu_count() or 2) // 2))
    start = perf_counter()
    model, key = judge.settings()
    source = root / runs.CAPTURE
    output = root / runs.DETECTION
    for path in (
        source / "executions",
        source / "traces",
        output / "deterministic",
        output / "lm_judge",
    ):
        path.mkdir(parents=True)
    capture = {
        "schema_version": 4,
        "mode": "local_fixture",
        "complete": False,
        "executions": [],
    }
    meta = {
        "source_run": root.name,
        "run_id": root.name,
        "model": model,
        "temperature": 0,
        "capture_workers": workers,
        "prompt_version": judge.VERSION,
        "usage": {},
        "errors": [],
        "complete": False,
    }
    runs.write(source / "manifest.json", capture)
    runs.write(output / "manifest.json", meta)
    order = sorted(
        range(1, len(SCENARIOS) + 1), key=lambda i: -len(SCENARIOS[i - 1].turns)
    )
    pending = {}
    truth = {}
    try:
        with (
            ProcessPoolExecutor(
                max_workers=workers, mp_context=get_context("spawn")
            ) as pool,
            ThreadPoolExecutor(max_workers=4) as judges,
        ):
            captures = [pool.submit(capture_one, source, i) for i in order]
            for future in as_completed(captures):
                name, verified = future.result()
                case = SCENARIOS[int(name.split("_")[1]) - 1]
                record = runs.read(source / "executions" / f"{name}.json")
                if record["execution_id"] != name or len(record["turns"]) != len(
                    case.turns
                ):
                    raise ValueError("Invalid execution")
                check_evidence(record)
                truth[name] = {**asdict(case), "fixture_checks": verified}
                pending[
                    judges.submit(evaluate, output, name, record["turns"], model, key)
                ] = name
                emit("Checking completed traces")
            # The coordinator alone publishes shared manifests in scenario order.
            for i, case in enumerate(SCENARIOS, 1):
                name = f"execution_{i:02}"
                capture["executions"].append(
                    {
                        "file": f"executions/{name}.json",
                        "turns": len(case.turns),
                        "raw_trace": f"traces/{name}.json",
                    }
                )
            truth = dict(sorted(truth.items()))
            runs.write(source / "ground_truth.json", truth)
            # The hand-authored detector labels describe only the unpatched fixture.
            if not (root / "baseline-programs.json").exists():
                for filename, labels in build_references(truth).items():
                    runs.write(source / filename, labels)
            capture["complete"] = True
            runs.write(source / "manifest.json", capture)
            for future in as_completed(pending):
                meta["usage"][pending[future]] = future.result()
    except Exception as exc:
        meta["errors"].append({"error": type(exc).__name__})
        runs.write(output / "manifest.json", meta)
        raise
    meta.update(complete=True, wall_seconds=perf_counter() - start)
    runs.write(output / "manifest.json", meta)
