import json
import subprocess
from unittest.mock import Mock

import pytest

from . import readiness as ready

IMAGE = "sha256:" + "a" * 64


@pytest.fixture
def prod(tmp_path, monkeypatch):
    (tmp_path / ".prod-image.env").write_text(f"RETAIL_PROD_IMAGE={IMAGE}\n")
    monkeypatch.setattr(ready, "docker_ready", lambda: True)
    monkeypatch.setattr(ready, "command", Mock())
    monkeypatch.setattr(ready.time, "sleep", Mock())
    project = Mock(root=tmp_path)
    project.compose.return_value = "container"
    project.current.return_value = IMAGE
    return project


@pytest.mark.parametrize("status,health", [
    ("running", "healthy"), ("running", "starting"), ("exited", "unhealthy")
])
def test_resume(prod, status, health):
    ready.command.return_value = json.dumps([{
        "Image": IMAGE, "State": {"Status": status, "Health": {"Status": health}}
    }])
    assert ready.ensure_production(prod, Mock()) == IMAGE
    if status == "running" and health == "healthy":
        assert prod.compose.call_count == 1
    else:
        assert "--no-recreate" in prod.compose.call_args.args
        prod.current.assert_called_once()


def test_missing(prod):
    prod.compose.return_value = ""
    ready.command.side_effect = [IMAGE, "retail-rca_prod-state"]
    assert ready.ensure_production(prod, Mock()) == IMAGE
    assert prod.compose.call_args.kwargs == {"image": IMAGE}
    assert prod.compose.call_args.args[-1] == "prod"


@pytest.mark.parametrize("image,volume", [
    ("", ""), (IMAGE, ""), ("", "retail-rca_prod-state")
])
def test_auto_recovery(prod, monkeypatch, image, volume):
    from . import recover

    prod.compose.return_value = ""
    ready.command.side_effect = [image, volume] * 3
    monkeypatch.setattr(recover, "command", Mock(side_effect=[IMAGE, volume] if not image else [volume]))
    monkeypatch.setattr(recover, "embedded", Mock(return_value=[]))
    monkeypatch.setattr(recover, "releases", Mock(return_value={"issues": [], "releases": []}))
    build = Mock()
    monkeypatch.setattr(subprocess, "run", build)
    assert ready.ensure_production(prod, Mock()) == IMAGE
    assert build.call_count == int(not image)
    prod.switch.assert_called_once_with(IMAGE)


def test_inventory_failure_never_rebuilds(prod):
    prod.compose.return_value = ""
    ready.command.side_effect = subprocess.CalledProcessError(1, "docker")
    with pytest.raises(ready.StartupError):
        ready.ensure_production(prod, Mock())
    prod.switch.assert_not_called()


@pytest.mark.parametrize("image", [IMAGE, "sha256:" + "b" * 64])
def test_unhealthy_or_mismatched(prod, image):
    ready.command.return_value = json.dumps([{
        "Image": image, "State": {"Status": "running", "Health": {"Status": "unhealthy"}}
    }])
    with pytest.raises(ready.StartupError):
        ready.ensure_production(prod, Mock())
    assert prod.compose.call_count == 1


def test_desktop(monkeypatch):
    monkeypatch.setattr(ready.sys, "platform", "darwin")
    monkeypatch.setattr(ready, "docker_ready", Mock(side_effect=[False, True]))
    monkeypatch.setattr(ready.time, "sleep", Mock())
    launch = Mock()
    monkeypatch.setattr(ready.subprocess, "run", launch)
    ready.ensure_docker(Mock())
    launch.assert_called_once_with(["open", "-a", "Docker"], check=True)


def test_delayed_inventory(prod):
    prod.compose.return_value = ""
    ready.command.side_effect = ["", "", IMAGE, "retail-rca_prod-state"]
    assert ready.ensure_production(prod, Mock()) == IMAGE
    ready.time.sleep.assert_called_once_with(3)
