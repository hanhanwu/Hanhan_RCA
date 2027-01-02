"""Resume simulated PROD or rebuild a lost local baseline."""

import json
import subprocess
import sys
import time

from releases import deploy
from releases.prepare import IMAGE, command


class StartupError(RuntimeError):
    """Only fixed messages safe for the operator UI."""


def docker_ready():
    try:
        subprocess.run(["docker", "info"], stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, check=True, timeout=5)
        return True
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return False


def ensure_docker(emit):
    if docker_ready():
        return
    if sys.platform == "darwin":
        emit("Waiting for Docker Desktop")
        subprocess.run(["open", "-a", "Docker"], check=True)
        deadline = time.monotonic() + 90
        while time.monotonic() < deadline:
            time.sleep(2)
            if docker_ready():
                return
    raise StartupError("Docker unavailable. Start Docker and check docker info.")


def resume(project, emit):
    pin = project.root / ".prod-image.env"
    image = None
    if pin.exists():
        key, _, image = pin.read_text().strip().partition("=")
        if key != "RETAIL_PROD_IMAGE" or not IMAGE.fullmatch(image):
            raise StartupError("Invalid PROD pin. Restore .prod-image.env from the approved release.")

    container = project.compose("ps", "-a", "-q", "prod")
    if container:
        info = json.loads(command("docker", "inspect", container))[0]
        if image and image != info["Image"]:
            raise StartupError("PROD image differs from the release pin. Review release history.")
        image = info["Image"]
        state = info["State"]
        if state["Status"] == "running":
            health = state.get("Health", {}).get("Status")
            if health == "healthy":
                return image
            if health != "starting":
                raise StartupError("PROD is unhealthy. Check docker logs retail-rca-prod-1.")
        elif state["Status"] not in ("exited", "created"):
            raise StartupError("Unexpected PROD state. Check docker ps -a.")
    else:
        from .recover import restore_baseline

        for attempt in range(3):
            images = command("docker", "image", "ls", "-aq", "--no-trunc").split()
            volumes = command("docker", "volume", "ls", "-q").split()
            has_image = image in images
            has_volume = "retail-rca_prod-state" in volumes
            if has_image and has_volume:
                break
            if attempt == 2:
                return restore_baseline(project, image, has_image, has_volume, emit)
            emit("Waiting for Docker inventory")
            time.sleep(3)

    emit("Waiting for PROD health check")
    try:
        project.compose("up", "-d", "--no-deps", "--no-recreate", "--wait",
                        "--wait-timeout", "150", "prod", image=image)
        current = project.current()
    except (subprocess.CalledProcessError, ValueError) as exc:
        raise StartupError("PROD failed to start. Check prod.env and docker logs retail-rca-prod-1.") from exc
    if current != image:
        raise StartupError("Unexpected PROD image after startup. Review release history.")
    return current


def ensure_production(project, emit):
    try:
        ensure_docker(emit)
        with deploy.lock(project.root):
            return resume(project, emit)
    except BlockingIOError as exc:
        raise StartupError("PROD is busy. Retry after the release operation finishes.") from exc
    except FileNotFoundError as exc:
        raise StartupError("Check that Docker Desktop and the docker CLI are installed.") from exc
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        raise StartupError("Cannot inspect PROD. Check Docker Desktop, Compose and environment files.") from exc
