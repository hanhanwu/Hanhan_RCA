"""Run from KnowWhy with the retail-store Python environment."""

import argparse
import asyncio
import fcntl
import json
import os
import secrets
import webbrowser
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import ARCHIVE, STATE, UI, WORK, jobs, workflow

from .readiness import StartupError

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"]
)
TOKEN = secrets.token_urlsafe(32)
SESSION = secrets.token_urlsafe(32)


def operator(request: Request):
    browser = (
        request.headers.get("X-KnowWhy") == "local"
        and request.headers.get("sec-fetch-site") == "same-origin"
        and secrets.compare_digest(
            request.cookies.get("kw_session", "").encode(), SESSION.encode()
        )
    )
    if not browser and not secrets.compare_digest(
        request.headers.get("Authorization", "").encode(), ("Bearer " + TOKEN).encode()
    ):
        raise HTTPException(401, "Operator key required")
    origin = request.headers.get("origin")
    if origin and origin != str(request.base_url).rstrip("/"):
        raise HTTPException(403, "Same-origin requests only")


api = APIRouter(prefix="/api", dependencies=[Depends(operator)])


class Command(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: UUID


class Retry(Command):
    scenario: str = Field(pattern=r"^execution_(0[1-9]|1[01])$")


class Selection(Command):
    run: str
    ids: list[Annotated[str, Field(max_length=96)]] = Field(min_length=1, max_length=11)


class Build(Selection):
    verification: str
    baseline: str = Field(pattern="^sha256:[a-f0-9]{64}$")


class Approval(Command):
    image: str = Field(pattern="^sha256:[a-f0-9]{64}$")


def submit(action, run, body, **extra):
    try:
        return jobs.start(action, run, dict(body.model_dump(mode="json"), **extra))
    except BlockingIOError:
        raise HTTPException(409, "An operation is running")
    except (ValueError, KeyError, OSError):
        raise HTTPException(409, "Invalid, duplicate or unavailable operation")


def root(run):
    try:
        return jobs.root_for(run)
    except ValueError:
        raise HTTPException(404, "Unknown run")


@api.get("/agents")
def agents():
    return [{"id": "retail", "name": "Retail Support Agent"}]


@api.get("/production")
def production():
    return workflow.production()


@api.get("/runs")
def runs():
    return [
        p.name
        for p in sorted(WORK.glob("20*/"), reverse=True)
        if (
            p / workflow.runs.LOCALIZATION / workflow.LOCALIZER / "manifest.json"
        ).exists()
    ] + ([ARCHIVE.name] if workflow.experiment(ARCHIVE).is_dir() else [])


@api.post("/runs")
def investigate(body: Command):
    return submit("detect", None, body)


@api.get("/runs/{run}")
def run_status(run: str):
    folder = root(run)
    manifest = workflow.experiment(folder) / "manifest.json"
    return {
        "run": run,
        "benchmark": folder == ARCHIVE,
        "attempted": manifest.exists()
        and workflow.read(manifest).get("complete", False),
    }


@api.get("/runs/{run}/scenarios")
def scenarios(run: str):
    try:
        return workflow.scenarios(root(run))
    except (ValueError, KeyError, OSError):
        raise HTTPException(409, "Scenario evidence is incomplete")


@api.post("/runs/{run}/attempts")
def attempts(run: str, body: Command):
    return submit("attempts", run, body)


@api.post("/runs/{run}/retry")
def retry(run: str, body: Retry):
    return submit("retry", run, body)


@api.get("/fixes")
def fixes(run: str):
    return list(workflow.fixes(root(run)).values())


@api.post("/fixes/prepare")
def verify(body: Selection):
    return submit("verify", body.run, body)


@api.get("/releases")
def releases():
    ledger = workflow.releases()
    index = {
        (r["run"], r["version"]): r["id"]
        for r in jobs.recent()
        if r["action"] == "build" and r["state"] == "done"
    }
    for release in ledger["releases"]:
        release["candidate"] = index.get((release["run"], release["version"]))
    ledger["releases"].sort(key=lambda r: r["version"], reverse=True)
    return ledger


@api.post("/releases/prepare")
def build(body: Build):
    return submit("build", body.run, body)


@api.get("/jobs")
def latest():
    rows = jobs.recent()
    seen = set()
    for row in rows:
        if row["action"] in {"attempts", "retry", "verify", "build"}:
            row["superseded"] = row["run"] in seen
            seen.add(row["run"])
    return rows[:30]


def operation(job):
    try:
        return jobs.snapshot(job)
    except (ValueError, OSError):
        raise HTTPException(404, "Unknown operation")


@api.get("/jobs/{job}")
def status(job: str):
    return operation(job)


@api.get("/runs/{run}/events")
async def events(run: str, job: str):
    if operation(job)["run"] != run:
        raise HTTPException(404, "Operation does not belong to this run")

    async def stream():
        last = None
        while True:
            row = operation(job)
            if row != last:
                yield "data: " + json.dumps(row) + "\n\n"
                last = row
            if row["state"] != "running":
                return
            await asyncio.sleep(0.4)

    return StreamingResponse(
        stream(), media_type="text/event-stream", headers={"Cache-Control": "no-store"}
    )


@api.get("/releases/{candidate}")
def release(candidate: str):
    row = operation(candidate)
    if row["action"] != "build":
        raise HTTPException(404, "Unknown release")
    return row


def authorize(candidate, body, action):
    row = release(candidate)
    expected = row.get("baseline" if action == "rollback" else "image")
    if row["state"] != "done" or expected != body.image:
        raise HTTPException(409, "Approval does not match the reviewed image")
    return submit(action, row["run"], body, candidate=candidate)


@api.post("/releases/{candidate}/approve")
def approve(candidate: str, body: Approval):
    return authorize(candidate, body, "approve")


@api.post("/releases/{candidate}/rollback")
def rollback(candidate: str, body: Approval):
    return authorize(candidate, body, "rollback")


app.include_router(api)


@app.get("/live")
def live():
    response = FileResponse(
        UI / "dist/index.html",
        headers={
            "Cache-Control": "no-store",
            "X-Frame-Options": "DENY",
            "Content-Security-Policy": "frame-ancestors 'none'",
        },
    )
    response.set_cookie(
        "kw_session", SESSION, httponly=True, samesite="strict", path="/api"
    )
    return response


app.mount("/", StaticFiles(directory=UI / "dist", html=True, check_dir=False))


if __name__ == "__main__":
    import uvicorn

    parser = argparse.ArgumentParser()
    parser.add_argument("--host", choices=["127.0.0.1"], default="127.0.0.1")
    parser.add_argument("--open", action="store_true")
    args = parser.parse_args()
    url = "http://127.0.0.1:8787/live"
    os.umask(0o077)
    STATE.mkdir(exist_ok=True, mode=0o700)
    reuse_server = False
    server_lock = (STATE / "server.lock").open("a")
    try:
        fcntl.flock(server_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        if not args.open:
            raise SystemExit("KnowWhy is already running") from None
        reuse_server = True
    print("Checking local PROD", flush=True)
    try:
        workflow.ensure_production(workflow.project(), lambda msg: print(msg, flush=True))
    except StartupError as exc:
        raise SystemExit(str(exc)) from None
    if reuse_server:
        webbrowser.open(url)
        raise SystemExit(0)
    (STATE / "operator.key").write_text(TOKEN)
    print("KnowWhy", url, flush=True)

    class LocalServer(uvicorn.Server):
        async def startup(self, sockets=None):
            await super().startup(sockets)
            if self.started and args.open:
                await asyncio.to_thread(webbrowser.open, url)

    LocalServer(uvicorn.Config(app, host=args.host, port=8787, access_log=False)).run()
