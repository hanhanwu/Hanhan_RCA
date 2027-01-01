# Local repair environments

[Iteration 2](../PLAN.md#iteration-2--continuous-repair-and-prod-releases) uses
two containers from one local image. Run the following from `RCA_v2/environments`
with Docker Desktop running and a recent Docker Compose supporting `!reset`.

```sh
docker build -t hanhan-rca:local ../retail-store
export RETAIL_IMAGE="$(docker image inspect hanhan-rca:local --format '{{.Id}}')"
python3 smoke.py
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
After the user approves preparation, the workflow will store private artifacts under
`RCA_v2/output/<run-id>/` using the directory names in [runs.py](../retail-store/rca/runs.py).

- `step5_persistent_fixes/` holds candidate implementations and diffs.
- `step6_verification/` holds independent replay and regression results.
- `step7_releases/` holds combined verification and deployment records.
