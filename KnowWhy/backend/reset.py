"""Archive local test runs and return simulated PROD to the original image."""

import fcntl
import os
import subprocess
from datetime import datetime, timezone

from releases import deploy
from releases.prepare import IMAGE, embedded, require

from . import ENV, STATE, WORK
from .workflow import project, releases, write


def original_image(current):
    ledger = releases()
    require(not any(not issue["rehearsal"] for issue in ledger["issues"]),
            "Cannot verify local release history")
    deployments = [
        (datetime.fromisoformat(event["time"]), row)
        for row in ledger["releases"]
        for event in row["events"]
        if event["status"] == "deployed"
    ]
    baseline = min(deployments, key=lambda pair: pair[0])[1]["baseline"] if deployments else current
    require(IMAGE.fullmatch(baseline), "Invalid original image ID")
    require(current == baseline or any(row["image"] == current for _, row in deployments),
            "Current PROD image is outside the local deployment history")
    require(not embedded(baseline), "Original image already contains corrections")
    return baseline


def reset():
    STATE.mkdir(mode=0o700, exist_ok=True)
    with (STATE / "operator.lock").open("a") as lock, deploy.lock(ENV):
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        prod = project()
        current = prod.current()
        baseline = original_image(current)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
        archive = STATE / "resets" / stamp
        archive.mkdir(mode=0o700, parents=True)
        folders = (WORK, STATE / "jobs")
        for folder in folders:
            require(not folder.is_symlink(), "Cannot archive a linked directory")
            if folder.exists():
                require(folder.is_dir() and folder.stat().st_dev == archive.stat().st_dev,
                        "Reset requires local directories on the same filesystem")
        write(archive / "reset.json", dict(previous=current, baseline=baseline))
        moved = []
        try:
            if current != baseline:
                print("Restoring simulated PROD to v0.0…", flush=True)
                prod.switch(baseline)
            for folder in folders:
                if folder.exists():
                    saved = archive / folder.name
                    folder.rename(saved)
                    moved.append((saved, folder))
                folder.mkdir(mode=0o700, parents=True)
            write(STATE / "reset-id.json", stamp)
        except BaseException:
            try:
                for saved, folder in reversed(moved):
                    saved.rename(folder)
            finally:
                if current != baseline:
                    prod.switch(current)
            raise
        return archive


def main():
    try:
        saved = reset()
    except BlockingIOError:
        raise SystemExit("KnowWhy is busy. Wait for the current job or release to finish.") from None
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"Reset failed: {exc}") from None
    print(f"Simulated PROD is at v0.0. Archived runs and jobs in {saved}")

    # Reset is already committed. A Docker cleanup failure must not undo it
    # or prevent the browser bundle from picking up the new reset ID.
    from .cleanup import cleanup

    try:
        cleanup()
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        print(f"Docker cleanup incomplete ({exc}). Retry with npm run cleanup.")


if __name__ == "__main__":
    os.umask(0o077)
    main()
