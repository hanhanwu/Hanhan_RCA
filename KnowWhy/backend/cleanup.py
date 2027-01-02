"""Remove only disposable KnowWhy Docker resources, never volumes or build cache."""

import argparse
import fcntl
import json
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor

from releases import deploy
from releases.prepare import IMAGE, command, require

from . import ENV, STATE, STORE, WORK, jobs
from .workflow import project, read, releases

TEMP_TAG = re.compile(r"hanhan-rca:base-[0-9a-f]{32}")
TEST_PROJECT = re.compile(r"(?:retail-check|rca-rehearsal)-[0-9a-f]{12}")
COPY = "COPY programs.json /opt/retail/programs.json # buildkit"


def docker(*args):
    return command("docker", *args)


def inventory(kind):
    ids = sorted(set(docker(kind, "ls", "-aq", "--no-trunc").splitlines()))
    if not ids:
        return []
    return json.loads(docker(kind, "inspect", *ids))


def protected_images(current):
    ledger = releases()
    require(not any(not issue["rehearsal"] for issue in ledger["issues"]),
            "Cannot verify release history")
    keep = {current}
    # Standalone RCA releases live outside KnowWhy's resettable workspace.
    for path in WORK.parent.glob("*/step6_releases/*/manifest.json"):
        release = read(path)
        keep.update((release["baseline"], release.get("image")))
    pin = ENV / ".prod-image.env"
    if pin.exists():
        pinned = pin.read_text().strip().removeprefix("RETAIL_PROD_IMAGE=")
        require(IMAGE.fullmatch(pinned), "Unexpected PROD pin")
        keep.add(pinned)
    for path in (STATE / "resets").glob("*/reset.json"):
        keep.add(read(path)["baseline"])

    # Follow the same supersession rules as the UI. Keep verified candidates
    # without a job record, since they may belong to the standalone release CLI.
    latest = {}
    builds = set()
    for job in jobs.recent():
        if job["action"] == "build" and job["state"] == "done":
            builds.add((job["run"], job["version"]))
        if job["action"] in {"attempts", "retry", "verify", "build"}:
            latest.setdefault(job["run"], job)
    for row in ledger["releases"]:
        keep.add(row["baseline"])
        job = latest.get(row["run"])
        pending = (row["run"], row["version"]) not in builds or (
            job and job.get("version") == row["version"]
        )
        if row["events"] or row["status"] == "checking" or (
            row["status"] == "verified" and pending
        ):
            keep.add(row.get("image"))
    return keep


def plan(current):
    keep = protected_images(current)
    containers = inventory("container")
    active_projects = {
        (c["Config"].get("Labels") or {}).get("com.docker.compose.project")
        for c in containers if c["State"]["Status"] not in {"exited", "dead"}
    }
    tests = []
    for item in containers:
        labels = item["Config"].get("Labels") or {}
        name = labels.get("com.docker.compose.project", "")
        service = labels.get("com.docker.compose.service")
        if (
            TEST_PROJECT.fullmatch(name)
            and name not in active_projects
            and service in {"prod", "sandbox"}
            and item["State"]["Status"] in {"exited", "dead"}
        ):
            tests.append(item["Id"])
        else:
            keep.add(item["Image"])

    images = inventory("image")
    layers = {img["Id"]: tuple(img["RootFS"].get("Layers") or []) for img in images}
    # A release adds exactly one programs.json layer per generation.
    roots = {layers[current]}
    for img in images:
        if any(tag.startswith("hanhan-rca:") and not TEMP_TAG.fullmatch(tag)
               for tag in img.get("RepoTags") or []):
            roots.add(layers[img["Id"]])
    candidates = []
    for img in images:
        image = img["Id"]
        tags = img.get("RepoTags") or []
        if image in keep or any(not TEMP_TAG.fullmatch(tag) for tag in tags):
            continue
        chain = layers[image]
        depth = min(
            (len(chain) - len(base) for base in roots
             if base and len(chain) > len(base) and chain[:len(base)] == base),
            default=0,
        )
        if not depth:
            continue
        history = docker(
            "image", "history", "--no-trunc", "--format", "{{.CreatedBy}}", image
        ).splitlines()
        if history[:depth] == [COPY] * depth:
            candidates.append((len(chain), image))
    disposable = [image for _, image in sorted(candidates, reverse=True)]
    return tests, disposable


def finished_rca_build(record):
    """History is disposable even when its output image must be kept."""
    if not record.get("CompletedAt") or record.get("Status") not in {
        "completed", "error", "canceled", "failed"
    }:
        return False
    repository = (
        record.get("Context") in ("RCA_v2/retail-store", str(STORE))
        and record.get("VCSRepository", "").removesuffix(".git")
        == "https://github.com/hanhanwu/Hanhan_RCA"
    )
    materials = record.get("Materials") or []
    release = (
        len(materials) == 1
        and re.fullmatch(
            r"pkg:docker/hanhan-rca@base-[0-9a-f]{32}(?:[?].*)?",
            materials[0].get("URI", ""),
        )
        and (record.get("Config") or {}).get("Network") == "none"
    )
    return bool(repository or release)


def build_history():
    # Buildx lists builder/node/ref in JSON but inspect and rm take the short ref.
    lines = docker("buildx", "history", "ls", "--format", "{{json .}}")
    refs = []
    for line in lines.splitlines():
        entry = json.loads(line)
        ref = entry["ref"].split("/")[-1]
        if re.fullmatch(r"[a-z0-9]{25}", ref) and entry.get("completed_at"):
            refs.append(ref)

    def inspect(ref):
        raw = docker("buildx", "history", "inspect", "--format", "json", ref)
        record = json.loads(raw)
        if record.get("Ref") == ref and finished_rca_build(record):
            return ref

    with ThreadPoolExecutor(max_workers=4) as pool:
        return [ref for ref in pool.map(inspect, refs) if ref]


def current_image():
    try:
        return project().current()
    except ValueError:
        # Stopped Compose containers still protect their images in plan().
        pin = ENV / ".prod-image.env"
        if not pin.exists():
            raise
        image = pin.read_text().strip().removeprefix("RETAIL_PROD_IMAGE=")
        require(IMAGE.fullmatch(image), "Unexpected PROD pin")
        return image


def cleanup(dry_run=False):
    STATE.mkdir(mode=0o700, exist_ok=True)
    with (STATE / "operator.lock").open("a") as lock, deploy.lock(ENV):
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        containers, images = plan(current_image())
        try:
            refs = build_history()
        except (subprocess.CalledProcessError, ValueError, KeyError, TypeError, AttributeError):
            print("Skipping build history. Buildx metadata unavailable.")
            refs = []
        print(f"{len(containers)} stopped test containers, {len(images)} disposable images")
        print(f"{len(refs)} finished RCA build records")
        for kind, ids in (("container", containers), ("image", images)):
            for resource in ids:
                print("Would remove" if dry_run else "Removing", kind, resource)
                if not dry_run:
                    flags = ["--no-prune"] if kind == "image" else []
                    docker(kind, "rm", *flags, resource)
        for ref in refs:
            print("Would remove" if dry_run else "Removing", "build record", ref)
            if not dry_run:
                docker("buildx", "history", "rm", ref)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    try:
        cleanup(args.dry_run)
    except BlockingIOError:
        raise SystemExit("KnowWhy is busy. Wait for the current job or release to finish.") from None
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"Cleanup stopped: {exc}") from None
