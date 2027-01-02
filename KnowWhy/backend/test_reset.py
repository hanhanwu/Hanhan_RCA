import fcntl
from unittest.mock import Mock

import pytest

from . import reset as command


BASE, FIRST, CURRENT = ("sha256:" + digit * 64 for digit in "123")


@pytest.fixture
def local(tmp_path, monkeypatch):
    state = tmp_path / ".operator"
    work = tmp_path / "working"
    work.mkdir()
    (work / "evidence").write_text("original")
    (state / "jobs").mkdir(parents=True)
    (state / "jobs" / "result").write_text("test")
    (state / "operator.key").write_text("unchanged")
    prod = Mock()
    prod.current.return_value = CURRENT
    ledger = dict(issues=[], releases=[
        dict(image=CURRENT, baseline=FIRST, events=[
            dict(time="2027-01-02T00:00:00Z", status="deployed")]),
        dict(image=FIRST, baseline=BASE, events=[
            dict(time="2027-01-01T00:00:00Z", status="deployed")]),
    ])
    monkeypatch.setattr(command, "STATE", state)
    monkeypatch.setattr(command, "WORK", work)
    monkeypatch.setattr(command, "ENV", tmp_path)
    monkeypatch.setattr(command, "project", lambda: prod)
    monkeypatch.setattr(command, "releases", lambda: ledger)
    monkeypatch.setattr(command, "embedded", lambda image: [] if image == BASE else [{}])
    return prod


def test_reset_archives_history_and_jobs(local):
    saved = command.reset()
    local.switch.assert_called_once_with(BASE)
    assert (saved / "working/evidence").read_text() == "original"
    assert (saved / "jobs/result").read_text() == "test"
    assert not list(command.WORK.iterdir())
    assert not list((command.STATE / "jobs").iterdir())
    assert (command.STATE / "operator.key").read_text() == "unchanged"
    assert saved.name in (command.STATE / "reset-id.json").read_text()
    local.current.return_value = BASE
    command.releases()["releases"].clear()
    assert command.reset() != saved
    local.switch.assert_called_once_with(BASE)


def test_busy_reset_leaves_history_alone(local):
    with (command.STATE / "operator.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        with pytest.raises(BlockingIOError):
            command.reset()
    local.switch.assert_not_called()
    assert (command.WORK / "evidence").exists()


def test_reset_rejects_unknown_image(local):
    local.current.return_value = "sha256:" + "4" * 64
    with pytest.raises(ValueError, match="outside"):
        command.reset()
    local.switch.assert_not_called()


def test_failed_archive_restores_prod_and_files(local, monkeypatch):
    write = command.write

    def fail_marker(path, data):
        if path.name == "reset-id.json":
            raise OSError("write failed")
        write(path, data)

    monkeypatch.setattr(command, "write", fail_marker)
    with pytest.raises(OSError, match="write failed"):
        command.reset()
    assert [c.args[0] for c in local.switch.call_args_list] == [BASE, CURRENT]
    assert (command.WORK / "evidence").read_text() == "original"
    assert (command.STATE / "jobs/result").read_text() == "test"


def test_reset_command_cleans_after_archive(local, monkeypatch, capsys):
    from . import cleanup

    def cleanup_after_reset():
        assert (command.STATE / "reset-id.json").exists()
        assert not list(command.WORK.iterdir())
        raise OSError("Docker unavailable")

    monkeypatch.setattr(cleanup, "cleanup", cleanup_after_reset)
    command.main()
    assert "Retry with npm run cleanup" in capsys.readouterr().out
    local.switch.assert_called_once_with(BASE)
