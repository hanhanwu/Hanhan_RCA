"""Serialized local Compose promotion. Rehearsals only run in a disposable project."""
import fcntl
import json
import os
import subprocess
from contextlib import contextmanager
from datetime import datetime, timezone

from .prepare import (
    HERE, IMAGE, clean_commit, command, digest, embedded, evaluate, fingerprint, require, runs, selection,
)


class Project:
    def __init__(self, root, name, base):
        self.root, self.name, self.base = root, name, base

    def compose(self, *args, image=None):
        env = dict(os.environ, RETAIL_IMAGE=self.base, RETAIL_PROD_IMAGE=image or self.base)
        return subprocess.run(["docker", "compose", "-p", self.name, *args], cwd=self.root,
                              env=env, text=True, stdout=subprocess.PIPE, check=True).stdout.strip()

    def current(self):
        container = self.compose("ps", "-q", "prod")
        require(container, "No running PROD container")
        info = json.loads(command("docker", "inspect", container))[0]
        require(info["State"]["Health"]["Status"] == "healthy", "PROD is unhealthy")
        return info["Image"]

    def switch(self, image):
        self.compose("up", "-d", "--no-deps", "--wait", "--wait-timeout", "150", "prod", image=image)
        require(self.current() == image, "Unexpected deployed image")
        pin = self.root / ".prod-image.env"
        tmp = pin.with_suffix(".tmp")
        tmp.write_text(f"RETAIL_PROD_IMAGE={image}\n")
        tmp.replace(pin)


@contextmanager
def lock(root):
    with (root / ".release.lock").open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def validate(folder, approved_image, rehearsal):
    meta = runs.read(folder / "manifest.json")
    require(meta["status"] == "verified" and meta["rehearsal"] is rehearsal, "Wrong release scope")
    require(IMAGE.fullmatch(approved_image) and approved_image == meta["image"], "Approval mismatch")
    require(IMAGE.fullmatch(meta["baseline"]), "Invalid baseline")
    require(meta["source"] == fingerprint(), "Source changed after verification")
    require(meta["git_commit"] == command("git", "rev-parse", "HEAD"), "Source commit changed")
    programs = runs.read(folder / "programs.json")
    checks = runs.read(folder / "checks.json")
    require(digest(programs) == meta["programs_digest"] and programs == checks["after"]["programs"],
            "Release programs changed")
    require(digest(checks) == meta["checks_digest"], "Verification record changed")
    if not rehearsal:
        run = folder.parents[1]
        application = run / runs.VERIFICATION / "application" / meta["application_check"]
        require(application.resolve().parent == run / runs.VERIFICATION / "application",
                "Invalid application check path")
        verified, additions, targets = selection(application)
        proof = meta["binding"]
        require(verified["checks"] == meta["checks"] and proof["manifest"] == digest(verified)
                and proof["results"] == digest(runs.read(application / "results.json")),
                "Step 5 evidence changed")
        require(embedded(approved_image) == programs and all(p in programs for p in additions),
                "Packaged selection changed")
        outcomes = evaluate(checks["before"]["results"], checks["after"]["results"], targets)
        require(outcomes == checks["outcomes"] and not set(outcomes.values()) & {"review", "regression"},
                "Release checks failed")
    return meta


def record(folder, status, image):
    with (folder / "deployments.jsonl").open("a") as log:
        event = dict(time=datetime.now(timezone.utc).isoformat(), status=status, image=image)
        log.write(json.dumps(event) + "\n")
        log.flush()
        os.fsync(log.fileno())


def promote(project, folder, approval, *, rehearsal=False):
    require(rehearsal == (project.root != HERE.parent), "Project scope mismatch")
    with lock(project.root):
        meta = validate(folder, approval, rehearsal)
        previous = meta["baseline"]
        require(project.current() == previous, "Stale PROD baseline")
        if not rehearsal:
            require(meta["binding"]["git_commit"] == clean_commit(), "Uncommitted source changes")
            require(meta["binding"]["image"] == previous, "Baseline binding mismatch")
            tag = "retail/" + meta["version"]
            command("git", "tag", "-a", tag, meta["git_commit"], "-m",
                    json.dumps(dict(image=approval, previous=previous,
                                    programs=meta["programs_digest"], checks=meta["checks_digest"])))
        record(folder, "approved", approval)
        try:
            project.switch(approval)
        except Exception:
            record(folder, "deployment_failed", approval)
            try:
                project.switch(previous)
            except Exception:
                record(folder, "rollback_failed", previous)
                raise
            record(folder, "restored", previous)
            raise
        record(folder, "deployed", approval)


def rollback(project, folder, approval):
    with lock(project.root):
        meta = runs.read(folder / "manifest.json")
        require(meta["rehearsal"] == (project.root != HERE.parent), "Project scope mismatch")
        require(project.current() == meta["image"], "Current image differs from this release")
        require(IMAGE.fullmatch(approval) and approval == meta["baseline"], "Rollback image mismatch")
        project.switch(approval)
        record(folder, "rolled_back", approval)
