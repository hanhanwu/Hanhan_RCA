import json
from zipfile import BadZipFile, ZipFile

import pytest

from rca import runs, storage
from releases import cleanup, history
from releases.prepare import digest


@pytest.fixture
def run(tmp_path):
    root = runs.create(tmp_path)
    model = root / runs.EXPERIMENTS / "model"
    model.mkdir(parents=True)
    runs.write(model / "manifest.json", dict(complete=True))
    for outcome in ("passed", "failed"):
        folder = model / outcome
        folder.mkdir()
        runs.write(folder / "result.json", dict(passed=outcome == "passed"))
        (folder / "server.log").write_text("details")
    return root


def snapshot(root):
    return {path: path.read_bytes() for path in storage.files(root)}


def test_preview_finish_resume_and_restore(run):
    before = snapshot(run)
    assert cleanup.maintain("finish", run.parent, run, dry_run=True)["files"] == 4
    assert snapshot(run.parent) == before
    storage.finish(run)
    path = run / runs.EXPERIMENTS / "model/failed/result.json"
    assert runs.read(path) == dict(passed=False)
    path.write_bytes(before[path])  # interrupted after publication
    assert storage.finish(run)["files"] == 1
    storage.restore(run)
    assert snapshot(run) == before


def test_incomplete_and_changed_originals(run):
    manifest = run / runs.EXPERIMENTS / "model/manifest.json"
    runs.write(manifest, dict(complete=False))
    with pytest.raises(ValueError):
        storage.finish(run)
    runs.write(manifest, dict(complete=True))
    storage.finish(run)
    path = manifest.parent / "failed/result.json"
    path.write_text("changed")
    with pytest.raises(ValueError):
        storage.finish(run)
    assert path.read_text() == "changed"


def test_corruption_preserves_working_copies(run):
    (run / storage.EVIDENCE).write_bytes(b"truncated")
    before = snapshot(run)
    with pytest.raises(BadZipFile):
        storage.finish(run)
    assert snapshot(run).items() >= before.items()


def test_unsafe_restore(run):
    with ZipFile(run / storage.EVIDENCE, "w") as archive:
        archive.writestr(runs.EXPERIMENTS + "/../../escaped", "unsafe")
    with pytest.raises(ValueError):
        storage.restore(run)
    assert not (run.parent / "escaped").exists()


def test_retention(run, monkeypatch):
    output = run.parent
    active = output / "working/active"
    abandoned = output / "working/old"
    scratch = run / runs.RELEASES / "rehearsals/id/v1/scratch"
    for folder in (active, abandoned, scratch):
        folder.mkdir(parents=True)
        (folder / "debug").touch()
    (abandoned / ".abandoned").touch()
    (scratch / ".disposable").touch()
    permanent = scratch.parent / "programs.json"
    permanent.touch()
    cleanup.maintain("finish", output, run)
    assert cleanup.cleanup(output, daily=True) == {"skipped": True}
    now = cleanup.time.time()
    monkeypatch.setattr(cleanup.time, "time", lambda: now + 8 * cleanup.DAY)
    before = snapshot(output)
    assert cleanup.cleanup(output, dry_run=True)["files"] == 3
    assert snapshot(output) == before
    cleanup.cleanup(output)
    assert not (run / "successful-logs.zip").exists()
    assert (run / "failed-logs.zip").exists()
    assert (scratch / "debug").exists()
    monkeypatch.setattr(cleanup.time, "time", lambda: now + 31 * cleanup.DAY)
    cleanup.cleanup(output)
    assert not (run / "failed-logs.zip").exists()
    assert not (scratch / "debug").exists()
    assert (active / "debug").exists() and permanent.exists()
    storage.restore(run)
    assert runs.read(run / runs.EXPERIMENTS / "model/failed/result.json") == {"passed": False}


def add_release(run, rehearsal=False):
    folder = run / runs.RELEASES
    if rehearsal:
        folder = folder / "rehearsals/id"
    folder = folder / "v1"
    folder.mkdir(parents=True)
    checks = dict(before=dict(programs=[1, 2]), after=dict(programs=[2, 3]))
    runs.write(folder / "manifest.json", dict(version="v1", baseline="old", image="new",
               status="verified", rehearsal=rehearsal, checks=[], checks_digest=digest(checks),
               programs_digest=digest([2, 3])))
    runs.write(folder / "programs.json", [2, 3])
    runs.write(folder / "checks.json", checks)
    event = dict(status="deployed", image="new", time="2026-01-01T00:00:00+00:00")
    (folder / "deployments.jsonl").write_text(json.dumps(event) + "\n")
    return folder


def test_history(run):
    add_release(run, True)
    assert history.history(run.parent)["recorded_image"] is None
    folder = add_release(run)
    report = history.history(run.parent, "old")
    assert report["matches"] is False and not report["issues"]
    assert report["releases"][0]["changes"] == dict(added=[digest(3)], retained=[digest(2)],
                                                    removed=[digest(1)])
    with (folder / "deployments.jsonl").open("a") as log:
        log.write(json.dumps(dict(status="rolled_back", image="old", time="2026-01-02T00:00:00+00:00")))
    assert history.history(run.parent, "old")["matches"]
    add_release(runs.create(run.parent))
    assert history.history(run.parent)["issues"]
    (folder / "checks.json").unlink()
    assert len(history.history(run.parent)["issues"]) >= 1
