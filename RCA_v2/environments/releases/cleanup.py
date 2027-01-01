"""Retention applies only to managed debug archives and explicitly disposable work."""
import fcntl
import json
import time
from contextlib import contextmanager
from zipfile import ZipFile

from rca import runs, storage

DAY = 86400


@contextmanager
def exclusive(output):
    with (output / ".maintenance.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def stats(output):
    paths = list(storage.files(output))
    return dict(files=len(paths), bytes=sum(path.stat().st_size for path in paths))


def expired(output, now):
    for manifest in output.glob("*/manifest.json"):
        run = manifest.parent
        if run.name.startswith(".") or run.is_symlink() or not (run / storage.EVIDENCE).is_file():
            continue
        for name, days in storage.LOGS.items():
            path = run / name
            if path.is_symlink() or not path.is_file() or path.stat().st_mtime > now - days * DAY:
                continue
            storage.validate(run)
            with ZipFile(run / storage.EVIDENCE) as archive:
                storage.verify(run, archive)
            with ZipFile(path) as archive:
                storage.verify(run, archive, logs=True)
            yield path
    # Only scratch owned by a workflow that explicitly relinquished it.
    for pattern, days in (("working/*/.abandoned", 7),
                          (f"*/{runs.RELEASES}/rehearsals/*/*/scratch/.disposable", 30)):
        for marker in output.glob(pattern):
            if marker.resolve() != marker or not marker.is_file():
                continue
            folder = marker.parent
            paths = list(storage.files(folder))
            if any(p.stat().st_mtime > now - days * DAY for p in paths):
                continue
            if any(p.name in {"manifest.json", "deployments.jsonl", "programs.json",
                              "program.json", "checks.json"} for p in paths):
                continue
            yield from (p for p in paths if p != marker)
            yield marker


def record(output, action, summary):
    with (output / "history.jsonl").open("a") as log:
        log.write(json.dumps(dict(time=time.time(), action=action, **summary)) + "\n")


def cleanup(output, dry_run=False, daily=False):
    now = time.time()
    history = output / "history.jsonl"
    if daily and history.exists():
        with history.open() as stream:
            for line in stream:
                event = json.loads(line)
                if event["action"] == "cleanup" and now - event["time"] < DAY:
                    return dict(skipped=True)
    paths = list(expired(output, now))
    report = dict(files=len(paths), bytes=sum(p.stat().st_size for p in paths),
                  paths=[str(p.relative_to(output)) for p in paths])
    if not dry_run:
        for path in paths:
            path.unlink()
        record(output, "cleanup", report)
    return report


def maintain(action, output, run=None, dry_run=False):
    if dry_run:
        return storage.finish(run, True) if action == "finish" else cleanup(output, True)
    with exclusive(output):
        if action == "cleanup":
            return cleanup(output)
        if action == "restore":
            storage.restore(run)
            report = dict(run=run.name)
        else:
            report = storage.finish(run)
        record(output, action, report)
        if action == "finish":
            report["cleanup"] = cleanup(output, daily=True)
        return report
