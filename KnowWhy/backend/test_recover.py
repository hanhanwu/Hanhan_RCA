from unittest.mock import Mock

import pytest

from . import recover

OLD = "sha256:" + "a" * 64
NEW = "sha256:" + "b" * 64


@pytest.fixture
def prod(tmp_path, monkeypatch):
    (tmp_path / ".prod-image.env").write_text(f"RETAIL_PROD_IMAGE={OLD}\n")
    project = Mock(root=tmp_path)
    project.compose.return_value = ""
    monkeypatch.setattr(recover, "releases", Mock(return_value={"releases": [], "issues": []}))
    monkeypatch.setattr(recover, "command", Mock(side_effect=["", "", NEW, "", NEW]))
    monkeypatch.setattr(recover, "embedded", Mock(return_value=[]))
    monkeypatch.setattr(recover.subprocess, "run", Mock())
    return project


def test_rebuild(prod):
    recover.recover(prod)
    prod.switch.assert_called_once_with(NEW)


@pytest.mark.parametrize("resource", ["container", "volume", "image", "promotion", "issue"])
def test_existing_state_blocks_build(prod, resource):
    if resource == "container":
        prod.compose.return_value = "container"
    elif resource == "volume":
        recover.command.side_effect = ["retail-rca_prod-state"]
    elif resource == "image":
        recover.command.side_effect = ["", OLD]
    elif resource == "promotion":
        recover.releases.return_value["releases"].append({"events": [{"status": "deployed"}]})
    else:
        recover.releases.return_value["issues"].append({"reason": "invalid"})
    with pytest.raises(recover.StartupError):
        recover.recover(prod)
    recover.subprocess.run.assert_not_called()
    prod.switch.assert_not_called()


def test_concurrent_creation_blocks_switch(prod):
    prod.compose.side_effect = ["", "new-container"]
    with pytest.raises(recover.StartupError):
        recover.recover(prod)
    prod.switch.assert_not_called()


def test_missing_volume_with_promoted_image(prod):
    recover.embedded.return_value = [{"program": "correction"}]
    with pytest.raises(recover.StartupError):
        recover.restore_baseline(prod, OLD, True, False, Mock())
    prod.switch.assert_not_called()


def test_auto_recovery_blocks_promotion(prod):
    recover.releases.return_value["releases"] = [{"events": [{"status": "deployed"}]}]
    with pytest.raises(recover.StartupError):
        recover.restore_baseline(prod, OLD, False, False, Mock())
    recover.subprocess.run.assert_not_called()
    prod.switch.assert_not_called()
