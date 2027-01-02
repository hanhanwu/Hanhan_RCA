# Local repair environments

[Iteration 2](../PLAN.md#iteration-2--continuous-repair-and-prod-releases) uses
two containers from one local image. Run the following from `RCA/environments`
with Docker Desktop running and a recent Docker Compose supporting `!reset`.

```sh
docker build -t hanhan-rca:local ../retail-store
export RETAIL_IMAGE="$(docker image inspect hanhan-rca:local --format '{{.Id}}')"
python3 smoke.py
```

To run the release and history unit tests from `RCA/environments`, include
the sibling retail package on the Python import path.

```sh
PYTHONPATH=../retail-store ../retail-store/.venv/bin/python -m pytest -q
```

The smoke check runs the real retail agents with deterministic model replies on
internal networks. It creates temporary credentials, checks both authenticated
agent endpoints, recreates the sandbox and verifies that PROD retained its state.
It removes only its temporary Compose project and volumes.

## Run with live inference

| Local file | Template | Purpose |
| --- | --- | --- |
| `prod.env` | [prod.env.example](prod.env.example) | Simulated PROD with persistent state |
| `sandbox.env` | [sandbox.env.example](sandbox.env.example) | Resettable replay and repair workspace |

Both templates use Parlant development mode to select the simulated retail services.
Keep model settings aligned for replay and provision separate keys and signing secrets.
Leave the real environment files here, outside the [retail-store](../retail-store/) Docker build context.
Git ignores local credentials. The existing single-agent setup still uses its own `retail-store/.env`.

Copy the two examples to the local filenames above. Set the DeepInfra key and
use distinct random values for all authentication fields in each file. Normal
startup uses external inference and may incur charges. Keep the exported image ID
for all commands in this session.

```sh
docker compose up -d --wait
docker compose ps
docker compose up -d --wait --force-recreate sandbox
docker compose down
```

PROD listens on loopback port 8800 and sandbox on 8801. PROD keeps Parlant state
in a named volume. Sandbox state uses temporary memory and resets on stop.
Simulated orders and disputes remain in-process fixtures. The separate sandbox
evidence volume at `/app/output` survives recreation. Avoid `down -v` on this
project because it deletes both evidence and PROD state.

For a Step 1 replay while the agents are running, use
`docker compose run --rm sandbox python -m rca.run`. This uses a fresh container
with the sandbox evidence volume. Local Compose separation is intended for
trusted code and restricted experiments. Live containers have outbound access.
Do not run untrusted generated code here.

## Run artifacts

The [candidate reader](../retail-store/rca/repairs/candidates.py) reads Step 4 in place.
After the user selects eligible programs, the workflow stores private artifacts under
`RCA/output/<run-id>/` using the directory names in [runs.py](../retail-store/rca/runs.py).

- `step5_verification/` holds the original restricted program, checks and replay results.
- `step6_releases/` is reserved for combined verification and deployment records.

## Step 6 — Local release operator

Run these commands from `RCA/retail-store` using the Python environment from
the [retail README](../retail-store/README.md). The operator uses local Docker
and Git permissions. Only trusted local operators should run it. It does not
provide a multi-user authorization service.

### Rehearse without touching the existing PROD service

Use the application comparison directory printed by Step 5B. It must contain
the complete successful sandbox run and link to the selected Step 5 program
checks. To change the selection, repeat Step 5B with the desired records.

```sh
export PYTHONPATH=../environments
docker build -q -t hanhan-rca:step6-local .
BASE=$(docker image inspect hanhan-rca:step6-local --format '{{.Id}}')
.venv/bin/python -m releases rehearse "$APPLICATION_CHECK" --baseline "$BASE" --version v1.0.1
```

The command builds a local program layer, tests the baseline and candidate
without external networking, then exercises promotion and rollback on a
disposable Compose project. It removes that project's containers and volumes,
leaving the local images and evidence under `step6_releases/rehearsals/`.
Rehearsals can use an earlier selection to exercise a newer source snapshot.
They cannot authorize a regular release.

### Prepare and approve a simulated PROD release

Use a clean, committed checkout and start the regular `retail-rca` project
first. Set `BASE` to the running PROD image ID. Repeat Step 5B on that source
revision. Preparation binds the current image ID, Git revision and evidence
hashes to the new check. An old benchmark pass alone is insufficient.

```sh
.venv/bin/python -m releases prepare "$APPLICATION_CHECK" --baseline "$BASE" --version v1.0.1
```

Review the printed version directory's `manifest.json`, `programs.json` and
`checks.json`. Verify the expected baseline, selected scenarios, previously
known failures and candidate image ID. After approval, set `RELEASE` to that
directory and `CANDIDATE` to the reviewed image ID.

```sh
.venv/bin/python -m releases promote "$RELEASE" --approve-image "$CANDIDATE"
```

Promotion serializes changes, rechecks the evidence and current image, creates
a local annotated Git tag such as `retail/v1.0.1`, and replaces only the PROD
container. It checks the authenticated health endpoint and image ID. Failed
deployment triggers an attempt to restore the prior image. Inspect
`deployments.jsonl` for the outcome. Use a new version for each release.
Keep the previous image available locally. Manual rollback requires its ID.

```sh
.venv/bin/python -m releases rollback "$RELEASE" --approve-image "$BASE"
```

After promotion or rollback use `docker compose --env-file .prod-image.env up -d --wait`
from `environments/` with `RETAIL_IMAGE` set and `RETAIL_PROD_IMAGE` unset in the
shell. Omitting the pin on a later Compose restart can reset PROD to the sandbox
image. Rollback keeps the PROD data volume and restores code and programs only.
