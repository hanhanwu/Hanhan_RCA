"""Run from retail-store with python -m rca.run."""
import json
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from tests.step2_smoke import send_turn
from tests.step3_smoke import turn_spans
from tests.step4_rca import SCENARIOS, capture_server, verify_turn

from .collector import collect
from .schema import Execution

ROOT = Path(__file__).resolve().parents[2] / "output" / "step1_execution_traces"


def write(path, data):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    temp.replace(path)


EVALUATION_FIELDS = {
    "expected_outcome", "expected_reply", "expected_origin", "ground_truth",
    "fixture_checks", "scenario", "scenario_name", "scenario_id", "tool_eta",
    "injected_fault", "injected_failure",
}


def check_evidence(value):
    """Reject evaluation metadata, including JSON encoded in span attributes."""
    if isinstance(value, dict):
        for key, item in value.items():
            if key.lower().replace("-", "_").split(".")[-1] in EVALUATION_FIELDS:
                raise ValueError(f"Evaluation field in evidence: {key}")
            check_evidence(item)
    elif isinstance(value, list):
        for item in value:
            check_evidence(item)
    elif isinstance(value, str) and value.lstrip().startswith(("{", "[", '"')):
        try:
            decoded = json.loads(value)
        except json.JSONDecodeError:
            return
        check_evidence(decoded)


def append_trace(output, bundle, session, spans):
    check_evidence(spans)
    trace_id = spans[0]["context"]["trace_id"]
    path = f"traces/{bundle['execution_id']}.json"
    turn_id = len(bundle["turns"]) + 1
    bundle["turns"].append({"turn_id": turn_id, "session_id": session,
                            "trace_id": trace_id, "spans": spans})
    write(output / path, bundle)
    return {"raw_trace": path, "turn_id": turn_id, "trace_id": trace_id}


def capture(output):
    (output / "executions").mkdir(parents=True)
    (output / "traces").mkdir()
    truth = {}
    manifest = {"schema_version": 4, "mode": "local_fixture", "complete": False, "executions": []}
    print(output, flush=True)
    with TemporaryDirectory() as directory:
        work = Path(directory)
        mode = work / "scenario"
        mode.write_text("baseline")
        with capture_server(output, work, fixture_mode=mode) as (client, log):
            for number, case in enumerate(SCENARIOS, 1):
                key = f"execution_{number:02}"
                mode.write_text(case.name)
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
    manifest["complete"] = True
    write(output / "manifest.json", manifest)
    if any(check != "verified" for item in truth.values() for check in item["fixture_checks"]):
        raise RuntimeError(f"Fixture checks failed. See {output / 'ground_truth.json'}")


if __name__ == "__main__":
    capture(ROOT / datetime.now(timezone.utc).strftime("%Y-%m-%dT%H-%M-%S.%fZ"))
