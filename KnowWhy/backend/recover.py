"""Recover missing local baseline resources under the release lock."""

import fcntl
import subprocess

from releases import deploy
from releases.prepare import IMAGE, command, embedded

from . import ENV, STATE, STORE
from .readiness import StartupError, ensure_docker
from .workflow import project, releases


def check_history():
    history = releases()
    if history["issues"] or any(row["events"] for row in history["releases"]):
        raise StartupError("Review release history and restore the approved release before continuing.")


def restore_baseline(prod, image, has_image, has_volume, emit):
    check_history()
    if not image and has_volume:
        raise StartupError("Restore the PROD pin before using existing storage.")
    if not has_image:
        emit("Rebuilding local retail baseline")
        try:
            subprocess.run(["docker", "build", "-t", "hanhan-rca:local", str(STORE)], check=True)
            image = command("docker", "image", "inspect", "--format", "{{.Id}}", "hanhan-rca:local")
        except subprocess.CalledProcessError as exc:
            raise StartupError("Baseline build failed. Check Docker and the build log.") from exc
    if not IMAGE.fullmatch(image) or embedded(image):
        raise StartupError("Expected a retail baseline without corrections.")
    check_history()
    if prod.compose("ps", "-a", "-q", "prod"):
        raise StartupError("PROD appeared during recovery. Retry startup.")
    volumes = command("docker", "volume", "ls", "-q").split()
    if has_volume != ("retail-rca_prod-state" in volumes):
        raise StartupError("PROD storage changed during recovery. Retry startup.")
    emit("Starting PROD with existing storage" if has_volume else "Initializing fresh PROD storage")
    try:
        prod.switch(image)
    except (subprocess.CalledProcessError, ValueError) as exc:
        raise StartupError("PROD initialization failed. Check docker logs retail-rca-prod-1.") from exc
    return image


def recover(prod):
    pin = prod.root / ".prod-image.env"
    key, _, previous = pin.read_text().strip().partition("=")
    if key != "RETAIL_PROD_IMAGE" or not IMAGE.fullmatch(previous):
        raise StartupError("Restore a valid PROD pin before recovery.")
    if (prod.compose("ps", "-a", "-q", "prod")
            or "retail-rca_prod-state" in command("docker", "volume", "ls", "-q").split()
            or previous in command("docker", "image", "ls", "-aq", "--no-trunc").split()):
        raise StartupError("PROD resources still exist. Use normal startup.")
    image = restore_baseline(prod, previous, False, False, print)
    print("Healthy simulated PROD", image)


if __name__ == "__main__":
    STATE.mkdir(exist_ok=True, mode=0o700)
    try:
        ensure_docker(print)
        with (STATE / "operator.lock").open("a") as lock, deploy.lock(ENV):
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            recover(project())
    except BlockingIOError:
        raise SystemExit("Operator busy. Retry after the active job finishes.") from None
    except StartupError as exc:
        raise SystemExit(str(exc)) from None
