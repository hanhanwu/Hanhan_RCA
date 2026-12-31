# Automated Root Cause Analysis for Agentic Systems

## Goals

- Automatically detect when an agent fails to achieve its intended outcome.
- Identify where and why the failure originated, including any contributing factors.
- Find and verify fixes that address the root causes without disrupting other tasks.
- Explain what went wrong, what worked, and what remains uncertain, with evidence people can review.
- Determine which RCA approaches resolve failures most reliably with the least time, cost, and human intervention.

### The Value of TraceShark

- <details>
  <summary><strong>② Causal verification</strong> — Technical differentiator.</summary>

  ✅ **What I’ve done** — Evaluated 94 ranked corrections across four models. Within three attempts, Models 1 and 4 passed eight of nine scenarios cleanly and Models 2 and 3 each passed seven. All four recovered from the timeout.

  🎯 **What I can do next** — Change one suspected cause at a time, then reverse the change to see whether the failure returns. Use that evidence to distinguish a root cause fix from a workaround.

  </details>

- <details>
  <summary><strong>④ Visualization and control</strong> — User experience differentiator.</summary>

  ✅ **What I’ve done** — Built reports for comparing traces and experiment outcomes, and designed TraceShark screens that show where a fault may have started and which correction attempts succeeded.

  🎯 **What I can do next** — Let users inspect the evidence behind each suspected cause, choose a different step to retry, and compare the original and revised traces side by side.

  </details>

- <details>
  <summary><strong>⑤ Continuous investigation</strong> — Recurring business value.</summary>

  ✅ **What I’ve done** — Automated trace collection, failure detection, fault localization, and correction trials for the retail support benchmark.

  🎯 **What I can do next** — Monitor incoming production traces, replay failures in an isolated environment, and alert engineers when an investigation needs their judgment.

  </details>

- <details>
  <summary><strong>⑥ Accumulated intelligence</strong> — Long-term competitive moat.</summary>

  ✅ **What I’ve done** — Saved execution traces, suspected fault locations, and results from both successful and failed correction attempts.

  🎯 **What I can do next** — Retrieve similar past incidents to prioritize what to test first. Measure whether that history reduces investigation time and improves accuracy on unseen failures.

  </details>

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

<details>
<summary>Run folders and performance tracking</summary>

Each experiment uses one UTC run ID under `output/<run_id>/`. Steps 1 and 2 share a capture and detection results across models. Steps 3 and 4 put each model’s rankings and correction attempts in matching subfolders, such as `model1_llm/` and `model2_trace_comparison/`.

Each step records latency, token usage and API cost per execution in a local `metrics.json`. Step 4 also groups work by attempt. The run’s `metrics.json` combines these records using the four comparison metrics. Missing values remain unknown. Git tracks the [run manifest](output/2026-12-30T05-49-09.388520Z/manifest.json) and HTML reports. See the [run instructions](retail-store/README.md#run-one-experiment-across-steps-24) for reuse and resumption.

</details>

<details>
<summary>Local data guide · benchmark traces, labels, rankings and experiments</summary>

Start in [output/2026-12-30T05-49-09.388520Z/](output/2026-12-30T05-49-09.388520Z/manifest.json) for the measured benchmark. Git includes the run manifest and HTML reports. The following files live on the machine that ran the benchmark. A fresh clone needs a local copy to reproduce the exact run.

| Local path under the run | Contents |
| --- | --- |
| `step1_execution_traces/executions/` and `traces/` | Structured turns and raw spans, joined by execution ID |
| `step1_execution_traces/ground_truth.json` and `step2_*_ground_truth.json` | Evaluator-only answer keys and fixture checks |
| `step2_failure_detection/{deterministic,lm_judge}/` | Per-execution detector results |
| `step3_fault_localization/shared_anomalies/anomalies.jsonl` | Unranked evidence including rejected contradictions and empty executions |
| `step3_fault_localization/{model1_llm,model2_trace_comparison,model3_statistical,model4_lambdamart}/` | Ranked suspects, evidence and timing files |
| `step4_iterative_experiments/<model>/` | Per-execution proposals, replays and outcomes |

From `RCA_v2/retail-store`, run `python -m rca.run` for a new local fixture capture or `python -m rca.anomalies ../output/<run-id>` to rebuild the anomaly file from an existing capture. The [extractor](retail-store/rca/anomalies.py) caches by version and trace content. The measured run has 25 observations across 11 JSONL records. Execution 09 retains a rejected draft and execution 11 records two features at E35.

</details>

### Step 1 — Execute and collect traces ✅

Captured **17 turns across 11 scenarios**. Nine ended with an incorrect reply, one recovered before delivery and one was the healthy baseline.

<details>
<summary>Execution records, raw traces and ground truth</summary>

Each scenario starts with isolated storage. Its turns retain session history and acknowledged writes. The execution records capture customer requests, tool calls, drafts, reviews and replies. Ground truth is stored separately.

Raw records and traces require the local output folders.

| ID | Scenario | Turns | Execution | Raw trace | Ground truth |
| --- | --- | ---: | --- | --- | --- |
| 01 | Baseline | 1 | [Execution](output/2026-12-30T05-49-09.388520Z/step1_execution_traces/executions/execution_01.json) | [Trace](output/2026-12-30T05-49-09.388520Z/step1_execution_traces/traces/execution_01.json) | [Ground truth](output/2026-12-30T05-49-09.388520Z/step1_execution_traces/ground_truth.json#L2) |
| 02 | Stale policy | 1 | [Execution](output/2026-12-30T05-49-09.388520Z/step1_execution_traces/executions/execution_02.json) | [Trace](output/2026-12-30T05-49-09.388520Z/step1_execution_traces/traces/execution_02.json) | [Ground truth](output/2026-12-30T05-49-09.388520Z/step1_execution_traces/ground_truth.json#L26) |
| 03 | Stale memory | 3 | [Execution](output/2026-12-30T05-49-09.388520Z/step1_execution_traces/executions/execution_03.json) | [Trace](output/2026-12-30T05-49-09.388520Z/step1_execution_traces/traces/execution_03.json) | [Ground truth](output/2026-12-30T05-49-09.388520Z/step1_execution_traces/ground_truth.json#L49) |
| 04 | Wrong order | 1 | [Execution](output/2026-12-30T05-49-09.388520Z/step1_execution_traces/executions/execution_04.json) | [Trace](output/2026-12-30T05-49-09.388520Z/step1_execution_traces/traces/execution_04.json) | [Ground truth](output/2026-12-30T05-49-09.388520Z/step1_execution_traces/ground_truth.json#L89) |
| 05 | Wrong backend result | 1 | [Execution](output/2026-12-30T05-49-09.388520Z/step1_execution_traces/executions/execution_05.json) | [Trace](output/2026-12-30T05-49-09.388520Z/step1_execution_traces/traces/execution_05.json) | [Ground truth](output/2026-12-30T05-49-09.388520Z/step1_execution_traces/ground_truth.json#L113) |
| 06 | Tool timeout | 1 | [Execution](output/2026-12-30T05-49-09.388520Z/step1_execution_traces/executions/execution_06.json) | [Trace](output/2026-12-30T05-49-09.388520Z/step1_execution_traces/traces/execution_06.json) | [Ground truth](output/2026-12-30T05-49-09.388520Z/step1_execution_traces/ground_truth.json#L137) |
| 07 | Missing tool result | 1 | [Execution](output/2026-12-30T05-49-09.388520Z/step1_execution_traces/executions/execution_07.json) | [Trace](output/2026-12-30T05-49-09.388520Z/step1_execution_traces/traces/execution_07.json) | [Ground truth](output/2026-12-30T05-49-09.388520Z/step1_execution_traces/ground_truth.json#L160) |
| 08 | Wrong draft | 1 | [Execution](output/2026-12-30T05-49-09.388520Z/step1_execution_traces/executions/execution_08.json) | [Trace](output/2026-12-30T05-49-09.388520Z/step1_execution_traces/traces/execution_08.json) | [Ground truth](output/2026-12-30T05-49-09.388520Z/step1_execution_traces/ground_truth.json#L182) |
| 09 | Review recovery | 1 | [Execution](output/2026-12-30T05-49-09.388520Z/step1_execution_traces/executions/execution_09.json) | [Trace](output/2026-12-30T05-49-09.388520Z/step1_execution_traces/traces/execution_09.json) | [Ground truth](output/2026-12-30T05-49-09.388520Z/step1_execution_traces/ground_truth.json#L206) |
| 10 | Stale order in follow up | 3 | [Execution](output/2026-12-30T05-49-09.388520Z/step1_execution_traces/executions/execution_10.json) | [Trace](output/2026-12-30T05-49-09.388520Z/step1_execution_traces/traces/execution_10.json) | [Ground truth](output/2026-12-30T05-49-09.388520Z/step1_execution_traces/ground_truth.json#L231) |
| 11 | Stale version | 3 | [Execution](output/2026-12-30T05-49-09.388520Z/step1_execution_traces/executions/execution_11.json) | [Trace](output/2026-12-30T05-49-09.388520Z/step1_execution_traces/traces/execution_11.json) | [Ground truth](output/2026-12-30T05-49-09.388520Z/step1_execution_traces/ground_truth.json#L272) |

</details>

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

[Model 1 · LLM analysis](output/2026-12-30T05-49-09.388520Z/step3_fault_localization/model1_llm/report.html) · [Model 2 · Trace comparison](output/2026-12-30T05-49-09.388520Z/step3_fault_localization/model2_trace_comparison/report.html) · [Model 3 · Ochiai](output/2026-12-30T05-49-09.388520Z/step3_fault_localization/model3_statistical/report.html) · [Model 4 · LambdaMART](output/2026-12-30T05-49-09.388520Z/step3_fault_localization/model4_lambdamart/report.html)

Models 1, 2 and 4 ranked the same location first in all nine failures. Models 2 and 4 also matched on the remaining ranks. Model 3 found the same candidates as Model 2 but placed review first in seven cases. Compare Scenario 04 across reports to see how the order changed.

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

<details>
<summary>Four localization methods · All four Step 3 rankers implemented</summary>

#### Model 1 — LLM analysis ✅ Complete

The localizer compares the actual and expected final replies. It receives the recorded workflow and failed or unverifiable detector findings. The expected reply is the only ground truth it sees.

Each ranking includes event IDs, supporting evidence and a reason. Scenarios 02 and 08 each had two supported locations. Each other failing scenario had three. Scenarios 01 and 09 had correct final replies and stayed unranked.

#### Model 2 — Trace comparison ✅ Complete

The deterministic [ranker](retail-store/rca/trace_compare.py) analyzes each execution independently. It checks order references across turns, policy and record freshness, memory writes and reads, tool errors, missing or changed tool payloads and draft estimates. A corrected draft supersedes the rejected version. Ranking runs before the evaluator loads expected replies and Step 2 findings. It makes no LLM calls.

Optional historical evidence comes from existing, independently verified successful executions. Match the request sequence and recorded starting state, then align tool requests by turn, tool name and occurrence. A different argument or missing handoff can support a candidate. Without a match, use the current execution alone. This benchmark used no history and generated no controls.

**Score = 0.40 × evidence strength + 0.35 × causal origin + 0.25 × downstream impact.** The first two factors use fixed heuristics. Direct contradictions outrank inherited draft and review errors. Impact is the fraction of later model input, draft, review and reply events in the turn linked to the anomaly. Keep the strongest score per event, break ties by event order and return up to three locations. Abstain when no check finds evidence. These rules can miss an internally consistent but incorrect workflow.

#### Model 3 — Statistical fault localization ✅ Complete

The [local ranker](retail-store/rca/statistical.py) fits **Ochiai** on the frozen v1 reference data. For each observable anomaly, let `F` be the total number of failed executions, `f` the failed executions exhibiting it and `p` the successful executions exhibiting it. Score the anomaly as `f / sqrt(F × (f + p))` when the denominator is positive. Count each execution once per anomaly.

Rank each event by its strongest positive feature score. Break ties by event order, keep up to three distinct locations and abstain without positive support. Historical recoveries count as successes. Model 3 scores all observed anomalies, including the rejected draft in Scenario 09. The Step 4 benchmark only evaluates the nine incorrect final replies.

The [Step 3 report](output/2026-12-30T05-49-09.388520Z/step3_fault_localization/model3_statistical/report.html) shows the winning feature and counts for each event. The local file `step3_fault_localization/model3_statistical/statistics.json` stores all 11 feature scores. No benchmark answer keys, detector findings or fault-origin labels enter scoring.

Model 3 found the same 23 locations as Model 2 on failures. It put review first in seven cases. For example, in Scenario 04, an accepted contradiction at E12 scored 0.7628 (120 failures, 45 successes), ahead of the draft at E11 (0.7000) and the wrong order request at E7 (0.3651). This measures association with final failure. A downstream symptom can occur across many different defects.

#### Model 4 — Learning-to-rank ✅ Complete

The [LightGBM ranker](retail-store/rca/lambdamart.py) combines observations at each event and learns from comparisons within each execution. The 300 reference executions produced 180 groups with both positive and negative candidates, containing 525 events and 195 labeled origins. The other 75 healthy cases and 45 single-candidate cases supplied no ranking pairs. Features include event order among candidates, draft contradictions, propagated errors, evidence strength, downstream impact and Ochiai. Ties follow event order. The raw score has meaning only relative to other candidates in the execution.

Each validation fold holds out a whole family. Within the training partition each execution gets Ochiai scores computed without its family. Held-out candidates use statistics fitted on the training partition. The final benchmark uses all reference families for training and the frozen reference counts for inference.

| Held-out origin check | LambdaMART | Earliest anomaly |
| --- | ---: | ---: |
| First candidate is a labeled origin | 210/225 | 225/225 |
| First candidate is a labeled origin, multiple candidates only | 165/180 | 180/180 |

All 15 misses came from the order argument family. All 225 labeled cases included an origin in the top three. The earliest anomaly is always a labeled origin in v1, so this dataset provides no evidence that learning improves on that rule. Future cases should include benign anomalies preceding a later fault. These figures measure agreement with fixture labels. The Step 4 comparison below measures whether a correction at a ranked location passed the workflow checks.

The [Model 4 report](output/2026-12-30T05-49-09.388520Z/step3_fault_localization/model4_lambdamart/report.html) matches Model 2’s ordering on all nine failed executions. Scenario 09 retains a rejected draft. Inspect the local `model.txt` and `statistics.json` beside the report for the trained trees, feature gain, per-family results and reference scores.

</details>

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

#### Historical three-attempt experiment

The findings below describe the earlier evaluation of all 26 proposals. Of these, 21 implementations were faithful and five were partial.

<details>
<summary>Workflow outcomes and verification</summary>

| Outcome | Attempts | Criteria |
|---|---:|---|
| ✅ Passed | 8 | Clean workflow, exact final reply and passing healthy control |
| 🔵 Recovered | 1 | Verified fallback after a timeout, exact final reply and passing healthy control |
| ❌ Failed | 17 | Unresolved error, incorrect reply or incomplete verification |

All 15 attempts with exact final replies passed the healthy control. A more detailed reply can satisfy a proposal while failing the exact wording check.

- **06, Attempt 2** — The timeout remained visible at E9. The fallback at E10 matched the loaded record at E6, including order, status, delivery date and revision. The judge confirmed intent, correctness and recovery.
- **07, Attempt 1** — The successful lookup result filled the empty model input before drafting.
- **09** — A separate prevention check transferred the draft correction from 08. It is excluded from the 26 ranked attempts.

These results apply to the local fixtures.

</details>

<details>
<summary>How proposals are executed and evaluated</summary>

1. Generate one proposal per ranked location from observations, evidence IDs and detector findings. Exclude expected replies and ranking explanations. Freeze the proposal and target before implementation.
2. Compile the proposal into a restricted query. A second model call critiques it. Allow up to five retries. Only validated queries run, and unresolved critiques remain visible.
3. Replay from a fresh baseline with the original injection active. Record the source, target and before-and-after values. Assess fidelity separately from workflow success.
4. Stop after a clean pass or verified recovery. If all three attempts fail, Step 3 uses the original workflow and all previous attempts to rank three locations. The next round starts explicitly using the [experiment commands](retail-store/rca/experiments/__init__.py).

The interpreter runs inside the fixture process with language-level isolation. The audit corrected three model ratings after checking evidence sources and comparisons.

</details>

<details>
<summary>Anti-cheating safeguards for agentic execution</summary>

| Restriction | Enforcement |
| --- | --- |
| Ground-truth access | Never included in execution-agent inputs |
| Scenario names and injected faults | Hidden from the agent |
| Existing application code | Inaccessible |
| Predefined correction functions | Inaccessible |
| Original uncorrupted data | Inaccessible |
| Reversing fault injections | Injection remains outside the sandbox |
| Hardcoding expected answers | Require runtime evidence for replacement values |
| Accessing future workflow events | Restrict runtime data to the target stage |
| Modifying unrelated workflow stages | Stage-specific write permissions |
| Manipulating evaluation | Independent evaluator outside the sandbox |
| Filesystem, network and credentials | Denied |
| Replacing the original proposal | Immutable proposal and independent fidelity checks |

</details>

<details>
<summary>Iteration 1 · Execution fidelity, rule-based comparison and retries</summary>

#### 1. Execution fidelity results

Fidelity measures how closely each recorded change followed the original proposal. Workflow success is evaluated separately. Scenario 08 had only two ranked locations.

| Scenario | Attempt 1 | Attempt 2 | Attempt 3 |
|---|---|---|---|
| 02 | 🟠 Partial | ✅ Faithful | 🟠 Partial |
| 03 | ✅ Faithful | 🟠 Partial | ✅ Faithful |
| 04 | ✅ Faithful | ✅ Faithful | ✅ Faithful |
| 05 | ✅ Faithful | ✅ Faithful | 🟠 Partial |
| 06 | ✅ Faithful | ✅ Faithful | ✅ Faithful |
| 07 | ✅ Faithful | ✅ Faithful | ✅ Faithful |
| 08 | ✅ Faithful | ✅ Faithful | — |
| 10 | ✅ Faithful | 🟠 Partial | ✅ Faithful |
| 11 | ✅ Faithful | ✅ Faithful | ✅ Faithful |

#### 2. Comparison with the rule-based implementation

| Metric | Rule-based | Agentic |
|---|---:|---:|
| Faithful | 9 | **21** |
| Partial | 9 | **5** |
| No effect | 2 | **0** |
| Unsupported | 6 | **0** |
| Execution coverage | 76.9% | **100%** |
| Faithful execution rate | 34.6% | **80.8%** |
| Clean passes by scenario | 7/9 | **8/9** |
| 🔵 Recovered | Not rescored | **1/9** |
| Resolved including recoveries | Not rescored | **9/9** |

Both runs used the same 26 proposals. Each implementation received a separate manual audit.

#### 3. Implementation retries by attempt

Each count excludes the initial generation call. The agent made **110 retries** across 26 proposals, for **136 generation calls** in total. A zero means the first generation needed no retry. A dash means there was no proposal.

| Scenario | Attempt 1 | Attempt 2 | Attempt 3 | Total retries |
|---|---:|---:|---:|---:|
| 02 | 0 | 5 | 5 | 10 |
| 03 | 4 | 5 | 5 | 14 |
| 04 | 0 | 5 | 5 | 10 |
| 05 | 5 | 5 | 5 | 15 |
| 06 | 5 | 5 | 5 | 15 |
| 07 | 1 | 5 | 5 | 11 |
| 08 | 5 | 5 | — | 10 |
| 10 | 0 | 5 | 5 | 10 |
| 11 | 5 | 5 | 5 | 15 |
| **Total** | **25** | **45** | **40** | **110** |

</details>

## Next Iterations

### Top priority — Close the remaining execution fidelity gaps

- [x] Replay the 26 frozen proposals and verify that each changed the target.
- [x] Compare the private translator with bounded agent-generated queries. Preserve implementation attempts, runtime evidence and separate workflow evaluations.
- [ ] Support authorized fresh retrievals, compare revisions across sources and verify provenance for follow-up turns. Recheck the five partial implementations.
- [ ] Reduce false alarms from proposal critiques. In this run 21 of 26 proposals reached the retry limit without an accepted critique. A critique is advisory and never bypasses the independent safety validator.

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
| Enterprise simulation | Kubernetes + Argo CD | Separate environments, version deployments, and promote approved changes |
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

- Start with rules and a single-pass LLM as baselines. Compare fault localization, correction generation, and experiment selection separately while holding the other decisions fixed.
- Compare methods on the same held-out incidents, with the same budget and independent evaluator. Measure **the share of confirmed failures correctly diagnosed and fixed within budget without regressions**. Count unresolved incidents in the denominator.
- Track missed failures, false alarms, false claims of resolution, attempts, time, cost, and human intervention. Repeat trials to measure variability.
- As evidence accumulates, test whether retrieving past fixes, learning to rank causes, or using bandits or reinforcement learning to select experiments improves on simpler methods.

### When should automation stop?

- Define which changes the RCA agent can make, which require human review, and when to stop because of risk, insufficient evidence, or exhausted budgets.
- Keep evaluation criteria outside the agent’s control. Require evidence that a correction addresses the cause and works on unseen tasks before declaring resolution.
- When the cause remains uncertain, report competing explanations and the next test most likely to distinguish them.

</details>
