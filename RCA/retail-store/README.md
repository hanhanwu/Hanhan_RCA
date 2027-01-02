# Homeware Support

Run the Parlant retail agent and collect [RCA benchmark](../PLAN.md) traces from this directory. The agent uses simulated order and dispute services, local shipping and return policies, and customer delivery preferences. Production API clients are placeholders.

## Setup

Use Python 3.13. On a fresh checkout, create the local environment and install dependencies.

```sh
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

## Step 1 execution traces

Run the 11 scenarios through the local Parlant engine with controlled model responses.
Keep Python files under tests unchanged during capture because Parlant watches them for hot reload.

```sh
.venv/bin/python -m pytest -q
.venv/bin/python -m rca.run
```

Each run creates `../output/<run_id>/` using a UTC timestamp. The command prints the path to its `step1_execution_traces/` folder.
Use `.venv/bin/python -m rca.run --resume ROOT` to continue an interrupted capture with unchanged fixtures. Use `.venv/bin/python -m rca.run --reuse ROOT` to copy a complete capture into a new run. In both commands, ROOT is the existing run directory above the step folders.
Open `manifest.json` and check that `complete` is true before comparing executions.
This flag describes collection only. The command exits with an error if fixture verification fails.

- `executions/` contains ordered turns. Session IDs distinguish follow-ups from new sessions. Each turn records observed replies, terminal status and tool or memory observations. A ready session can still contain a wrong answer.
- `timeline` orders events by timestamp and model calls by start time. Observation indexes and raw span event indexes start at zero. Match a span ID in the linked raw trace to inspect full model inputs.
- `traces/` contains one JSON file per execution starting in schema version 2. Follow the manifest or turn’s `raw_trace` path and match the one-based `turn_id` in `turns`. Each entry preserves the session ID, trace ID and original `spans` array. Keep the run local because traces and server logs may include customer data.
- `ground_truth.json` maps neutral IDs to scenario names, injected causes and fixture checks. Exclude it and `server.log` from RCA inputs. A verified fixture can intentionally produce a wrong answer.

### Step 2 evaluation references

Step 1 writes two evaluation-only files beside `ground_truth.json` from the labels in `tests/step2_references.py`. Neither file is listed as detector input. Review the labels when changing a fixture.

- `step2_deterministic_ground_truth.json` contains `expected_checks` per turn. Arrays preserve occurrence order, including rejected and accepted drafts. An implicit follow-up has no explicit order ID check. A timeout has no successful payload to compare. A missing model payload fails its own check and leaves the response weekday unverifiable.
- `step2_lm_judge_ground_truth.json` contains one status per criterion in `expected_judgments`. Judge prompt v2 scores `intent_understanding` on the requested action, target and constraints, independently of task completion. Selecting the wrong order fails this check. A correctly targeted lookup that times out passes it. Historical v1 reports use the archived `step2_lm_judge_ground_truth_v1.json` when present. These labels use known scenario facts, even when the judge cannot independently establish them. A stale fee can follow the supplied document while giving the wrong answer. In scenarios 06 and 07, abstaining without mentioning the Thursday estimate in the model’s open-order context fails response correctness. The agent could report the recorded estimate while explaining that a fresh lookup was unavailable. Recovery requires correction of the error before responding.

### Reading schema version 4

Schema 4 removes `expected_outcome`. Reference replies live only in `ground_truth.json` for evaluation. For detection, load only the execution and trace JSON files listed in the manifest. Exclude walkthroughs and scenario definitions. Each turn keeps its timeline, references and observed outcome. It also includes the following fields.

- `operations` uses the same zero-based order as the raw turn’s `spans`. Match by span ID. A parent with an ID and a null index lies outside the capture. Child indexes refer to the same turn. Span durations are inclusive and may overlap.
- `purpose` is inferred from the span, events, parent or model output. `source` describes a manually inspected emission site in Parlant 4.0.9 or a local handler. Tool handlers are listed separately. These references are version-specific and are not runtime stack frames.
- SHA-256 fingerprints use compact UTF-8 JSON with sorted object keys. Model input covers recorded messages, tools, tool choice, streaming flag and model. Model output covers recorded choices. Other hashes cover selected event data, excluding tool call IDs from results and sorting component references. Equal fingerprints establish equality of the recorded projection only. Missing data stays null.
- `rule_lifecycle` preserves repeated load, rank and selection events. `runtime_decisions` links effort, review and compaction events to raw span and event indexes. Trigger rule IDs are observed. Prompt associations are inferred only for unique matches.
- `resource_usage` totals model counters once per completion. A missing value in any call makes its total unknown. Fixture token counts are simulated. Costs, cache hits and retries stay null when unreported.
- `execution_summary` gives the elapsed envelope across all recorded spans and an engine span index. This differs from the engine’s own duration. Component-loading spans measure recording overhead. They do not time storage queries.

## Step 2 failure detection

Run `.venv/bin/python -m rca.detection.run` from this directory. The newest Step 1 run must be complete and use schema 4. The runner loads only manifest-listed execution JSON and rejects known evaluation fields.

This command makes paid live calls using `LLM_MODEL` and `DEEPINFRA_API_KEY`. Use it only with records approved for DeepInfra. Each request includes one execution's tasks, replies and selected timeline evidence such as orders, tool messages, preferences, policies and reviews. The judge receives no deterministic results.

Open `../output/<run_id>/step2_failure_detection/`. Check `manifest.json` for completion, errors, model settings and per-request token usage. Match the same filename in `deterministic/` and `lm_judge/`. Evidence paths use zero-based indexes in the source execution. The runner records detector errors in the manifest separately from failed checks.

The deterministic checks compare explicit order IDs, tool outcomes and payloads, delivery weekdays, acknowledged memory writes and later reads, draft reviews and final emission. A matching weekday establishes consistency with the tool result only. No evaluation labels or aggregate scores are generated.

Run `.venv/bin/python -m rca.report` after detection to generate `report.html` in the newest Step 2 run. Pass the Step 2 directory to select an older run. This offline evaluation uses the linked Step 1 references. Red detector cells show actual failures. Counts include repeated checks. The recovery filter includes scenarios where either detector reported recovery.

## Run one experiment across Steps 2–4

Set `ROOT` to the parent of the Step 1 directory printed above. Detection, localization and correction can incur API charges. The following commands select a specific capture and use Model 1.

```sh
ROOT="../output/<run_id>"
.venv/bin/python -m rca.detection.run "$ROOT"
.venv/bin/python -m rca.report "$ROOT/step2_failure_detection"
.venv/bin/python -m rca.localize "$ROOT/step2_failure_detection/manifest.json"
.venv/bin/python -m rca.localization_report "$ROOT/step3_fault_localization/model1_llm"
.venv/bin/python -m rca.experiments.propose --root "$ROOT" --localizer model1_llm
```

Follow the [Step 4 commands](rca/experiments/__init__.py) using the printed model directory as RUN. Rerun interrupted detection or localization commands to skip saved results. Resume proposal generation with the existing Step 4 directory as the positional argument. Completed detection and localization runs are protected from overwrite.

### Model 2 trace comparison

After Step 1, run the following command with the same run root. Include Step 2 results for combined latency. The cost comparison uses Step 3 alone.

```sh
.venv/bin/python -m rca.trace_compare "$ROOT"
```

Open `$ROOT/step3_fault_localization/model2_trace_comparison/report.html`. The layout and event IDs match the Model 1 report. Use a fresh run for another measurement. The command protects existing output from overwrite.

- By default, ranking uses only the observed execution. To supply history, repeat `--success /path/to/execution.json` for verified successful Step 1 executions from a compatible application version outside the benchmark run. No controls are generated.

### Review shared Step 3 anomalies

The capture CLI saves one row per execution in
`step3_fault_localization/shared_anomalies/anomalies.jsonl`, including empty lists. To backfill
an existing run from its Step 1 records, run `python -m rca.anomalies <run-root>`.
Model 2 also fills this cache when needed. Bump `VERSION` in `rca/anomalies.py`
when extraction rules change. A changed version or changed request/event content
recomputes affected rows and atomically replaces the file.

The manifest counts observations before ranking. Multiple features may point to
one event. Count each feature once per execution for statistical analysis.
A rejected draft can retain a contradiction even after recovery. Model 2 skips
these rejected rows and uses the stored factors to score other candidates.
Comparisons against optional historical peers are computed separately by Model 2.
The files contain trace evidence and follow the existing local-only output rules.

### Read a reference run

Run `python -m rca.reference --version v1` to create or resume a local reference run.
Individual checkpoints remain until the complete run passes verification.
Use the following from `retail-store` to read an execution and its first turn’s spans.
The original `raw_trace` string serves as a lookup key inside the consolidated file.

```python
from pathlib import Path
from rca.jsonl import read

root = Path("../reference_data/v1")
execution = next(r for r in read(root / "executions.jsonl") if r["execution_id"] == "ref_00_06")
key = execution["turns"][0]["raw_trace"]
spans = next(r["spans"] for r in read(root / "traces.jsonl") if r["raw_trace"] == key)
features = next(r["anomalies"] for r in read(root / "anomalies.jsonl")
                if r["execution_id"] == execution["execution_id"])
```

### Model 3 · Ochiai benchmark

With Step 2 complete and the frozen reference data available, fit the feature scores and check for overlap between the reference and benchmark executions.

```sh
.venv/bin/python -m rca.statistical "$ROOT" --reference ../reference_data/v1
```

Open `statistics.json`, the per-execution rankings and `report.html` in
`$ROOT/step3_fault_localization/model3_statistical/`. For Step 4, follow the
[independent benchmark](#independent-top-1-and-top-3-benchmark) with `METHOD=model3_statistical`.

### Model 4 · LambdaMART localization

Install the updated requirements in the project environment. On macOS, the
LightGBM wheel also needs OpenMP (`brew install libomp`). Choose a completed
capture with Step 2 results and no existing Model 4 output.

```sh
.venv/bin/python -m rca.lambdamart "$ROOT" --reference ../reference_data/v1
```

In `step3_fault_localization/model4_lambdamart/`, open `report.html` for the
rankings, `statistics.json` for family validation and feature gain, and
`model.txt` for the serialized LightGBM booster. The reference labels are
fixture interventions. Each validation hit means at least one labeled event
appears in the specified ranks. Step 4 separately tests actual corrections.

After localization, run the [independent benchmark](#independent-top-1-and-top-3-benchmark)
with `METHOD=model4_lambdamart`. The Step 4 report is in
`$ROOT/step4_iterative_experiments/model4_lambdamart/report.html`.
Compare the four models in the [benchmark summary](../PLAN.md)
or inspect the `comparison` object in the run’s local `metrics.json`.

### Independent Top-1 and Top-3 benchmark

Each localizer needs its own Step 4 proposals, replays and evaluation, even when two models select the same event. Set `ROOT` to the shared run directory and choose a completed localizer with no existing Step 4 output. Set `METHOD` to `model1_llm`, `model2_trace_comparison`, `model3_statistical` or `model4_lambdamart`. Proposal generation, audits and fidelity checks can incur API charges.

```sh
METHOD=model4_lambdamart
RUN="$ROOT/step4_iterative_experiments/$METHOD"
.venv/bin/python -m rca.experiments.propose --root "$ROOT" --localizer "$METHOD" --benchmark
.venv/bin/python -m rca.experiments.capture "$RUN"
.venv/bin/python -m rca.experiments.capture "$RUN" --regression
.venv/bin/python -m rca.experiments.audit "$RUN"
.venv/bin/python -m rca.experiments.fidelity "$RUN"
.venv/bin/python -m rca.experiments.report "$RUN"
```

The benchmark evaluates every available initial location, up to three per failed execution. Each correction runs independently even after a clean pass. The report shows the original workflow and all attempts side by side. Only exact replies advance to healthy controls.

Top-1 counts a clean first pass. Top-3 counts a scenario once if any available attempt passes cleanly. Both divide by all failed executions. Recoveries and abstentions earn no credit. Missing results keep the affected metric unknown until all requested attempts finish. Later localization rounds are excluded.

To expand an existing first-attempt run, replace the proposal command above with `.venv/bin/python -m rca.experiments.propose "$RUN"`. This retains the frozen proposals and generates the remaining ones. Continue with capture through reporting as above.

### Local measurements

Each step writes `metrics.json` in its output directory. Steps 3 and 4 use a separate directory per model. Each execution lists operations, durations, usage and cost sources. Step 4 groups attempt operations separately from shared work such as the baseline and final assessment. The run-level `metrics.json` summarizes all steps and compares models on the same failed executions. Rates are fractions between 0 and 1.

Comparison latency sums active work in Steps 2 and 3, excluding gaps between commands. Comparison cost averages only Step 3 API charges across failed executions. All steps still record their own costs. API costs use returned usage charges or estimates. For calls without either, set the environment variable `RCA_PRICES_USD_PER_MILLION` to a JSON object keyed by the full model name with numeric `input` and `output` rates in USD per million tokens. Simulated fixture calls cost zero. Unknown values are `null`. Only retries visible to the runner can be counted individually.

Git includes the run manifest and HTML reports. Raw records, step manifests, metrics and logs stay local. A checkout with reports alone requires a fresh capture to run the pipeline.

## Original fixture verification

```sh
.venv/bin/python -m tests.step4_rca --output parlant-data/run-001
```

Choose a new output directory for each run. The 11 original scenarios use the real Parlant engine with controlled model responses and test credentials. The runner checks that the intended behavior occurred, including deliberately wrong responses. Passing these checks means the scenarios reproduced successfully.

The output includes raw traces under `traces/`, a server log, and `scenarios.json`. Keep these files local. The scenario metadata includes expected causes and answers, so keep it separate from inputs to the RCA agent.

## Run a live conversation

Set `DEEPINFRA_API_KEY` (or `deepinfra_api_key`) and `LLM_MODEL` in the repository root `.env`. For a fresh checkout, use [.env.example](.env.example) to create a local `.env` here with development settings and three independent random authentication secrets. Leave model overrides unset to use the root settings.

```sh
RETAIL_TRACE=1 .venv/bin/python main.py
```

Open [the chat](http://localhost:8800/chat). Guests need a signed customer token to access orders. For an authenticated order lookup, run `.venv/bin/python -m tests.step2_smoke` in another terminal from this directory. Live requests use the configured model and may incur charges.

## Step 5 — Verify selected Step 4 programs

Run from this directory with the local Model 4 evidence. HTML reports alone are insufficient.
Select explicit attempts from a completed run. The command starts local fixture servers
using deterministic responses. It makes no repair-model requests or source edits.

```sh
LITELLM_LOCAL_MODEL_COST_MAP=True .venv/bin/python -m rca.verification.run \
  ../output/2026-12-30T05-49-09.388520Z \
  execution_02/attempt_1 execution_03/attempt_1
```

Inspect `step5_verification/model4_lambdamart/<attempt>/<check-id>/` inside the run.
Each invocation keeps its own `program.json`, `manifest.json`, injected replay and
healthy control. The independent checks project new synthetic rows through the same
restricted query outside the fixture. They do not establish that the application
can acquire or authorize those rows in real traffic.

A `benchmark_passed` result remains ineligible for release. Investigate
`needs_review` results before deciding whether the solution is incorrect.
Return disproved solutions to Step 4. Step 6 will version and promote only
corrections verified against the current application and regression suite.

### Step 5A and 5B — Application replay

From the same directory, pass the exact check directories printed above. For example,
set `CHECK_02` and `CHECK_03` to the two check paths under the run and run this command.

```sh
LITELLM_LOCAL_MODEL_COST_MAP=True .venv/bin/python -m rca.verification.application \
  ../output/2026-12-30T05-49-09.388520Z "$CHECK_02" "$CHECK_03" --workers 2
```

Use the same path prefix for the run and checks. Select one record per scenario.
Omit `--cases` for a complete comparison. Partial runs remain in review.
The runner starts fresh fixture servers with the experimental correction adapter
disabled. It compares all turns and deterministic checks with and without the
selected programs. The original faults remain active. Read the application
manifest and results under `step5_verification/application/<check-id>/`.

The sandbox loads `RETAIL_PROGRAMS` at startup from a JSON file containing an
array of validated stage/program objects. Leave it unset to preserve the original
agent. Local files are rejected in PROD. Duplicate programs share one binding.
The ReAct integration targets Parlant 4.0.9 and handles unambiguous order IDs,
the immediately preceding order for “that order”, and simple delivery estimates.
Memory corrections require a matching persisted version and a write acknowledged
by this process. The order-revision check performs an additional authorized list
lookup. These constraints limit what the synthetic comparison can establish.
