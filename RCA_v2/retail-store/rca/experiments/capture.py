"""Replay each correction in a fresh fixture process, including all preceding turns."""
import json
import re
import argparse
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory

from tests.step4_rca import SCENARIOS, capture_server, send_turn, turn_spans
from .. import metrics, runs
from ..run import append_trace, collect, write
from ..detection import judge
from ..localize import prepare
from .agent import PROTOCOL, capabilities, compile_one, digest, validate
from .decision import directory, iteration_source


def read(path):
    return json.loads(path.read_text())


@metrics.experiment(lambda job, **kwargs: job[0])
def capture(job, *, application=False):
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
        spec = dict(program=None, stage=None)
        if correction and correction["program"]:
            spec = dict(stage=correction["stage"], program=validate(correction["stage"], correction["program"]))
        if application:
            if correction is not None:
                raise ValueError("Application replay cannot install a fixture correction")
            mode.with_suffix(".observations").touch()
        else:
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
                metrics.fixture(record["turns"][-1]["resource_usage"])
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


def replay(job):
    """Retry only a missing effect. Never expose scores or baseline answers to the compiler."""
    folder, number, correction, target = job
    if (folder / "result.json").exists():
        return
    capture(job)
    if not folder.name.startswith("attempt_"):
        return
    while correction["program"]:
        actions = read(folder/"audit.json")["operations"]
        if any(a["before"] != a["after"] for a in actions):
            return
        attempts = read(folder/"compilation.json")
        if len(attempts) >= 6:
            return
        saved = folder/"implementation_trials"/str(len(attempts))
        saved.mkdir(parents=True)
        for name in ("proposal.json", "compilation.json", "correction.json"):
            (saved/name).write_bytes((folder/name).read_bytes())
        compile_one(folder/"proposal.json", *judge.settings(), retry=True)
        correction = read(folder/"correction.json")
        if not correction["program"]:
            # Preserve the validation history and retain the actual last executed query.
            write(folder/"correction.json", read(saved/"correction.json"))
            return
        for name in ("audit.json", "execution.json", "traces", "workflow.json", "server.log"):
            if (folder/name).exists():
                (folder/name).rename(saved/name)
        capture((folder, number, correction, target))


def jobs(out, regression=False, iteration=1):
    meta = read(out / "manifest.json")
    if meta.get("protocol") != PROTOCOL:
        raise ValueError("Start a new experiment with the current protocol")
    src = runs.rankings(out)
    for f in sorted(src.glob("execution_*.json")):
        n = int(f.stem[-2:])
        root = out / f.stem
        data = iteration_source(root, read(f), iteration)
        if data is None:
            continue
        if meta.get("scope") == "benchmark" and (not data["failed"] or not data["suspects"]):
            continue
        if not regression and iteration == 1:
            yield out / f.stem / "original", n, None, 0
        for s in data["suspects"]:
            path = directory(root, iteration) / f'attempt_{s["rank"]}'
            correction = read(path / "proposal.json")
            event = data["events"][s["location"]]
            if correction["location"] != s["location"] or correction["stage"] != event["stage"]:
                raise ValueError("Correction target differs from the ranked event")
            original = correction
            correction = read(path / "correction.json")
            frozen = meta["frozen"][str((path/"proposal.json").relative_to(out))]
            if (digest(original) != frozen or correction["proposal_digest"] != frozen or
                    any(correction[k] != v for k, v in original.items())):
                raise ValueError("Proposal no longer matches the frozen record")
            program = correction["program"]
            if program:
                validate(event["stage"], program)
                if program["read"][0] not in capabilities(data["events"], s["location"]):
                    raise ValueError("Evidence unavailable at target")
                trials = read(path/"compilation.json")
                if not any(json.loads(t["response"]) == program for t in trials if "error" not in t):
                    raise ValueError("Missing generated query")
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
        if fix["stage"] == "Draft" and fix["source"]:
            folder = out / f"execution_{target:02}" / "prevention_check"
            folder.mkdir(parents=True, exist_ok=True)
            spec = fix
            write(folder / "correction.json", dict(spec, derived_from=str(path.relative_to(out))))
            capture((folder, target, spec, 0))
            return
    print("No transferable draft intervention")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--iteration", type=int, default=1)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--regression", action="store_true")
    mode.add_argument("--prevention-check", action="store_true")
    args = parser.parse_args()
    out = args.out.resolve()
    if args.prevention_check:
        prevention_check(out)
    else:
        with ProcessPoolExecutor(3) as pool:
            list(pool.map(replay, jobs(out, args.regression, args.iteration)))
