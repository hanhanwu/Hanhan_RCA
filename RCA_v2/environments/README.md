# Local repair environments

These templates prepare the directory layout for [Iteration 2](../PLAN.md#iteration-2--continuous-repair-and-prod-releases).
Compose wiring and runtime enforcement of `RETAIL_DEPLOYMENT` come in item 4.
The templates alone do not isolate running processes.

| Local file | Template | Purpose |
| --- | --- | --- |
| `prod.env` | [prod.env.example](prod.env.example) | Simulated PROD with persistent state |
| `sandbox.env` | [sandbox.env.example](sandbox.env.example) | Resettable replay and repair workspace |

Both templates use Parlant development mode to select the simulated retail services.
Keep model settings aligned for replay and provision separate keys and signing secrets.
Leave the real environment files here, outside the [retail-store](../retail-store/) Docker build context.
Git ignores local credentials. The existing single-agent setup still uses its own `retail-store/.env`.

## Run artifacts

The [candidate reader](../retail-store/rca/repairs/candidates.py) reads Step 4 in place.
After the user approves preparation, the workflow will store private artifacts under
`RCA_v2/output/<run-id>/` using the directory names in [runs.py](../retail-store/rca/runs.py).

- `step5_persistent_fixes/` holds candidate implementations and diffs.
- `step6_verification/` holds independent replay and regression results.
- `step7_releases/` holds combined verification and deployment records.
