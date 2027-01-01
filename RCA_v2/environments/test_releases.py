from unittest.mock import Mock

import pytest

from releases import deploy, prepare

BASE = "sha256:" + "a" * 64
IMAGE = "sha256:" + "b" * 64


@pytest.fixture
def simulation(tmp_path, monkeypatch):
    project = deploy.Project(tmp_path, "test", BASE)
    project.current = Mock(return_value=BASE)
    project.switch = Mock()
    checks = {"after": {"programs": []}}
    meta = dict(status="verified", version="v1.0.1", rehearsal=True, image=IMAGE, baseline=BASE,
                source={}, git_commit="test", programs_digest=deploy.digest([]),
                checks_digest=deploy.digest(checks))
    monkeypatch.setattr(deploy, "command", lambda *a: "test")
    monkeypatch.setattr(deploy, "fingerprint", lambda: {})
    for name, value in [("checks", checks), ("programs", []), ("manifest", meta)]:
        deploy.runs.write(tmp_path / f"{name}.json", value)
    return project


def test_stale_prod(simulation, tmp_path):
    simulation.current.return_value = IMAGE
    with pytest.raises(ValueError, match="Stale"):
        deploy.promote(simulation, tmp_path, IMAGE, rehearsal=True)
    simulation.switch.assert_not_called()


def test_wrong_image_and_tampering(simulation, tmp_path):
    with pytest.raises(ValueError, match="Approval"):
        deploy.promote(simulation, tmp_path, BASE, rehearsal=True)
    deploy.runs.write(tmp_path / "programs.json", ["changed"])
    with pytest.raises(ValueError, match="programs"):
        deploy.promote(simulation, tmp_path, IMAGE, rehearsal=True)
    simulation.switch.assert_not_called()


def test_auto_restore(simulation, tmp_path):
    simulation.switch.side_effect = [RuntimeError("unhealthy"), None]
    with pytest.raises(RuntimeError, match="unhealthy"):
        deploy.promote(simulation, tmp_path, IMAGE, rehearsal=True)
    assert [call.args for call in simulation.switch.call_args_list] == [(IMAGE,), (BASE,)]
    assert "restored" in (tmp_path / "deployments.jsonl").read_text()


def test_serialized(simulation, tmp_path):
    with deploy.lock(tmp_path), pytest.raises(BlockingIOError):
        deploy.promote(simulation, tmp_path, IMAGE, rehearsal=True)


def test_rehearsal_cannot_promote_to_prod(simulation, tmp_path):
    with pytest.raises(ValueError, match="scope"):
        deploy.validate(tmp_path, IMAGE, False)


def test_incomplete_suite_rejected():
    with pytest.raises(ValueError, match="Incomplete"):
        prepare.evaluate({}, {}, {"execution_02"})


def test_rollback_requires_current_release_and_previous_id(simulation, tmp_path):
    with pytest.raises(ValueError, match="Current image"):
        deploy.rollback(simulation, tmp_path, BASE)
    simulation.current.return_value = IMAGE
    with pytest.raises(ValueError, match="Rollback image"):
        deploy.rollback(simulation, tmp_path, IMAGE)
    deploy.rollback(simulation, tmp_path, BASE)
    simulation.switch.assert_called_once_with(BASE)


def test_failed_auto_restore_keeps_audit_record(simulation, tmp_path):
    simulation.switch.side_effect = RuntimeError("offline")
    with pytest.raises(RuntimeError):
        deploy.promote(simulation, tmp_path, IMAGE, rehearsal=True)
    assert "rollback_failed" in (tmp_path / "deployments.jsonl").read_text()


def test_no_tag_or_switch_without_current_git_revision(simulation, tmp_path, monkeypatch):
    monkeypatch.setattr(deploy, "command", lambda *args: "different")
    with pytest.raises(ValueError, match="commit"):
        deploy.promote(simulation, tmp_path, IMAGE, rehearsal=True)
    simulation.switch.assert_not_called()
