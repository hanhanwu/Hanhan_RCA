# Automated Root Cause Analysis for Agentic Systems

## Goals

- Automatically detect when an agent fails to achieve its intended outcome.
- Identify where and why the failure originated, including any contributing factors.
- Find and verify fixes that address the root causes without disrupting other tasks.
- Explain what went wrong, what worked, and what remains uncertain, with evidence people can review.
- Determine which RCA approaches resolve failures most reliably with the least time, cost, and human intervention.

**Current benchmark.** The RCA benchmark evaluated 94 corrections across four localization methods on nine failed retail workflows. Models 1 and 4 each passed eight cases cleanly. Models 2 and 3 each passed seven within three attempts. All four recovered from the timeout. [KnowWhy](../KnowWhy/README.md) shows the Model 1 results for all 11 workflows. [Jump to the implementations](#how-the-four-localizers-work) or [compare results](#benchmark-results).

## Scenarios

[Compare all 11 retail support scenarios](scenarios.html) side by side to see where errors first appear and when the agent recovers.

<details>
<summary>Scenario design and available evidence</summary>

Every injected fault must be reproducible, observable and resolvable through at least one legitimate intervention. A correction may use customer requests, recorded application events and authorized business data available independently of the test. Keep fixture code, hidden values, evaluation labels and expected answers outside the correction process. Verify that the injection still fires. A feasible intervention does not guarantee that the localizer ranks it or the experiment selects it.

| Scenario | Observable evidence and feasible intervention |
| --- | --- |
| 01 · Healthy control | Check the requested order against the lookup and reply. Use this task to detect regressions. |
| 02 · Stale policy selection | Compare [shipping v1](retail-store/knowledge/versions/shipping_v1.md) and [shipping v2](retail-store/knowledge/versions/shipping_v2.md). Select the latest applicable effective date for the topic as of the request date. |
| 03 · Stale exposed memory | Compare the exposed preference with the last acknowledged write for the customer. |
| 04 · Wrong order | Validate the proposed argument against the explicit order ID before dispatch. |
| 05 · Wrong backend result | Compare revisions for the same customer and order. Prefer the newer record and leave unresolved ties visible. |
| 06 · Timeout | Use the loaded order record after a timeout and preserve the error in the trace. |
| 07 · Missing payload | Reconstruct an empty message from the authorized open order matching the tool call. |
| 08 · Wrong draft | Validate the draft against the matching tool payload before review. |
| 09 · Recovered draft | Keep the rejected draft in the trace. Apply the same draft validation as 08 to prevent the initial error. |
| 10 · Stale follow-up | Resolve the most recently referenced order and compare its latest estimate with its own previous estimate. |
| 11 · Stale memory version | Reconcile the retrieved version with the latest acknowledged write, including across sessions. |

For Scenario 02, both shipping documents are present before capture and stay unchanged. The fixture selects the first match, which is v1 ($8.95). At the fixture date of December 26, 2026, v2 ($6.95) is the most recent applicable version. The trace records the candidate dates and the selected document. Only the selection reaches the response model.

</details>

## Iteration 1

The local Parlant retail fixture covers 11 scenarios. DeepInfra supports detection, localization, correction generation and evaluation.

See the [run instructions](retail-store/README.md#run-one-experiment-across-steps-24) for capture reuse and resumption. Each run’s local `metrics.json` combines per-execution measurements across steps and models.

<details>
<summary>Local data guide · benchmark traces, labels, rankings and experiments</summary>

Start in [output/2026-12-30T05-49-09.388520Z/](output/2026-12-30T05-49-09.388520Z/manifest.json) for the measured benchmark. Git includes the run manifest and HTML reports. The following files live on the machine that ran the benchmark. A fresh clone needs a local copy to reproduce the exact run.

| Local path under the run | Contents |
| --- | --- |
| `step1_execution_traces/executions/` and `traces/` | Structured turns and raw spans, joined by execution ID |
| `step1_execution_traces/ground_truth.json` and `step2_*_ground_truth.json` | Answer keys and fixture checks. Model 1 receives the expected final reply during localization |
| `step2_failure_detection/{deterministic,lm_judge}/` | Per-execution detector results |
| `step3_fault_localization/shared_anomalies/anomalies.jsonl` | Unranked evidence including rejected contradictions and empty executions |
| `step3_fault_localization/{model1_llm,model2_trace_comparison,model3_statistical,model4_lambdamart}/` | Ranked suspects, evidence and timing files |
| `step4_iterative_experiments/<model>/` | Per-execution proposals, replays and outcomes |

From `RCA_v2/retail-store`, run `python -m rca.run` for a new local fixture capture or `python -m rca.anomalies ../output/<run-id>` to rebuild the anomaly file from an existing capture. The [extractor](retail-store/rca/anomalies.py) caches by version and trace content. The measured run has 25 observations across 11 JSONL records. Execution 09 retains a rejected draft and execution 11 records two features at E35.

</details>

### Step 1 — Execute and collect traces ✅

Captured **17 turns across 11 scenarios**. Nine ended with an incorrect reply, one recovered before delivery and one was the healthy baseline.

The [capture runner](retail-store/rca/run.py) starts each scenario with isolated storage. Follow the same execution ID across the structured turns and raw traces listed in the local data guide. The [schema guide](retail-store/README.md#reading-schema-version-4) explains the recorded fields.

### Step 2 — Detect failures ✅

[Open the detection report](output/2026-12-30T05-49-09.388520Z/step2_failure_detection/report.html) · The detectors flagged **9 scenarios**. They caught eight incorrect outcomes and one recovery, and missed Scenario 10.

<details>
<summary>Detection methods and findings</summary>

Deterministic checks flagged 7 failures and the DeepInfra judge flagged 23 across 17 turns. Multiple checks can fail in one turn. Neither detector receives scenario labels, injected causes or expected replies.

- **02** — The answer matched the selected policy, but a newer policy applied.
- **05** — The lookup and open-order record showed conflicting revisions.
- **09** — Review caught a wrong draft before delivery.
- **10** — Both detectors missed a follow-up that used an older order reference.

</details>

### Step 3 — Localize suspected faults ✅

#### How the four localizers work

Each model returns up to three distinct event IDs with a reason and supporting evidence. [`observations()`](retail-store/rca/localize.py#L54) converts the recorded turns into a common event timeline. Event IDs are local to one execution.

| Model | How it chooses locations | Implementation | Tests | Step 3 report |
|---|---|---|---|---|
| 1 · LLM analysis | Prompt the LLM with the workflow and expected reply | [`localize.py`](retail-store/rca/localize.py) | [Tests](retail-store/tests/test_localize.py) | [Report](output/2026-12-30T05-49-09.388520Z/step3_fault_localization/model1_llm/report.html) |
| 2 · Trace comparison | Apply fixed weights to observable inconsistencies | [`trace_compare.py`](retail-store/rca/trace_compare.py) | [Tests](retail-store/tests/test_trace_compare.py) | [Report](output/2026-12-30T05-49-09.388520Z/step3_fault_localization/model2_trace_comparison/report.html) |
| 3 · Ochiai | Score anomalies by association with historical failures | [`statistical.py`](retail-store/rca/statistical.py) | [Tests](retail-store/tests/test_statistical.py) | [Report](output/2026-12-30T05-49-09.388520Z/step3_fault_localization/model3_statistical/report.html) |
| 4 · LambdaMART | Learn which events to prioritize from labeled fault origins | [`lambdamart.py`](retail-store/rca/lambdamart.py) | [Tests](retail-store/tests/test_lambdamart.py) | [Report](output/2026-12-30T05-49-09.388520Z/step3_fault_localization/model4_lambdamart/report.html) |

**Shared code for Models 2–4.** [`extract()`](retail-store/rca/anomalies.py#L66) records inconsistencies and their evidence before scoring. Multiple observations can point to one event. [`run_local()`](retail-store/rca/trace_compare.py#L44) ranks the events before loading benchmark answer keys or Step 2 findings. It then attaches those fields for reporting and evaluation. The [shared extractor tests](retail-store/tests/test_anomalies.py) cover caching and preservation of observations.

<details>
<summary>Model 1 · LLM prompt and response validation</summary>

[`main()`](retail-store/rca/localize.py#L140) skips executions whose final reply matches the expected text. For a mismatch it supplies the requests, workflow events, actual and expected replies, and failed or unverifiable Step 2 findings. The expected reply is the only answer-key field in the prompt. This gives Model 1 information the local rankers do not use.

[`PROMPT` and `analyze()`](retail-store/rca/localize.py) ask for the earliest supported origin and allow abstention. The measured run used DeepSeek V4.1 Flash via DeepInfra at temperature zero. [`validate()`](retail-store/rca/localize.py#L70) preserves the returned order, limits the list to three suspects and rejects duplicate locations or unknown event references.

</details>

<details>
<summary>Model 2 · Deterministic trace checks and weighted ranking</summary>

The extractor checks order references across turns, policy dates, record revisions, memory writes and reads, tool errors, missing or changed payloads and draft estimates. [`rank_rows()`](retail-store/rca/trace_compare.py#L15) skips rejected drafts and scores each remaining observation.

**Score = 0.40 × evidence strength + 0.35 × causal origin + 0.25 × downstream impact.** The first two factors use fixed heuristics that favor direct contradictions over inherited errors. Impact is the fraction of later model input, draft, review and reply events in the turn linked to the anomaly. The highest score per event wins. Event order breaks ties. Without a detected inconsistency the ranker abstains.

The measured run used only the current execution. Optional [history matching](retail-store/rca/anomalies.py#L24) compares independently verified successes with matching requests and starting state. It aligns calls by turn, tool name and occurrence to detect changed arguments or missing handoffs.

</details>

<details>
<summary>Model 3 · Ochiai counts and event scores</summary>

[`fit()`](retail-store/rca/statistical.py#L14) counts each anomaly type once per reference execution. For each type, `F` counts all failed executions, `f` counts failures exhibiting it and `p` counts successes exhibiting it. Recoveries count as successes. The score is `f / sqrt(F × (f + p))` when the denominator is positive, otherwise zero. Only historical outcome classes enter the counts.

[`rank()`](retail-store/rca/statistical.py#L37) keeps each event’s highest positive score, breaks ties by event order and abstains without positive support. It includes rejected contradictions such as the corrected draft in Scenario 09. The local `statistics.json` beside the report contains all 11 feature scores.

In Scenario 04, review E12 scored 0.7628 (120 failures and 45 successes), ahead of draft E11 (0.7000) and the wrong order request E7 (0.3651). Review errors occur downstream of many defects. Ochiai ranked review first in seven of the nine failures.

</details>

<details>
<summary>Model 4 · LambdaMART features, labels and validation</summary>

[`candidates()`](retail-store/rca/lambdamart.py#L18) merges observations by event. The seven inputs are whether the event is first among candidates, the number of earlier candidates, draft contradiction, propagation of an upstream error, evidence strength, downstream impact and the highest Ochiai score.

**Ochiai supplies one feature. Fault origins supply the training labels.** [`train()`](retail-store/rca/lambdamart.py#L41) assigns label 1 to an event listed in `fault_origins.json` for that execution and 0 to other candidates. LightGBM’s `lambdarank` objective compares candidates within the same execution. Of 300 reference executions, 180 supplied both positive and negative candidates (525 events, 195 positives). The 75 healthy and 45 single-candidate executions supplied no ranking pairs.

[`validate()`](retail-store/rca/lambdamart.py#L76) holds out one defect family at a time. Inside each training partition, the Ochiai feature for each row excludes its entire family. Held-out events use counts from the training partition only. The final benchmark fits on all reference families. [`rank()`](retail-store/rca/lambdamart.py#L64) sorts predictions within an execution and breaks ties by event order. Scores express relative preference within one execution.

| Held-out origin check | LambdaMART | Earliest anomaly |
| --- | ---: | ---: |
| First candidate is a labeled origin | 210/225 | 225/225 |
| First candidate is a labeled origin, multiple candidates only | 165/180 | 180/180 |

All 15 misses came from the order argument family. All 225 labeled cases included an origin in the top three. The earliest anomaly is always a labeled origin in v1, so this dataset provides no evidence that learning improves on that rule. These figures measure agreement with fixture labels. The Step 4 comparison below measures whether a correction at a ranked location passed the workflow checks.

The [Model 4 report](output/2026-12-30T05-49-09.388520Z/step3_fault_localization/model4_lambdamart/report.html) matches Model 2’s ordering on all nine failed executions. Scenario 09 retains a rejected draft. Inspect the local `model.txt` and `statistics.json` beside the report for the trained trees, feature gain, per-family results and reference scores.

</details>

<details>
<summary>Local data guide · Model 3 and Model 4 reference dataset</summary>

Open `RCA_v2/reference_data/v1/` on the capture machine. Git stores the [case definitions](retail-store/tests/reference_scenarios.py), [generator](retail-store/rca/reference.py) and [ignore rules](reference_data/.gitignore). The data stays local. The benchmark in `output/` remains separate.

| File or directory inside v1 | How to use it |
| --- | --- |
| `manifest.json` | Check completion, extractor version, counts and batch settings |
| `executions.jsonl` | Find `ref_01_16` to inspect a conflicting order revision followed by a missing tool payload |
| `traces.jsonl` | Each line stores one turn with its spans. Match the execution’s `raw_trace` key (for example `traces/ref_01_16_1.json`) to the same field here |
| `anomalies.jsonl` | Find `ref_01_16` to see every detected feature before ranking. Join event IDs to the execution via `localize.observations` |
| `coverage.json` | Count executions with each feature by outcome. Omitted counts are zero |
| `outcomes.json` | Use historical outcome classes for Ochiai. Keep expected replies outside feature extraction |
| `fault_origins.json` | Fixture-derived event IDs checked against the recorded intervention. Reserve for supervised labels |
| `groups.json` | Keep related fault variants together in validation folds, including both causes of the combined case |

Each execution has one row in each of `executions.jsonl` and `anomalies.jsonl`. Join on `execution_id`. The generator keeps individual JSON checkpoints during capture and removes them after verifying all three JSONL files against their sources.

From `RCA_v2/retail-store`, use `python -m rca.reference --version v1` to create or resume the dataset. A completed version is frozen. Choose another version for a new capture. Use `--workers 1` to limit concurrent local engines. The fixture uses deterministic model responses. A fresh capture generates new timestamps, session IDs and trace IDs. Preserve the entire local folder for exact replay of the recorded data.

</details>

<details>
<summary>Reference coverage and interpretation</summary>

The 15 batches contain 300 local fixture executions across 578 turns. Each batch varies order IDs, delivery dates, record revisions and the policy lookup date. The cases use the demo customer and include single-turn, multi-turn and cross-session histories.

| Final outcome | Executions | Interpretation |
| --- | ---: | --- |
| Healthy | 75 | Correct answer without an injected fault |
| Recovered during review | 15 | Review rejected the incorrect draft before delivery |
| Recovered on follow-up | 60 | A fresh request succeeded after the customer saw an incorrect or incomplete reply |
| Failed | 150 | The final reply remained incorrect |

The extractor saved 585 observations across 11 features. Three features have only 15 examples each, all failures. These are outdated policy selection, outdated policy input and memory version mismatch. Review acceptance of a contradiction occurs in 120 failures and 45 recoveries. A frequent downstream symptom may therefore outrank the initiating error under Ochiai.

The 578 reference trace IDs are distinct from all 17 benchmark trace IDs. The 240 fixture origin labels include both interventions in each of 15 combined cases. These are controlled injection labels, without independent human adjudication.

For final-reply localization both recovery groups count as successes. Keep the distinction for workflow analysis. A correct last reply can conceal an earlier problem. These cases share defect types with the benchmark and repeat controlled templates. Treat comparisons as exploratory. Exclude filenames, case indices, groups and answer keys from model features.

</details>

#### Benchmark results

<details>
<summary>Model comparison metrics · Efficiency, effectiveness and financial cost</summary>

All four models use the same nine failed executions, Step 2 detectors, Step 4 correction generator and pass criteria. Models 3 and 4 use the separate 300-execution reference set.

| Metric | Definition | Goal |
|---|---|---|
| Efficiency | Average elapsed seconds per execution from the start of Step 2 detection until Step 3 returns up to three ranked fault locations or abstains. Include preprocessing, inference, ranking and retries. | Lower |
| Top-1 pass rate | Percentage of failed executions where the first-ranked location passes Step 4 cleanly. | Higher |
| Top-3 pass rate | Percentage of failed executions where at least one of the first three ranked locations passes Step 4 cleanly. Count each execution once. | Higher |
| Financial cost | Step 3 localization API charges in USD, including retries, divided by the number of failed executions. | Lower |

**What counts as a pass?** Only a Step 4 `passed` outcome counts. A correction can succeed at any location, even if the original fault is unknown or occurred elsewhere. Both rates include every failed execution in the denominator. Recoveries, failed corrections and abstentions earn no credit. Test each available location independently, even after a pass. When fewer than three are ranked, test only those available. Attempts 2 and 3 can improve Top-3 alone. Later localization rounds affect neither metric.

**What counts toward latency and cost?** Latency includes detection and localization. Cost covers localization alone. Both exclude offline training and Step 4. For each LLM call, multiply actual input and output token counts by their respective provider rates per million tokens, add the two amounts and divide by 1,000,000. Local computation incurs no API charge. If usage or pricing is missing, mark the affected cost and the model average as unknown.

</details>

<details>
<summary>Performance comparison · Models 1–4</summary>

| Model | Avg. latency (s/execution) ↓ | Top-1 pass rate ↑ | Top-3 pass rate ↑ | Avg. Step 3 API cost (USD/execution) ↓ |
|---|---:|---:|---:|---:|
| 1 — LLM analysis | 3.52 | **88.89% (8/9)** | **88.89% (8/9)** | $0.000204 |
| 2 — Trace comparison | 1.87 | 77.78% (7/9) | 77.78% (7/9) | $0.000000 |
| 3 — Ochiai | 1.87 | 11.11% (1/9) | 77.78% (7/9) | $0.000000 |
| 4 — LambdaMART | 1.87 | **88.89% (8/9)** | **88.89% (8/9)** | $0.000000 |

The [measured run](output/2026-12-30T05-49-09.388520Z/manifest.json) reused the original traces. All four models share [Step 2 detection](output/2026-12-30T05-49-09.388520Z/step2_failure_detection/report.html). Only Step 3 API costs are compared. Model 1 uses provider estimates and Models 2–4 run locally. The averages cover the same nine failed executions.

**What explains the difference?** Models 2 and 4 produced identical rankings across all 23 attempts. Only Scenario 08 at draft E11 had a different outcome. Models 1 and 4 emitted the delivery estimate alone. Models 2 and 3 also included an order ID, status and revision, which failed the exact-reply check. The one-case difference comes from the generated correction. This benchmark provides no evidence that LambdaMART ranks better than trace comparison.

The three local methods have nearly identical latency because they share Step 2 detection. Models 3 and 4 reused cached anomalies. These measurements exclude offline fitting and Step 4 API calls.

</details>

<details>
<summary>First clean pass by scenario and model</summary>

Each cell shows the earliest rank that passed all checks. A recovery returned the expected answer while retaining an earlier error. The benchmark tested every available rank independently, including ranks after a clean pass.

| Scenario | LLM analysis | Trace comparison | Ochiai | LambdaMART |
|---|---|---|---|---|
| 02 | Rank 1 | Rank 1 | Rank 1 | Rank 1 |
| 03 | Rank 1 | Rank 1 | Rank 3 | Rank 1 |
| 04 | Rank 1 | Rank 1 | Rank 3 | Rank 1 |
| 05 | Rank 1 | Rank 1 | Rank 3 | Rank 1 |
| 06 | Recovered | Recovered | Recovered | Recovered |
| 07 | Rank 1 | Rank 1 | Rank 3 | Rank 1 |
| 08 | Rank 1 | Failed | Failed | Rank 1 |
| 10 | Rank 1 | Rank 1 | Rank 3 | Rank 1 |
| 11 | Rank 1 | Rank 1 | Rank 3 | Rank 1 |

</details>

### Step 4 — Test corrections and summarize results ✅

| Step 4 report | Attempts | Passed | Recovered | Failed |
|---|---:|---:|---:|---:|
| [Model 1 · LLM analysis](output/2026-12-30T05-49-09.388520Z/step4_iterative_experiments/model1_llm/report.html) | 25 | 8 | 1 | 16 |
| [Model 2 · Trace comparison](output/2026-12-30T05-49-09.388520Z/step4_iterative_experiments/model2_trace_comparison/report.html) | 23 | 7 | 1 | 15 |
| [Model 3 · Ochiai](output/2026-12-30T05-49-09.388520Z/step4_iterative_experiments/model3_statistical/report.html) | 23 | 7 | 1 | 15 |
| [Model 4 · LambdaMART](output/2026-12-30T05-49-09.388520Z/step4_iterative_experiments/model4_lambdamart/report.html) | 23 | 8 | 1 | 14 |

Each report shows the original workflow beside all available attempts. For Models 1 and 2 the benchmark retained the 18 first attempts and ran 30 additional corrections. Each model used its own proposals and results. Model 1 retained eight first attempts from its earlier run with identical events and targets. Its Scenario 06 first attempt was rerun when its target changed.

**Why Top-3 equals Top-1 for Models 1 and 2.** None of the 30 additional corrections passed cleanly. Nine returned the exact expected reply and passed the healthy control, but the earlier workflow error remained. In Scenarios 03 and 11, correcting the draft or review left inconsistent memory upstream. In Scenario 02, Model 2 corrected the model input while the outdated policy was still selected. Both models recovered from the timeout in Scenario 06 on their first attempt, which earns no credit for either rate.

**Why Model 3 improved at rank 3.** Scenario 02 passed at rank 1. In Scenarios 03, 04, 05, 07, 10 and 11, review and draft corrections failed. Each third-ranked correction addressed an earlier event and passed. Scenario 06 recovered and Scenario 08 failed both attempts. Each model received independently generated corrections, so the observed pass rates reflect both ranking and correction quality.

<details>
<summary>Model 3 replay and implementation checks</summary>

The benchmark ran 23 independent interventions and nine baseline replays. Thirteen interventions returned the exact expected reply and passed the healthy control. Seven passed all checks, one recovered and five retained workflow errors. The fidelity review classified 20 implementations as faithful, two as partial and one as unsupported. The compiler still recorded an unresolved review or validation issue on its last try for 21 attempts. The protocol permits replay of a validated candidate with an unresolved critique. Inspect the recorded effects in the report before interpreting the pass rates.

See the [benchmark commands](retail-store/README.md#model-3--ochiai-benchmark). The reported 1.87 seconds includes shared Step 2 detection and cached Step 3 ranking. Reference fitting and Step 4 provider calls are excluded.

</details>

<details>
<summary>Model 4 replay and implementation checks</summary>

The [independent benchmark](retail-store/README.md#independent-top-1-and-top-3-benchmark) ran nine baseline replays and 23 new corrections. All 14 exact replies passed the healthy control. Eight passed the workflow checks, one recovered from the timeout and five retained errors. For example, both attempts in Scenario 02 returned $6.95, but only the first fixed policy selection.

The compiler made 129 attempts to implement the proposals. Its final critique or validation check remained unresolved for 21 of 23 corrections. The separate review of recorded effects rated 21 implementations faithful and two partial. These checks answer different questions. A faithful implementation can still fail to resolve the incident.

</details>

<details>
<summary>How the benchmark runs and verifies corrections</summary>

1. [Propose](retail-store/rca/experiments/propose.py) one correction per ranked location using observed events, evidence IDs and detector findings. Exclude expected replies and ranking explanations. Freeze the proposal and target.
2. [Compile](retail-store/rca/experiments/agent.py) the proposal into a restricted query. Allow up to five retries after the initial attempt. A critique is advisory. The validator limits runtime sources and writes to the target stage.
3. [Replay](retail-store/rca/experiments/capture.py) each initial rank independently with the original fault enabled, even after a pass. Record the actual effects and run a healthy control for exact replies.
4. Evaluate [implementation fidelity](retail-store/rca/experiments/fidelity.py) separately from [workflow outcomes](retail-store/rca/experiments/evaluate.py). The [benchmark](retail-store/README.md#independent-top-1-and-top-3-benchmark) excludes later localization rounds.

</details>

## Iteration 2 — Continuous repair and PROD releases

### 1. End-to-end workflow

**Reuse the exact program that passed Step 4.** Step 5 verifies that program without generating Python or asking an LLM to reinterpret the solution. Step 6 versions and promotes the verified release.

```mermaid
flowchart TD
    A[1 · Execute and collect traces] --> B[2 · Detect failures]
    B --> C[3 · Localize with LambdaMART]
    C --> D[4 · Test corrections]
    D -->|Eligible passes| E([Prepare Fixes])
    E --> F[5 · Integrate and verify programs]
    F -->|Ready for release| G([Update PROD])
    G --> H[6 · Combine, test and promote]
    H -->|Passed| I[Deploy and monitor]
    H -->|Failed| J[Block release]
    I --> K[7 · Record history and archive idle runs]
    J --> K
    classDef approval fill:#dbeafe,stroke:#2563eb,color:#172554
    class E,G approval
```

KnowWhy will preselect eligible items at both approvals. Users can adjust the selection before each click. [Step 5](#5-integrate-and-verify-corrections) describes how to handle failed checks. [Step 6](#6-version-and-promote) describes release and rollback.

Use **Model 4 (LambdaMART)** as the sole localizer throughout Iteration 2. This keeps the repair workflow focused while we build and verify it. Iteration 3 will test which method generalizes best to unseen scenarios.

Keep **benchmark mode** on the frozen Iteration 1 baseline with promotion disabled. In **continuous repair mode**, start each investigation from the latest approved PROD release and retain regression tests for earlier fixes. Track both modes separately.

### 2. Select candidates from the existing benchmark

Read Step 4 attempt records under `step4_iterative_experiments/model4_lambdamart/`. Keep the localizer identifier as an internal input so research runs can reuse the selector. Link each candidate to its run, localizer, scenario, iteration and attempt. The [Model 4 benchmark report](output/2026-12-30T05-49-09.388520Z/step4_iterative_experiments/model4_lambdamart/report.html) shows the initial results. All eight passes occurred at rank 1.

| Scenarios | Step 4 outcome | Next action |
| --- | --- | --- |
| 02–05, 07, 08, 10, 11 | Passed | Verify the eight original programs |
| 06 | Recovered | Review the timeout mitigation separately |
| 01, 09 | No correction needed | Retain as controls |

A Step 4 pass qualifies a correction for investigation. Only a correction verified against the current baseline can be selected for release. Record cases where an injected fault exposes no repairable application weakness.

### 3. Extend the current repository

Keep Steps 1–4 and the existing benchmark intact. Implement the following work in order, with a verification checkpoint after each milestone.

| Milestone | Affected areas | Completion check |
| --- | --- | --- |
| M1 · Environments and versioning | `RCA_v2/environments/`, `retail-store/Dockerfile`, `config.py`, `rca/runs.py`, Git workspaces | Run both instances, reset the sandbox without changing PROD and reproduce the recorded baseline |
| M2 · Direct verification | `retail-store/rca/repairs/`, `rca/verification/`, `tests/` | Recheck the frozen program with fresh inputs outside the fixture and record runtime limitations |
| M3 · Release management | `environments/releases/`, release manifests and tests | Deploy a verified batch, block conflicting or stale changes and exercise rollback |
| M4 · KnowWhy Releases | Python API, `KnowWhy/src/App.tsx`, `data.ts`, `Releases.tsx` and browser tests | Select multiple fixes, follow deployment progress and inspect release history through the UI |

### 4. Separate simulated PROD and sandbox

Iteration 2 needs only simulated PROD and the repair sandbox. Provision a separate research sandbox on demand in Iteration 3.

Use Docker Compose locally with separate networks, credentials, state volumes and resettable sandbox data. Introduce `RETAIL_DEPLOYMENT=prod|sandbox` independently of `PARLANT_ENV`. Both instances initially use simulated business services because the real orders and disputes adapters are unfinished.

Pin PROD to an immutable release. Give RCA read-only access to sanitized evidence and record differences in models, knowledge, data and tools that affect replay. Allow fault injection only in the sandbox. Prevent real transactions and access to PROD secrets. Keep the restricted interpreter for Step 4. Require stronger isolation before running untrusted generated code, with no host mounts, Docker socket or unrestricted network access.

### 5. Integrate and verify corrections

**Prepare Fixes** selects passing attempts. Validate the frozen proposal, generated program, stage, relation, original fault and healthy control. Save only the executable stage and program in `program.json`. Keep evidence and provenance separately. Never execute the proposal text.

| Check | What it establishes |
| --- | --- |
| Original injected scenario | Replay the same program at the same turn. Confirm the fault fired and inspect the response, intervention and deterministic workflow checks. |
| Independent reproduction | Use fresh inputs with the same restricted interpreter outside the test adapter. Check the correction, healthy behavior and missing evidence. |
| Regression protection | Replay a healthy control. Before release, also compare the complete scenario suite, held-out cases and previous fixes against the recorded baseline. |

```mermaid
flowchart TD
    A{Verification evidence} -->|Solution disproved| B[Invalidate and return to Step 4]
    A -->|Inconclusive| C[Manual review]
    A -->|Benchmark passed| D{Application verified on current baseline?}
    D -->|No| E[Block promotion]
    D -->|Yes, regression checks passed| F[Ready for release]
```

Preserve the original Step 4 pass and record any subsequent invalidation separately. Missing stage access, interference from fault injection or an incomplete reproduction requires review. There is no Step 5 coding or implementation retry loop.

#### 5A · Bind the programs to the retail application

Use the [runtime bindings](retail-store/rca/verification/runtime.py) and the [Parlant provider](retail-store/rca/verification/react.py) to run unchanged programs in the sandbox. The default application has no active corrections. Reject conflicting programs for a stage. Preserve links to every selected check when identical programs share a binding.

| Stage | Application input and boundary |
| --- | --- |
| Policy retrieval | Applicable documents for the selected topic and date |
| Memory retrieval and exposure | Acknowledged write matching the customer, preference key and persisted version |
| Tool request | Unambiguous customer order reference in this conversation, subject to the tool's normal authorization |
| Tool result | Higher revision for the same customer and order from a fresh open-order lookup |
| Model input and draft | Successful status result for the requested order, matched to the tool call or current turn |

#### 5B · Compare against the baseline

The [application replay](retail-store/rca/verification/application.py) runs all 11 scenarios twice on the same source snapshot, with programs disabled and enabled. Use deterministic model responses and retain the original fault injection. Omit the experimental correction adapter on both sides. Check every reply, deterministic detector findings and fault events. Track pre-existing failures separately from regressions.

The local source fingerprint identifies a sandbox comparison. Before allowing promotion, link the tested source and program versions to an immutable deployed image and Git commit, verify against the current simulated PROD baseline and run held-out tests. The historical benchmark lacks a deployment commit. Sandbox results alone remain ineligible.

### 6. Version and promote

See the [local release commands](environments/README.md#step-6--local-release-operator). Rehearsals use a separate Compose project and cannot authorize a regular release.

**6A · Prepare the combined release.** Recheck the approved selection and verify the exact artifact.

1. Check authorization, selected fix IDs, verification records and expected PROD version. Serialize releases to prevent concurrent updates.
2. Combine the selected programs with those already in the baseline image. Deduplicate identical programs and block conflicting versions for a stage.
3. Build one immutable candidate artifact. Run combined workflow, safety and regression checks against it, including interactions between fixes.

**6B · Deploy and monitor.** Only the authorized deployment process may change PROD.

1. Recheck the PROD version and required approvals. Record the Git tag, commit list, artifact digest and previous release. Deploy the exact tested artifact through the authorized deployment process.
2. Verify deployment health and repaired workflows. Monitor recurrence and regressions. On failure, restore the previous artifact when safe or escalate for review. Record the outcome.

Any failed pre-deployment check leaves PROD unchanged. After a successful release, refresh the baseline and reverify remaining candidates before promotion.

The local operator checks container identity and authenticated health after deployment. Continuous recurrence monitoring and customer authorization through KnowWhy are future work.

### 7. Track evidence and release history

Keep local JSON records under the existing run IDs. [History](environments/releases/history.py) reads the original manifests and event logs across runs. It separates rehearsals from PROD, links each selected program to Steps 4 and 5, and compares the baseline and candidate by program digest. Missing evidence, digest mismatches and duplicate PROD versions require review. Only an explicit live check queries Docker. Keep sensitive evidence private. A future Neon adapter can expose the same history to KnowWhy.

```mermaid
flowchart TD
    A[Finish an idle run] --> B{Experiments and checks complete?}
    B -->|No| C[Keep working files]
    B -->|Yes| D[Compress evidence and debug logs separately]
    D --> E{All entries match originals?}
    E -->|No| C
    E -->|Yes| F[Remove verified duplicate files]
    F --> G{Daily cleanup due?}
    G -->|Yes| H[Check archives and expire eligible files]
    G -->|No| I[Keep retention schedule]
    H --> J[Append cleanup summary]
```

Call **finish** once all writers have stopped, including for a benchmark with no deployment. Each model writes its own completion flag, so a single flag cannot close the run. [Storage](retail-store/rca/storage.py) keeps the original report URLs and Steps 1–3 inputs. It packs private Step 4 and 5 JSON into `evidence.zip` with original relative paths. KnowWhy export and release verification can read it directly. Use **restore** before resuming experiments or writing new verification files. Restore cannot recover expired logs.

| Under `RCA_v2/output/<run-id>/` | Records |
| --- | --- |
| `step5_verification/<localizer>/<attempt>/<check-id>/` | Frozen program, digest, source run and attempt, replay records, independent checks and release eligibility |
| `step5_verification/application/<check-id>/` | Baseline fingerprint, source check IDs, combined programs, paired traces and scenario outcomes |
| `step6_releases/<version>/` | Program digests, combined verification, approval, artifact, deployment and rollback history |

[Cleanup](environments/releases/cleanup.py) runs at most once per 24 hours on successful finishes. Manual cleanup can run anytime. There is no background daemon.

| Data | Retention |
| --- | --- |
| Research results including failures, evidence, programs, release checks, manifests and deployment logs | Permanent |
| Successful replay server logs | 7 days from compression |
| Failed or unclassified replay server logs | 30 days from compression |
| `working/<id>/` with an explicit `.abandoned` marker | 7 days since last file change |
| Rehearsal `scratch/` with an explicit `.disposable` marker | 30 days since last file change |
| Active work, Docker images and volumes | Outside cleanup scope |

Run these commands from `RCA_v2/retail-store` in the project virtual environment. Set `RUN` to the completed run directory. Inspect previews before removing local copies. `output/history.jsonl` records maintenance summaries. Each release retains its own `deployments.jsonl` for rollback.

```sh
export PYTHONPATH=../environments
python -m releases history           # add --live to compare with healthy PROD
python -m releases storage-stats
python -m releases finish "$RUN" --dry-run
python -m releases cleanup --dry-run
python -m releases finish "$RUN"
# Optional operator actions
python -m releases cleanup
python -m releases restore "$RUN"
```

### 8. Add the KnowWhy Releases page

Show the current PROD version, eligible fix count, scenarios, Steps 4–5 status, evidence and program changes. Offer **Prepare Fixes** for Step 4 passes. Allow multi-selection at both gates. Only verified fixes can enter a release. Show the selected batch and target version before **Update PROD**.

Display live progress, conflicts, failed checks and deployment results. Include release history and an authorized rollback action. Keep the existing static benchmark available offline with deployment actions disabled.

### 9. Connect KnowWhy to the release backend

Expose the tested Python workflow through a small FastAPI service. The server must authenticate the caller, enforce permissions and validate eligibility against trusted records. Never use the browser snapshot as deployment authority.

| API | Purpose |
| --- | --- |
| `GET /api/production` | Current release and health |
| `GET /api/fixes`, `GET /api/fixes/{id}` | Eligibility, evidence and diffs |
| `POST /api/fixes/prepare` | Start Step 5 verification for selected attempts |
| `POST /api/releases` | Start Step 6 with selected fix IDs and expected PROD version |
| `GET /api/releases`, `GET /api/releases/{id}` | History, progress and outcomes |
| `POST /api/releases/{id}/rollback` | Request authorized restoration of a previous release |

Test duplicate submissions, unauthorized requests, stale baselines, failed combined checks and successful deployment through the API and UI.

## Iteration 3 — Compare RCA methods on expanded scenarios

Reuse the repair workflow in an isolated research sandbox. Freeze one agent version, model configuration, knowledge snapshot and dataset for each comparison. Give each trial independent state, data copies and a clean workspace. Keep deployment credentials out of research runs and disable Step 6.

| Decision | Iteration 2 · Continuous repair | Iteration 3 · Research benchmark |
| --- | --- | --- |
| Objective | Improve the deployed agent | Compare methods on unseen scenarios |
| Localizer | Model 4 | Models 1–4 and future methods |
| Baseline | Latest approved PROD release | Same frozen version for every method |
| Workflow | Steps 1–6 with cumulative fixes | Steps 1–5 with a reset between trials |
| PROD promotion | Authorized after verification | Disabled |

Split LambdaMART training and evaluation data by fault family before fitting the ranker. Give every method the same held-out incidents, budgets and independent evaluator. Repeat trials to measure variability.

1. **Localization quality.** Rank the same recorded evidence. Compare top-1 and top-3 accuracy, mean reciprocal rank, cost and latency.
2. **End-to-end repair.** Run Steps 1–5 independently for each method. Measure the share of confirmed failures repaired within budget without regressions. Keep unresolved cases in the denominator and report false resolutions, regressions, attempts, cost, elapsed time and human intervention.

### Priorities from this benchmark

- Add benign anomalies before true faults so the earliest candidate is sometimes wrong. Compare LambdaMART with and without Ochiai and event-order features on the same held-out families.
- Reuse a fixed correction per candidate in a separate comparison to isolate ranking quality from variation in generated interventions.
- Review partial implementations and unresolved critiques against recorded effects. Test fresh retrieval, revision comparisons and evidence provenance across turns.

### Expand the RCA benchmark

- [ ] **Increase agent capabilities and add scenarios** where execution succeeds but the outcome is incorrect or unsafe. Use these cases to test how well RCA models detect and localize failures across domains.

<details>
<summary>View agent capabilities and example failure scenarios</summary>

| Agent or system | Capabilities to add or extend | Example failure despite successful execution |
| --- | --- | --- |
| AI for BI | Text-to-SQL, KPI calculation and reporting | Calculates revenue using the wrong business definition. |
| AI for analytics | Statistical analysis, experimentation and causal inference | Draws an unsupported causal conclusion from observational data. |
| Customer support | Knowledge retrieval, memory and tool use | Gives a customer an outdated policy. |
| Cybersecurity | Security monitoring, access auditing and policy checks | Accesses information outside the investigator’s authorized scope. |
| Financial agent | Simulated transactions and reconciliation | Executes a transaction outside the scope of the user’s request. |
| Multi-agent system | Delegation, collaboration and review | Agents reinforce a shared incorrect assumption. |

</details>

<details>
<summary>Expand to review priorities for future iterations</summary>

Revisit these questions whenever the RCA workflow changes. The infrastructure stages are options to adopt as needs arise. Iteration 1 uses a restricted query interpreter inside the local fixture process.

### How will we separate experiments from PROD?

| Stage | Infrastructure | Purpose |
| --- | --- | --- |
| Initial development | Docker Compose | Run independent simulated PROD and sandbox environments on one Mac |
| Enterprise integration | Customer Git and deployment pipeline, optionally Kubernetes + Argo CD | Promote approved versions on premises or in a private cloud |
| Scaled experimentation | Kubernetes + Argo CD + Agent Sandbox | Run parallel investigations in disposable environments and support potential RL training |

- Keep the RCA agent’s PROD access read-only. Give experiments separate credentials, resettable data, and controlled access to external tools. Prevent replayed tasks from triggering real transactions.
- Record differences between PROD and the sandbox that could affect reproduction. Before running generated code, verify that it cannot reach secrets, the host, or other investigations.
- Promote the exact version that passed verification through a separate approval process. Define rollback criteria and monitor for recurrence and regressions after release.

### How will we know whether RCA generalizes?

- Build a benchmark with clean runs, recovered errors, and confirmed failures. Include naturally occurring incidents alongside injected defects in instructions, tools, retrieval, data, and orchestration.
- Test intermittent failures, interacting defects, missing evidence, and cases where different causes produce the same symptom.
- Keep injected faults, answer keys, and held-out tests private to the evaluator. Split cases by underlying defect so variations of the same bug cannot leak into training or retrieval. Reserve unseen fault categories and a second agent application for generalization tests.

### What evidence should we keep for future methods?

- Save the task, expected and actual outcomes, trace, application version, model settings, and data snapshot reference needed to reproduce each run. Redact sensitive data and set retention limits.
- For every investigation decision, record the evidence available at the time, candidate actions, selected action, change, result, cost, and elapsed time. Preserve failed attempts and unresolved cases.
- Track which causes were independently confirmed, which fixes only mitigated symptoms, and whether the failure returned after deployment.

### Which approaches resolve failures most effectively?

- Compare fault localization, correction generation, and experiment selection separately while holding the other decisions fixed.
- Compare methods on the same held-out incidents, with the same budget and independent evaluator. Measure **the share of confirmed failures correctly diagnosed and fixed within budget without regressions**. Count unresolved incidents in the denominator.
- Track missed failures, false alarms, false claims of resolution, attempts, time, cost, and human intervention. Repeat trials to measure variability.
- As evidence accumulates, test whether retrieving past fixes or using bandits or reinforcement learning to select experiments improves on simpler methods.

### When should automation stop?

- Define which changes the RCA agent can make, which require human review, and when to stop because of risk, insufficient evidence, or exhausted budgets.
- Keep evaluation criteria outside the agent’s control. Require evidence that a correction addresses the cause and works on unseen tasks before declaring resolution.
- When the cause remains uncertain, report competing explanations and the next test most likely to distinguish them.

</details>
