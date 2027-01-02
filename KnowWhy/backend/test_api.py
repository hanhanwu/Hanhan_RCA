from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from . import ARCHIVE, jobs, serve, workflow


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(jobs, "STATE", tmp_path)
    monkeypatch.setattr(jobs, "JOBS", tmp_path / "jobs")
    return TestClient(serve.app, headers={"Authorization": "Bearer " + serve.TOKEN})


def test_auth(client):
    assert TestClient(serve.app).get("/api/runs").status_code == 401
    assert client.get("/api/agents").status_code == 200
    assert (
        client.post(
            "/api/runs", headers={"origin": "https://invalid.example"}, json={}
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/runs", json={"request_id": str(uuid4()), "command": "bad"}
        ).status_code
        == 422
    )
    assert client.get("/api/fixes", params={"run": "../"}).status_code == 404


def test_recorded(client):
    if not workflow.experiment(ARCHIVE).is_dir():
        pytest.skip("Requires the local Model 4 evidence")
    run = ARCHIVE.name
    rows = client.get(f"/api/runs/{run}/scenarios").json()
    assert len(rows) == 11
    assert len([r for r in rows if r["fix"]]) == 8
    assert not rows[5]["fix"]
    assert (
        client.post(
            f"/api/runs/{run}/retry",
            json={"scenario": "execution_06", "request_id": str(uuid4())},
        ).status_code
        == 409
    )
    ids = [rows[1]["fix"]["id"]] * 2
    assert (
        client.post(
            "/api/fixes/prepare",
            json={"run": run, "ids": ids, "request_id": str(uuid4())},
        ).status_code
        == 409
    )


def test_approval_and_events(client):
    job = uuid4().hex
    path = jobs.JOBS / job
    path.mkdir(parents=True)
    image = "sha256:" + "0" * 64
    req = str(uuid4())
    workflow.write(path / "request.json", {"request_id": req})
    workflow.write(
        path / "status.json",
        {"run": ARCHIVE.name, "state": "done", "action": "build", "image": image},
    )
    assert client.post("/api/runs", json={"request_id": req}).status_code == 409
    assert (
        client.post(
            f"/api/releases/{job}/approve",
            json={"request_id": req, "image": image[:-1] + "1"},
        ).status_code
        == 409
    )
    assert (
        client.post(
            f"/api/releases/{job}/approve",
            json={"request_id": str(uuid4()), "image": image},
        ).status_code
        == 409
    )
    assert "data: " in client.get(f"/api/runs/{ARCHIVE.name}/events?job={job}").text
    assert client.get(f"/api/runs/other/events?job={job}").status_code == 404


def test_superseded_candidate(client, monkeypatch, tmp_path):
    run = "2027-01-01T00-00-00.000000Z"
    monkeypatch.setattr(jobs, "WORK", tmp_path)
    (tmp_path / run).mkdir()
    image = "sha256:" + "a" * 64
    candidate = uuid4().hex
    rows = [
        {"id": uuid4().hex, "action": "verify", "run": run, "state": "running"},
        {
            "id": candidate,
            "action": "build",
            "run": run,
            "state": "done",
            "image": image,
        },
    ]
    monkeypatch.setattr(jobs, "recent", lambda run=None: rows)
    folder = jobs.JOBS / candidate
    folder.mkdir(parents=True)
    workflow.write(folder / "status.json", rows[1])
    assert client.get("/api/jobs").json()[1]["superseded"]
    assert (
        client.post(
            f"/api/releases/{candidate}/approve",
            json={"request_id": str(uuid4()), "image": image},
        ).status_code
        == 409
    )


def test_retry_only_ranks_unused_locations(tmp_path, monkeypatch):
    from rca import localize

    key = "execution_02"
    (tmp_path / key).mkdir()
    events = {name: {"stage": name} for name in ["Request", "Draft", "a", "b", "c"]}
    source = {"suspects": [{"location": "Draft"}], "events": events, "expected": "test"}
    monkeypatch.setattr(workflow.runs, "rankings", lambda out: tmp_path)
    workflow.write(tmp_path / (key + ".json"), source)
    previous = {"passed": False}
    monkeypatch.setattr(
        workflow,
        "history",
        lambda *args: ({"attempts": {"1": previous}}, [source["suspects"]]),
    )
    monkeypatch.setattr(localize, "revisit", lambda prior, *args: prior["candidates"])
    assert workflow.retry_ranking(tmp_path, key, "test", "test") == 2
    assert workflow.read(tmp_path / key / "iteration_02" / "localization.json")[
        "candidates"
    ] == ["a", "b", "c"]
    previous["passed"] = True
    with pytest.raises(ValueError, match="Fix already passed"):
        workflow.retry_ranking(tmp_path, key, "test", "test")


def test_local_browser_session(tmp_path, monkeypatch):
    monkeypatch.setattr(serve, "UI", tmp_path)
    (tmp_path / "dist").mkdir()
    (tmp_path / "dist/index.html").write_text("<title>KnowWhy</title>")
    client = TestClient(serve.app)
    response = client.get("/live")
    assert "HttpOnly" in response.headers["set-cookie"]
    assert client.get("/api/agents").status_code == 401
    headers = {"X-KnowWhy": "local", "sec-fetch-site": "same-origin"}
    assert client.get("/api/agents", headers=headers).status_code == 200
    assert (
        client.get(
            "/api/agents", headers={**headers, "sec-fetch-site": "cross-site"}
        ).status_code
        == 401
    )
    assert (
        client.get(
            "/api/agents", headers={**headers, "Origin": "https://invalid.example"}
        ).status_code
        == 403
    )


def test_failed_build_preserves_selection(client, tmp_path, monkeypatch):
    run = "2027-01-01T00-00-00.000000Z"
    monkeypatch.setattr(jobs, "WORK", tmp_path)
    (tmp_path / run).mkdir()
    job = uuid4().hex
    dest = jobs.JOBS / job
    dest.mkdir(parents=True)
    ids = ["execution_02/attempt_1", "execution_03/attempt_1"]
    workflow.write(
        dest / "status.json",
        {"action": "build", "run": run, "id": job, "state": "failed"},
    )
    workflow.write(
        dest / "request.json",
        {"ids": ids, "baseline": "image", "verification": "check"},
    )
    assert client.get("/api/jobs/" + job).json()["ids"] == ids


def test_verification_reports_out_of_order_and_preserves_selection(
    monkeypatch, tmp_path
):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    unblock = Event()
    updates = []

    def check(root, attempt, fixtures):
        if attempt == "first":
            assert unblock.wait(timeout=5)
        return {"id": attempt, "status": "benchmark_passed"}

    def emit(message, **update):
        updates.append(update)
        if update["count"] == 1:
            unblock.set()

    monkeypatch.setattr(workflow, "ProcessPoolExecutor", lambda **kw: ThreadPoolExecutor(max_workers=2))
    monkeypatch.setattr(workflow, "worker_limit", lambda: 2)
    monkeypatch.setattr(workflow, "validate_selection", lambda *_: None)
    monkeypatch.setattr(workflow, "check_one", check)
    rows = workflow.check(tmp_path, ["first", "second"], emit)
    assert updates[1]["verifying"] == ["first"]
    assert updates[1]["checks"][0]["id"] == "second"
    assert updates[-1]["count"] == 2
    assert [row["id"] for row in rows] == ["first", "second"]


def test_verify_blocks_incompatible_runtime(tmp_path, monkeypatch):
    workflow.write(tmp_path / "manifest.json", {"status": "benchmark_passed"})
    monkeypatch.setattr(workflow, "verify", lambda *_: tmp_path)

    def incompatible(*args):
        raise ValueError("Incompatible runtime projection")

    monkeypatch.setattr(workflow.application, "selected", incompatible)
    result = workflow.check_one(tmp_path, "execution_05/attempt_1", None)
    assert result["status"] == "blocked"
    assert "runtime" in result["reason"]
