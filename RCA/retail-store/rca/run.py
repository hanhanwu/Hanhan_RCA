"""Run from retail-store with python -m rca.run."""
import argparse
from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory

from tests.step2_references import build_references
from tests.step2_smoke import send_turn
from tests.step3_smoke import turn_spans
from tests.step4_rca import SCENARIOS, capture_server, verify_turn

from . import anomalies, metrics, runs
from .runs import write
from .collector import collect
from .schema import Execution
from .evidence import EVALUATION_FIELDS, check_evidence


def append_trace(output, bundle, session, spans):
    check_evidence(spans)
    trace_id = spans[0]["context"]["trace_id"]
    path = f"traces/{bundle['execution_id']}.json"
    turn_id = len(bundle["turns"]) + 1
    bundle["turns"].append({"turn_id": turn_id, "session_id": session,
                            "trace_id": trace_id, "spans": spans})
    write(output / path, bundle)
    return {"raw_trace": path, "turn_id": turn_id, "trace_id": trace_id}


def capture(output, *, resume=False):
    (output / "executions").mkdir(parents=True, exist_ok=resume)
    (output / "traces").mkdir(exist_ok=resume)
    truth = {}
    manifest = {"schema_version": 4, "mode": "local_fixture", "complete": False, "executions": []}
    if resume:
        manifest = runs.read(output / "manifest.json")
        if manifest["complete"] or manifest["schema_version"] != 4:
            raise ValueError("Expected an incomplete schema 4 capture")
        if (output / "ground_truth.json").exists():
            truth = runs.read(output / "ground_truth.json")
    else:
        write(output / "manifest.json", manifest)
    print(output, flush=True)
    for number, case in enumerate(SCENARIOS, 1):
        key = f"execution_{number:02}"
        if resume and key in truth and len(truth[key]["fixture_checks"]) == len(case.turns):
            if truth[key]["name"] != case.name:
                raise ValueError("Scenario order changed during capture")
            continue
        manifest["executions"] = [e for e in manifest["executions"] if e["file"] != f"executions/{key}.json"]
        with metrics.measure(output, key, "capture"), TemporaryDirectory() as directory:
            work = Path(directory)
            mode = work / "scenario"
            mode.write_text(case.name)
            with capture_server(output, work, fixture_mode=mode) as (client, log):
                record = Execution(key, [])
                bundle = {"execution_id": key, "turns": []}
                entry = {"file": f"executions/{key}.json", "turns": 0}
                manifest["executions"].append(entry)
                checks = []
                truth[key] = {**asdict(case), "fixture_checks": checks}
                session = None
                for index, turn in enumerate(case.turns):
                    previous = session
                    session, events = send_turn(client, turn.prompt, expected_status=None,
                                                session_id=None if turn.new_session else session)
                    spans = turn_spans(log, session, prompt=turn.prompt)
                    reference = append_trace(output, bundle, session, spans)
                    entry["raw_trace"] = reference["raw_trace"]
                    observed = collect(turn.prompt, session, events, spans, reference)
                    check_evidence(asdict(observed))
                    metrics.fixture(observed.resource_usage)
                    record.turns.append(observed)
                    write(output / entry["file"], asdict(record))
                    entry["turns"] += 1
                    write(output / "manifest.json", manifest)
                    try:
                        assert observed.final_response == [turn.reply], observed.final_response
                        assert not turn.new_session or session != previous
                        verify_turn(case, turn, spans, case.turns[:index])
                    except (AssertionError, KeyError, ValueError, IndexError, TypeError) as error:
                        checks.append(repr(error))
                    else:
                        checks.append("verified")
                    write(output / "ground_truth.json", truth)
                print(key, case.name, checks, flush=True)
            if (output / "server.log").exists():
                (output / "server.log").rename(output / f"{key}.log")
    for filename, labels in build_references(truth).items():
        write(output / filename, labels)
    manifest["complete"] = True
    write(output / "manifest.json", manifest)
    if any(check != "verified" for item in truth.values() for check in item["fixture_checks"]):
        raise RuntimeError(f"Fixture checks failed. See {output / 'ground_truth.json'}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--resume", type=Path, help="Continue an incomplete capture in this run root")
    mode.add_argument("--reuse", type=Path, help="Copy a completed Step 1 from a previous run root")
    args = parser.parse_args()
    if args.reuse:
        root = runs.reuse(args.reuse.resolve())
        print(root / runs.CAPTURE)
    else:
        root = args.resume.resolve() if args.resume else runs.create()
        capture(root / runs.CAPTURE, resume=bool(args.resume))
    anomalies.build(root)
