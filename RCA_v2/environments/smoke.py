"""Exercise two isolated agents using disposable Docker resources and offline model replies."""
import os
import secrets
import shutil
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main():
    project = "retail-check-" + secrets.token_hex(6)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        shutil.copy(HERE / "compose.yaml", root)
        for role in ("prod", "sandbox"):
            template = (HERE / f"{role}.env.example").read_text()
            values = [line if not line.endswith("=") else line + secrets.token_hex(32)
                      for line in template.splitlines()]
            (root / f"{role}.env").write_text("\n".join(values) + "\n")
        (root / "compose.override.yaml").write_text("""
x-check: &check
  ports: !reset []
  command: ["python", "-c", "from tests.step3_smoke import run_fixture_server; run_fixture_server()"]
services:
  prod: *check
  sandbox: *check
networks:
  prod: {internal: true}
  sandbox: {internal: true}
""")

        def compose(*args):
            return subprocess.run(["docker", "compose", "-p", project, *args], cwd=root,
                                  check=True, text=True, stdout=subprocess.PIPE).stdout.strip()

        def check(role, code):
            compose("exec", "-T", role, "python", "-c",
                    "from pathlib import Path; p=Path('/state/marker'); " + code)

        try:
            compose("up", "-d", "--wait", "--wait-timeout", "120")
            # Both containers must run the exact same baseline.
            for role in ("prod", "sandbox"):
                container = compose("ps", "-q", role)
                image = subprocess.check_output(
                    ["docker", "inspect", "--format", "{{.Image}}", container], text=True
                ).strip()
                assert image == os.environ["RETAIL_IMAGE"]
            prod = compose("ps", "-q", "prod")
            check("prod", "assert not Path('.env').exists(); p.write_text('prod')")
            check("sandbox", "assert not p.exists(); p.write_text('sandbox')")
            compose("up", "-d", "--wait", "--wait-timeout", "120", "--force-recreate", "sandbox")
            check("sandbox", "assert not p.exists()")
            check("prod", "assert p.read_text() == 'prod'")
            assert prod and prod == compose("ps", "-q", "prod")
            print("Both agents healthy. Sandbox reset left PROD unchanged.")
        except subprocess.CalledProcessError:
            print(compose("logs", "--tail", "15"))
            raise
        finally:
            compose("down", "-v")


if __name__ == "__main__":
    main()
