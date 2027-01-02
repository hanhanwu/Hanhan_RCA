import fcntl
from unittest.mock import Mock

import pytest

from . import cleanup as clean


def image(name, *layers, tags=()):
    return dict(Id=name, RepoTags=tags, RootFS=dict(Layers=["base", *layers]))


def container(name, project, status, image):
    labels = {"com.docker.compose.project": project, "com.docker.compose.service": "prod"}
    return dict(Id=name, Config=dict(Labels=labels), State=dict(Status=status), Image=image)


@pytest.fixture
def local(tmp_path, monkeypatch):
    monkeypatch.setattr(clean, "STATE", tmp_path)
    monkeypatch.setattr(clean, "ENV", tmp_path)
    monkeypatch.setattr(clean, "WORK", tmp_path / "working")
    monkeypatch.setattr(clean, "project", lambda: Mock(current=lambda: "live"))
    ledger = dict(issues=[], releases=[])
    monkeypatch.setattr(clean, "releases", lambda: ledger)
    monkeypatch.setattr(clean.jobs, "recent", lambda: [])
    test = "retail-check-" + "a" * 12
    busy = "rca-rehearsal-" + "b" * 12
    inventory = {
        "container": [
            container("prod", "retail-rca", "running", "live"),
            container("test", test, "exited", "failed"),
            container("other", "other-app", "exited", "used"),
            container("running", busy, "running", "busy"),
            container("sibling", busy, "exited", "busy"),
        ],
        "image": [
            image("base", tags=["hanhan-rca:knowwhy-local"]),
            image("live", "current"),
            image("busy", "busy"),
            image("used", "other"),
            image("tagged", "other", tags=["example:local"]),
            image("foreign", "not-a-release"),
            image("failed", "failed"),
            image("old", "old", tags=["hanhan-rca:base-" + "a" * 32]),
            image("child", "old", "child"),
        ],
    }
    monkeypatch.setattr(clean, "inventory", inventory.get)
    removed = []

    def docker(kind, action, *args):
        if kind == "buildx":
            assert args[0] == "ls"
            return ""
        if action == "history":
            return "RUN other" if args[-1] == "foreign" else (clean.COPY + "\n") * 2
        assert action == "rm"
        removed.append((kind, *args))

    monkeypatch.setattr(clean, "docker", docker)
    return ledger, removed


def test_cleanup_preview_and_removal(local):
    _, removed = local
    clean.cleanup(dry_run=True)
    assert not removed
    clean.cleanup()
    assert removed == [
        ("container", "test"),
        ("image", "--no-prune", "child"),
        ("image", "--no-prune", "old"),
        ("image", "--no-prune", "failed"),
    ]


def test_protect_pending_and_rollback(local, monkeypatch):
    ledger, _ = local
    ledger["releases"] = [
        dict(run="a", version="1", image="live", baseline="old",
             status="verified", events=[{"status": "deployed"}]),
        dict(run="b", version="2", image="child", baseline="live",
             status="verified", events=[]),
    ]
    build = dict(run="b", version="2", action="build", state="done")
    monkeypatch.setattr(clean.jobs, "recent", lambda: [build])
    assert clean.plan("live")[1] == ["failed"]
    monkeypatch.setattr(clean.jobs, "recent", lambda: [
        dict(run="b", action="verify"), build
    ])
    assert clean.plan("live")[1] == ["child", "failed"]


def test_cleanup_refuses_busy_or_unverified_history(local):
    ledger, removed = local
    with (clean.STATE / "operator.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        with pytest.raises(BlockingIOError):
            clean.cleanup()
    ledger["issues"].append({"rehearsal": False})
    with pytest.raises(ValueError, match="history"):
        clean.cleanup()
    assert not removed


def test_build_history_matching():
    digest = "sha256:" + "a" * 64
    attachment = dict(Type="application/vnd.oci.image.index.v1+json", Digest=digest)
    record = dict(
        CompletedAt="finished", Status="completed", Config={"Network": "none"},
        Materials=[dict(URI="pkg:docker/hanhan-rca@base-" + "b" * 32 + "?platform=linux")],
        Attachments=[attachment],
    )
    assert clean.finished_rca_build(record)
    assert not clean.finished_rca_build(dict(record, CompletedAt=None))
    assert not clean.finished_rca_build(dict(record, Status="running"))
    assert not clean.finished_rca_build(dict(record, Materials=[]))
    assert clean.finished_rca_build(dict(record, Attachments=[]))
    failed = dict(
        CompletedAt="finished", Status="failed", Context=str(clean.STORE),
        VCSRepository="https://github.com/hanhanwu/Hanhan_RCA.git",
    )
    assert clean.finished_rca_build(failed)
    assert not clean.finished_rca_build(dict(failed, VCSRepository="other"))


def test_only_explicit_build_refs_removed(local, monkeypatch):
    import json

    ref = "c" * 25
    removed = []
    monkeypatch.setattr(clean, "plan", lambda _: ([], []))

    def docker(*args):
        assert args[:2] == ("buildx", "history")
        if args[2] == "ls":
            return json.dumps(dict(name="RCA_v2/retail-store", completed_at="done",
                                   ref="builder/node/" + ref))
        if args[2] == "inspect":
            assert args[-1] == ref
            return json.dumps(dict(Ref=ref, Context="RCA_v2/retail-store",
                                   VCSRepository="https://github.com/hanhanwu/Hanhan_RCA.git",
                                   CompletedAt="done", Status="failed"))
        removed.append(args)

    monkeypatch.setattr(clean, "docker", docker)
    clean.cleanup(dry_run=True)
    assert not removed
    clean.cleanup()
    assert removed == [("buildx", "history", "rm", ref)]


def test_stopped_prod_uses_pin(local, monkeypatch):
    prod = Mock()
    prod.current.side_effect = ValueError("No running PROD container")
    monkeypatch.setattr(clean, "project", lambda: prod)
    with pytest.raises(ValueError, match="No running"):
        clean.current_image()
    image_id = "sha256:" + "a" * 64
    (clean.ENV / ".prod-image.env").write_text(f"RETAIL_PROD_IMAGE={image_id}\n")
    assert clean.current_image() == image_id
