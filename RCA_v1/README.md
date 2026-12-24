# Hanhan_RCA

This project investigates failures in a retail customer-service agent. It traces a reply back to tool calls, data and review decisions, then tests whether a targeted change corrects the defect and restores the intended outcome.

Start with the [nine investigation reports](corrective_action/reports/index.html). Open the HTML locally to explore the five benchmark cases and four evidence variants. The [verification results](resolution_verification/RESULTS.md) distinguish fixture results from checks that still require a live agent or additional data.

| Layer | What to inspect |
| --- | --- |
| 1. [Execution graph](execution_graph/README.md) | Recorded events, dependencies and trace playback |
| 2. [Failure detection](failure_detection/README.md) | Expected behavior, observed failures and task outcomes |
| 3. [Root cause inference](root_cause_inference/README.md) | [Interactive graphs](root_cause_inference/demo/index.html) with competing explanations and evidence |
| 4. [Corrective action](corrective_action/README.md) | Correction trials and evidence for causal contributions |
| 5. [Resolution verification](resolution_verification/README.md) | Fixes, mitigations, regression checks and remaining risks |

See the [project plan](CONTEXT/PLAN_V1.md) for design decisions, acceptance criteria and planned work. Published reports can be read offline. Rebuilding them requires the local benchmark bundle and cached model responses.

## Run tests

After [setting up the execution graph environment](execution_graph/README.md#run-locally) and installing the [Layer 2](failure_detection/requirements.txt) and [Layer 3](root_cause_inference/requirements.txt) dependencies, run these commands from the repository root with pytest installed.

```sh
execution_graph/.venv/bin/python -m pytest -q failure_detection root_cause_inference corrective_action resolution_verification
(cd execution_graph/retail-store && ../.venv/bin/python -m pytest -q)
```
