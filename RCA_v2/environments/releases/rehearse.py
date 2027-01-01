"""Verify promotion and rollback on a temporary, offline Compose project."""
import secrets
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

from .deploy import Project, promote, rollback
from .prepare import HERE, require, runs


def exercise(folder):
    meta = runs.read(folder / "manifest.json")
    require(meta["rehearsal"] is True and meta["status"] == "verified", "Need a verified rehearsal")
    with TemporaryDirectory() as directory:
        root = Path(directory)
        project = Project(root, "rca-rehearsal-" + secrets.token_hex(6), meta["baseline"])
        shutil.copy(HERE.parent / "compose.yaml", root)
        for role in ("prod", "sandbox"):
            lines = (HERE.parent / f"{role}.env.example").read_text().splitlines()
            (root / f"{role}.env").write_text("\n".join(
                line + secrets.token_hex(32) if line.endswith("=") else line for line in lines) + "\n")
        (root / "compose.override.yaml").write_text("""
services:
  prod:
    ports: !reset []
    command: ["python", "-c", "from tests.step3_smoke import run_fixture_server; run_fixture_server()"]
networks:
  prod: {internal: true}
""")
        try:
            project.switch(meta["baseline"])
            project.compose("exec", "-T", "prod", "touch", "/state/release-marker")
            promote(project, folder, meta["image"], rehearsal=True)
            project.compose("exec", "-T", "prod", "test", "-f", "/state/release-marker")
            rollback(project, folder, meta["baseline"])
            project.compose("exec", "-T", "prod", "test", "-f", "/state/release-marker")
            print("Promotion and rollback passed. PROD volume marker survived.")
        finally:
            project.compose("down", "-v")
