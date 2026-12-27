"""Replay each correction in a fresh fixture process, including all preceding turns."""
import json
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory

from tests.step4_rca import SCENARIOS, capture_server, send_turn, turn_spans
from ..run import append_trace, collect, write
from ..detection.run import OUTPUT
from ..localize import prepare
from .actions import operation


def read(path):
    return json.loads(path.read_text())


def capture(job):
    folder, number, correction, target = job
    if (folder / "workflow.json").exists():
        return
    folder.mkdir(exist_ok=True, parents=True)
    (folder / "traces").mkdir(exist_ok=True)
    case = SCENARIOS[number-1]
    key = f"execution_{number:02}"
    bundle = dict(execution_id=key, turns=[])
    record = dict(execution_id=key, turns=[])
    with TemporaryDirectory() as directory:
        work = Path(directory)
        mode = work / "scenario"
        mode.write_text(case.name)
        spec = operation(correction["stage"], correction["source"]) if correction else {}
        write(mode.with_suffix(".json"), spec)
        with capture_server(folder, work, fixture_mode=mode) as (client, log):
            session = None
            for index, turn in enumerate(case.turns):
                if correction:
                    write(mode.with_suffix(".json"), spec if index == target else {})
                session, events = send_turn(client, turn.prompt, expected_status=None,
                                            session_id=None if turn.new_session else session)
                spans = turn_spans(log, session, prompt=turn.prompt)
                ref = append_trace(folder, bundle, session, spans)
                record["turns"].append(asdict(collect(turn.prompt, session, events, spans, ref)))
                write(folder / "execution.json", record)
        observed = mode.with_suffix(".observations")
        actions = mode.with_suffix(".operations")
        write(folder / "audit.json", dict(
            fault_events=observed.read_text().splitlines() if observed.exists() else [],
            operations=read(actions) if actions.exists() else [],
            unchanged=mode.read_text() == case.name))
    workflow = prepare(record["turns"], case.turns[-1].expected_reply)
    write(folder / "workflow.json", workflow)
    print(folder.parent.name, folder.name, workflow["actual"], flush=True)


def jobs(out, regression=False):
    meta = read(out / "manifest.json")
    if meta.get("protocol") != "versioned-evidence-v3":
        raise ValueError("Start a new experiment with the current protocol")
    src = OUTPUT / "step3_fault_localization" / meta["source_run"]
    for f in sorted(src.glob("execution_*.json")):
        n = int(f.stem[-2:])
        data = read(f)
        if not regression:
            yield out / f.stem / "original", n, None, 0
        for s in data["suspects"]:
            path = out / f.stem / f'attempt_{s["rank"]}'
            correction = read(path / "correction.json")
            event = data["events"][s["location"]]
            if correction["location"] != s["location"] or correction["stage"] != event["stage"]:
                raise ValueError("Correction target differs from the ranked event")
            target = int(re.search(r"turns\[(\d+)\]", event["path"])[1])
            if regression:
                if read(path / "workflow.json")["actual"] != data["expected"]:
                    continue
                yield path / "regression", 1, correction, 0
            else:
                yield path, n, correction, target


def prevention_check(out):
    """Apply the draft intervention from the failed draft case to the recovered control."""
    by_name = {case.name: i for i, case in enumerate(SCENARIOS, 1)}
    source = out / f'execution_{by_name["wrong_draft"]:02}'
    target = by_name["review_recovery"]
    for path in sorted(source.glob("attempt_*/correction.json")):
        fix = read(path)
        if fix["stage"] == "Draft":
            folder = out / f"execution_{target:02}" / "prevention_check"
            folder.mkdir(parents=True, exist_ok=True)
            spec = operation(fix["stage"], fix["source"])
            write(folder / "correction.json", dict(spec, derived_from=str(path.relative_to(out))))
            capture((folder, target, spec, 0))
            return
    raise ValueError("No ranked draft intervention available to transfer")


if __name__ == "__main__":
    out = Path(sys.argv[1]).resolve()
    if "--prevention-check" in sys.argv:
        prevention_check(out)
    else:
        with ProcessPoolExecutor(3) as pool:
            list(pool.map(capture, jobs(out, "--regression" in sys.argv)))
