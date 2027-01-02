"""One local operator queue. Every operation gets an immutable request and an atomic status."""

import fcntl
import json
import os
import re
import subprocess
import sys
import threading
from datetime import UTC, datetime
from uuid import uuid4

from rca import runs

from . import ARCHIVE, STATE, STORE, UI, WORK
from . import workflow as flow

JOBS = STATE / "jobs"


def folder(job):
    if not re.fullmatch("[a-f0-9]{32}", job) or not (JOBS / job).is_dir():
        raise ValueError("Unknown operation")
    return JOBS / job


def root_for(run):
    if run == ARCHIVE.name:
        return ARCHIVE
    if not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d-\d\d-\d\d\.\d{6}Z", run):
        raise ValueError("Invalid run")
    root = WORK / run
    if not root.is_dir() or root.resolve() != root:
        raise ValueError("Run not found")
    return root


def status(job):
    return runs.read(folder(job) / "status.json")


def recent(run=None):
    result = []
    for path in JOBS.glob("*/status.json"):
        job = runs.read(path)
        if run is None or job["run"] == run:
            result.append((path.stat().st_mtime_ns, job))
    return [item for _, item in sorted(result, key=lambda pair: pair[0], reverse=True)]


def current(rows, actions):
    return next((row.get("id") for row in rows if row["action"] in actions), None)


def snapshot(job):
    row = status(job)
    if row["action"] == "build" and row["state"] == "done" and row.get("version"):
        directory = root_for(row["run"]) / runs.RELEASES / row["version"]
        checks = runs.read(directory / "checks.json")
        meta = runs.read(directory / "manifest.json")
        flow.require(
            flow.digest(checks) == meta["checks_digest"]
            and meta["image"] == row["image"],
            "Release changed",
        )
        row["existingFailures"] = [
            key
            for key, outcome in checks["outcomes"].items()
            if outcome == "existing_failure"
        ]
    release_action = row["action"] in ("verify", "build", "approve", "rollback")
    if row["state"] != "running" and not (release_action and row["state"] == "failed"):
        return row
    root = root_for(row["run"])
    if release_action:
        request = runs.read(folder(job) / "request.json")
        if "candidate" in request:
            candidate = status(request["candidate"])
            if row["action"] == "approve":
                events = (
                    root / runs.RELEASES / candidate["version"] / "deployments.jsonl"
                )
                row["deployStep"] = 3
                if events.exists():
                    lines = events.read_text().splitlines(keepends=True)
                    if (
                        lines
                        and lines[-1].endswith("\n")
                        and json.loads(lines[-1])["status"] == "deployed"
                    ):
                        row["deployStep"] = 6
            row.update(
                ids=candidate["ids"],
                version=candidate["version"],
                baseline=candidate["baseline"],
            )
        else:
            row.update(ids=request["ids"])
            if row["action"] == "build":
                row.update(
                    baseline=request["baseline"], verification=request["verification"]
                )
    if row["action"] == "detect":
        detection = root / runs.DETECTION
        results = []
        for path in sorted((detection / "lm_judge").glob("execution_*.json")):
            checks = runs.read(detection / "deterministic" / path.name)
            results.append(
                sum(
                    item["status"] == "fail"
                    for record, field in [
                        (checks, "checks"),
                        (runs.read(path), "judgments"),
                    ]
                    for turn in record["turns"]
                    for item in turn[field]
                )
            )
        row.update(
            captured=len(
                list((root / runs.CAPTURE / "executions").glob("execution_*.json"))
            ),
            count=len(results),
            total=len(flow.names),
            failures=results,
            deterministic=len(
                list((detection / "deterministic").glob("execution_*.json"))
            ),
        )
    if row["action"] in ("attempts", "retry"):
        out = flow.experiment(root)
        meta = out / "manifest.json"
        if meta.exists():
            manifest = runs.read(meta)
            frozen = manifest.get("frozen", {})
            targets = [out / name for name in frozen]
            if row["action"] == "retry":
                targets = [
                    t
                    for t in targets
                    if row.get("scenario") in t.parts
                    and t.parent.parent.name == f"iteration_{manifest['iteration']:02}"
                ]
            by_case = {}
            finished = 0
            for target in sorted(targets):
                scenario = target.relative_to(out).parts[0]
                proposal = runs.read(target)
                result = target.with_name("result.json")
                # report.column adds action_event after scoring and validating the target.
                row_data = runs.read(result) if result.exists() else {}
                outcome = (
                    row_data.get("outcome", "") if "action_event" in row_data else ""
                )
                finished += bool(outcome)
                by_case.setdefault(scenario, []).append(
                    {
                        "stage": proposal["stage"],
                        "location": proposal["location"],
                        "proposal": proposal["proposal"],
                        "outcome": outcome,
                    }
                )
            row.update(count=finished, total=len(targets), attemptsByCase=by_case)
    return row


def start(action, run, payload):
    JOBS.mkdir(mode=0o700, parents=True, exist_ok=True)
    lock = (STATE / "operator.lock").open("a")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        for path in JOBS.glob("*/request.json"):
            prior = runs.read(path)
            if prior["request_id"] == payload["request_id"]:
                raise ValueError("Request already submitted")
        root = runs.create(WORK) if action == "detect" else root_for(run)
        if root == ARCHIVE and action != "verify":
            raise ValueError("Benchmark runs cannot change PROD or retry")
        if action == "attempts" and (flow.experiment(root) / "manifest.json").exists():
            require_incomplete = runs.read(flow.experiment(root) / "manifest.json")
            if require_incomplete.get("complete"):
                raise ValueError("Already complete")
        if action == "retry" and not runs.read(
            flow.experiment(root) / "manifest.json"
        ).get("complete"):
            raise ValueError("Finish the active experiment first")
        if action in ("approve", "build"):
            actions = {"attempts", "retry", "verify"}
            if action == "approve":
                actions.add("build")
            source = payload["candidate" if action == "approve" else "verification"]
            if current(recent(run), actions) != source:
                raise ValueError("Selection has been superseded")
        if action in ("verify", "build"):
            flow.validate_selection(root, payload["ids"])
        if action == "build":
            for row in recent(run):
                if row["action"] == "build" and row["state"] == "done":
                    req = runs.read(folder(row["id"]) / "request.json")
                    if (
                        req["verification"] == payload["verification"]
                        and req["baseline"] == payload["baseline"]
                        and set(req["ids"]) == set(payload["ids"])
                    ):
                        raise ValueError("Candidate already prepared")
        job = uuid4().hex
        dest = JOBS / job
        dest.mkdir()
        runs.write(dest / "request.json", dict(payload, run=root.name, action=action))
        runs.write(
            dest / "status.json",
            {
                "id": job,
                "run": root.name,
                "action": action,
                "state": "running",
                "message": "Starting",
                "seq": 0,
            },
        )
        with (dest / "worker.log").open("w") as log:
            worker = subprocess.Popen(
                [sys.executable, "-u", "-m", "backend.jobs", job],
                cwd=STORE,
                env=dict(os.environ, PYTHONPATH=str(UI), RETAIL_DEPLOYMENT="sandbox"),
                stdout=log,
                stderr=subprocess.STDOUT,
                pass_fds=(lock.fileno(),),
            )
        threading.Thread(target=watch, args=(worker, job), daemon=True).start()
        return status(job)
    finally:
        lock.close()


def watch(process, job):
    process.wait()
    row = status(job)
    if row["state"] == "running":
        runs.write(
            folder(job) / "status.json",
            dict(row, state="failed", message="Worker interrupted"),
        )


def execute(job):
    path = folder(job)
    req = runs.read(path / "request.json")
    row = status(job)
    root = root_for(req["run"])
    action = req["action"]

    def emit(message, **fields):
        row.update(message=message, seq=row["seq"] + 1, **fields)
        with (path / "events.jsonl").open("a") as stream:
            print(json.dumps(row), file=stream)
        runs.write(path / "status.json", row)

    try:
        data = {}
        if action == "detect":
            flow.detect(root, emit)
            # Keep the final progress counts visible until the browser has loaded the cases.
            final = snapshot(job)
            data.update(
                {
                    k: final[k]
                    for k in ("count", "total", "captured", "failures", "deterministic")
                }
            )
        elif action in ("attempts", "retry"):
            flow.attempts(root, emit, req.get("scenario"))
            final = snapshot(job)
            data.update({k: final[k] for k in ("count", "total", "attemptsByCase")})
        elif action == "verify":
            data["ids"] = req["ids"]
            data["checks"] = flow.check(root, req["ids"], emit)
        elif action == "build":
            verified = status(req["verification"])
            flow.require(
                verified["run"] == root.name
                and verified["action"] == "verify"
                and verified["state"] == "done",
                "Invalid verification",
            )
            checks = {
                r["id"]: root / r["record"]
                for r in verified["checks"]
                if r["status"] == "benchmark_passed"
            }
            flow.require(set(req["ids"]) <= checks.keys(), "Unverified selection")
            records = [checks[k] for k in req["ids"]]
            version = datetime.now(UTC).strftime("v1.%Y%m%d.%H%M%S%f")
            release = flow.build(root, records, req["baseline"], version, emit)
            data.update(
                {
                    k: release[k]
                    for k in ("version", "baseline", "image", "programs_digest")
                }
            )
            data["ids"] = req["ids"]
            data["verification"] = req["verification"]
        else:
            candidate = status(req["candidate"])
            data["ids"] = candidate["ids"]
            data["version"] = candidate["version"]
            flow.require(
                candidate["run"] == root.name
                and candidate["action"] == "build"
                and candidate["state"] == "done",
                "No verified candidate",
            )
            dest = root / runs.RELEASES / candidate["version"]
            meta = runs.read(dest / "manifest.json")
            flow.require(
                all(
                    meta[k] == candidate[k]
                    for k in ("image", "baseline", "programs_digest")
                ),
                "Release changed",
            )
            project = flow.project(meta["baseline"])
            flow.require(
                project.current()
                == (meta["baseline"] if action == "approve" else meta["image"]),
                "Stale PROD baseline",
            )
            if action == "approve":
                emit("Rechecking the selected image and deploying to simulated PROD")
                flow.require(
                    not (dest / "deployments.jsonl").exists(), "Already submitted"
                )
                flow.deploy.promote(project, dest, req["image"])
            elif action == "rollback":
                events = (dest / "deployments.jsonl").read_text().splitlines()
                flow.require(
                    json.loads(events[-1])["status"] == "deployed", "Not deployed"
                )
                emit("Restoring previous image")
                flow.deploy.rollback(project, dest, req["image"])
            else:
                raise ValueError("Unknown operation")
            data.update(image=project.current(), version=candidate["version"])
        emit("Complete", state="done", **data)
    except (Exception, SystemExit) as error:  # noqa: BLE001 - isolate provider and worker failures
        import traceback

        traceback.print_exc()
        # Do not publish exception text from providers, credentials or local paths.
        from .readiness import StartupError

        safe = {
            "No further rounds available",
            "No further locations available",
            "Fix already passed",
            "Invalid verification",
            "Unverified selection",
            "Release changed",
            "Already submitted",
            "Application checks require review",
            "Stale PROD baseline",
            "No running PROD container",
            "PROD is unhealthy",
            "Repeat Step 5 on the current source",
            "Release checks failed",
            "PROD image differs from the verified source",
            "No new programs",
            "Detection incomplete",
            "Commit or isolate local changes before binding PROD",
            "Approval mismatch",
        }
        reason = (
            str(error)
            if isinstance(error, StartupError) or str(error) in safe
            else row["message"] + " failed (" + type(error).__name__ + ")"
        )
        emit(reason, state="failed")


if __name__ == "__main__":
    execute(sys.argv[1])
