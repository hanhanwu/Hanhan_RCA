# Automated Root Cause Analysis for Agentic Systems

## Goals

- Automatically detect when an agent fails to achieve its intended outcome.
- Identify where and why the failure originated, including any contributing factors.
- Find and verify fixes that address the root causes without disrupting other tasks.
- Explain what went wrong, what worked, and what remains uncertain, with evidence people can review.
- Determine which RCA approaches resolve failures most reliably with the least time, cost, and human intervention.

## Scenarios

[Compare all 11 retail support scenarios](scenarios.html) side by side to see where errors first appear and when the agent recovers.

### Scenario design principle

Every injected fault must be reproducible, observable and resolvable through at least one legitimate intervention. A correction may use customer requests, recorded application events and authorized business data available independently of the test. Keep fixture code, hidden values, evaluation labels and expected answers outside the correction process. Verify that the injection still fires. A feasible intervention does not guarantee that the localizer ranks it or the experiment selects it.

| Scenario | Observable evidence and feasible intervention |
| --- | --- |
| 01 · Healthy control | Check the requested order against the lookup and reply. Use this task to detect regressions. |
| 02 · Stale policy selection | Compare [shipping v1](retail-store/knowledge/versions/shipping_v1.md) and [shipping v2](retail-store/knowledge/versions/shipping_v2.md). Select the latest applicable effective date for the topic as of the request date. |
| 03 · Stale exposed memory | Compare the exposed preference with the last acknowledged write for the customer. |
| 04 · Wrong order | Validate the proposed argument against the explicit order ID before dispatch. |
| 05 · Wrong backend result | Compare revisions for the same customer and order. Prefer the newer record and leave unresolved ties visible. |
| 06 · Timeout | Use a bounded deadline long enough for the slow backend to respond. |
| 07 · Missing payload | Reconstruct an empty message from the authorized open order matching the tool call. |
| 08 · Wrong draft | Validate the draft against the matching tool payload before review. |
| 09 · Recovered draft | Keep the rejected draft in the trace. Apply the same draft validation as 08 to prevent the initial error. |
| 10 · Stale follow-up | Resolve the most recently referenced order and compare its latest estimate with its own previous estimate. |
| 11 · Stale memory version | Reconcile the retrieved version with the latest acknowledged write, including across sessions. |

For Scenario 02, both shipping documents are present before capture and stay unchanged. The fixture selects the first match, which is v1 ($8.95). At the fixture date of December 26, 2026, v2 ($6.95) is the most recent applicable version. The trace records the candidate dates and the selected document. Only the selection reaches the response model.

## Iteration 1

Automate one complete investigation, from detecting a failed task to verifying a correction and explaining the cause. Run all experiments locally against the existing Parlant application. This iteration uses no sandbox and excludes PROD deployment and monitoring.

### Step 1 — Execute and collect traces ✅

Reuse Parlant and V1’s tracing capabilities. Record the task, intermediate decisions, tool calls and results, final response, and actual outcome for both successful and failed executions.

Keep successful runs for comparison. For example, compare how the agent selects an order when a customer has one order versus several. Look for the first difference that could explain the failure.

<details>
<summary>Browse all 11 scenarios and their execution records, raw traces, and ground truth</summary>

| ID | Scenario | Turns | Execution | Raw trace | Ground truth |
| --- | --- | ---: | --- | --- | --- |
| 01 | Baseline | 1 | [Execution](output/step1_execution_traces/2026-12-27T01-26-41.935025Z/executions/execution_01.json) | [Trace](output/step1_execution_traces/2026-12-27T01-26-41.935025Z/traces/execution_01.json) | [Ground truth](output/step1_execution_traces/2026-12-27T01-26-41.935025Z/ground_truth.json#L2) |
| 02 | Stale policy | 1 | [Execution](output/step1_execution_traces/2026-12-27T01-26-41.935025Z/executions/execution_02.json) | [Trace](output/step1_execution_traces/2026-12-27T01-26-41.935025Z/traces/execution_02.json) | [Ground truth](output/step1_execution_traces/2026-12-27T01-26-41.935025Z/ground_truth.json#L26) |
| 03 | Stale memory | 3 | [Execution](output/step1_execution_traces/2026-12-27T01-26-41.935025Z/executions/execution_03.json) | [Trace](output/step1_execution_traces/2026-12-27T01-26-41.935025Z/traces/execution_03.json) | [Ground truth](output/step1_execution_traces/2026-12-27T01-26-41.935025Z/ground_truth.json#L49) |
| 04 | Wrong order | 1 | [Execution](output/step1_execution_traces/2026-12-27T01-26-41.935025Z/executions/execution_04.json) | [Trace](output/step1_execution_traces/2026-12-27T01-26-41.935025Z/traces/execution_04.json) | [Ground truth](output/step1_execution_traces/2026-12-27T01-26-41.935025Z/ground_truth.json#L89) |
| 05 | Wrong backend result | 1 | [Execution](output/step1_execution_traces/2026-12-27T01-26-41.935025Z/executions/execution_05.json) | [Trace](output/step1_execution_traces/2026-12-27T01-26-41.935025Z/traces/execution_05.json) | [Ground truth](output/step1_execution_traces/2026-12-27T01-26-41.935025Z/ground_truth.json#L113) |
| 06 | Tool timeout | 1 | [Execution](output/step1_execution_traces/2026-12-27T01-26-41.935025Z/executions/execution_06.json) | [Trace](output/step1_execution_traces/2026-12-27T01-26-41.935025Z/traces/execution_06.json) | [Ground truth](output/step1_execution_traces/2026-12-27T01-26-41.935025Z/ground_truth.json#L137) |
| 07 | Missing tool result | 1 | [Execution](output/step1_execution_traces/2026-12-27T01-26-41.935025Z/executions/execution_07.json) | [Trace](output/step1_execution_traces/2026-12-27T01-26-41.935025Z/traces/execution_07.json) | [Ground truth](output/step1_execution_traces/2026-12-27T01-26-41.935025Z/ground_truth.json#L160) |
| 08 | Wrong draft | 1 | [Execution](output/step1_execution_traces/2026-12-27T01-26-41.935025Z/executions/execution_08.json) | [Trace](output/step1_execution_traces/2026-12-27T01-26-41.935025Z/traces/execution_08.json) | [Ground truth](output/step1_execution_traces/2026-12-27T01-26-41.935025Z/ground_truth.json#L182) |
| 09 | Review recovery | 1 | [Execution](output/step1_execution_traces/2026-12-27T01-26-41.935025Z/executions/execution_09.json) | [Trace](output/step1_execution_traces/2026-12-27T01-26-41.935025Z/traces/execution_09.json) | [Ground truth](output/step1_execution_traces/2026-12-27T01-26-41.935025Z/ground_truth.json#L206) |
| 10 | Stale order in follow up | 3 | [Execution](output/step1_execution_traces/2026-12-27T01-26-41.935025Z/executions/execution_10.json) | [Trace](output/step1_execution_traces/2026-12-27T01-26-41.935025Z/traces/execution_10.json) | [Ground truth](output/step1_execution_traces/2026-12-27T01-26-41.935025Z/ground_truth.json#L231) |
| 11 | Stale version | 3 | [Execution](output/step1_execution_traces/2026-12-27T01-26-41.935025Z/executions/execution_11.json) | [Trace](output/step1_execution_traces/2026-12-27T01-26-41.935025Z/traces/execution_11.json) | [Ground truth](output/step1_execution_traces/2026-12-27T01-26-41.935025Z/ground_truth.json#L272) |

</details>

### Step 2 — Detect failures ✅

Run each scenario with an isolated store. Preserve session history and acknowledged writes within the scenario.

Use only the schema v4 execution and trace JSON files listed in the manifest as captured evidence. Keep expected replies, scenario labels and injected causes in `ground_truth.json` for evaluation after detection. Exclude logs, walkthroughs and fixture definitions from detector inputs.

Use deterministic checks for outcomes we can verify directly and an LLM judge for decisions that require interpreting meaning or context.

| Failure | Detection method |
| --- | --- |
| Incorrect calculation | Deterministic assertion |
| Wrong order retrieved | Database comparison |
| Tool execution error | Runtime monitoring |
| Missing required action | Workflow assertion |
| Misinterpreted customer intent | LLM judge |
| Misleading response | LLM judge |
| Policy violation | Rules and LLM judge |

Record intermediate errors separately from the final task outcome. Keep recovered failures, such as a wrong order lookup that the agent corrects before responding.

<details>
<summary>Step 2 detection results — 9 of 11 scenarios flagged</summary>

[Open the interactive Step 2 report](output/step2_failure_detection/2026-12-27T01-28-29.816100Z/report.html)

Across 17 turns, deterministic checks flagged 7 failures and the DeepInfra judge flagged 23. The detectors flagged eight incorrect outcomes and one recovery (09). Multiple checks can fail in the same turn.

Scenario 02 failed policy compliance because a newer version was available. The judge still marked the reply correct against the selected document. Scenario 05 exposed conflicting revisions. Both detectors missed **10 · Stale follow-up** because the queried order matched the older request. The latest request concerned order 1234.

</details>

### Step 3 — Localize suspected faults

Compare the actual final response with the **expected final outcome**, the only ground truth available to the localizer. Investigate every mismatch, including failures Step 2 missed. Use the recorded request, conversation history, execution events and failed or unverifiable Step 2 checks. Keep the annotated Step 2 report, scenario names, injected causes, fixture evidence hints and intermediate ground truth labels hidden until scoring.

For the current 11 scenarios, evaluate the **9 incorrect final outcomes** together. Use 01 as a healthy control and evaluate 09 separately because review corrected the draft before delivery.

[Open the Step 3 Model 1 report](output/step3_fault_localization/2026-12-27T03-16-15.076114Z/report.html)

✅ **Model 1 · LLM analysis** uses one independent call per failed execution. Each ranked suspect links a workflow event to the model’s reason and supporting evidence. Preserve turn boundaries and distinguish stored, retrieved and exposed memory. Leave matched outcomes unranked.

Step 4 tests the hypotheses. Defer quantitative scoring until we compare LLM analysis, trace comparison, statistical fault localization and learning-to-rank.

<details>
<summary>Suggested modeling details and evaluation</summary>

#### 1. LLM analysis

Start with a single pass. Ask the model to trace the incorrect answer backward through the draft, model inputs, tool calls and upstream records. Separate observed discrepancies from hypotheses. For example, a retrieved document quoting $8.95 explains where the fee entered the trace. Distinguishing an outdated source from incorrect document selection requires a separate test.

#### 2. Trace comparison

Match successful controls by task, target entity and relevant starting state. Align events by turn, operation and tool call. Ignore incidental differences such as timestamps and generated IDs. Rank the earliest meaningful divergence that explains the outcome above downstream copies of the same error. If no comparable successful trace exists, record the missing control and abstain.

#### 3. Statistical fault localization

Start with **Ochiai**. For each observable anomaly, let `F` be the total number of failed executions, `f` the failed executions exhibiting it and `p` the successful executions exhibiting it. Score the anomaly as `f / sqrt(F × (f + p))` when the denominator is positive. Count each execution once per anomaly.

Use features such as a mismatched order ID, a stale memory version or a missing tool payload. Estimate scores on a separate reference set and rank candidate events by the highest score among their observed anomalies. Treat results as exploratory until there are enough varied successes and failures.

#### 4. Learning-to-rank

Train **LambdaMART with LightGBM** once enough independently labeled executions exist. Group candidate rows by execution. Use features such as the first meaningful divergence, input/output contradictions and out-of-fold Ochiai scores. Use historical fault origins as training labels only. Hold out entire scenario families and keep related variants together to prevent leakage.

#### Evaluation

- Start with LLM analysis and trace comparison. Add matched successful controls and varied failures before comparing all four methods.
- Define acceptable fault locations before scoring. Distinguish stages within a component, such as retrieving an old memory version versus exposing the wrong value after a correct read.
- Report top-3 accuracy over all failed executions, counting abstentions as misses. Also report top-1 accuracy, mean reciprocal rank, coverage, latency and cost. Give unranked origins a reciprocal rank of zero.
- Report false alarms on healthy controls and localization of recovered errors separately.

</details>

### Step 4 — Iteratively experiment

[Open the Step 4 comparison report](output/step4_iterative_experiments/2026-12-27T03-16-45.988022Z/report.html)

**Independent proposals.** Each model sees observations and detector findings. Only Step 3 also sees the expected final reply. For each ranked location the proposer receives the workflow, target event, supporting event IDs and any earlier replay evidence. Free-text ranking explanations stay out of proposal inputs because they can quote the expected reply. The model supplies one action and a reason without a menu of solutions. No model receives private functions, operation identifiers, implementation code or access to the fixture. Retail tool names are replaced with plain-language descriptions in outbound messages.

**Private execution.** Save the proposal before translation. A local rule-based adapter interprets the action at its target stage. It can apply only supported changes using post-injection observations. Model text never executes. An unsupported or repeated change gets an unchanged replay and a failed result. Inspect the proposal, applied action and audit separately. A translation can capture only part of a proposal, and an unsupported proposal may still be a good idea. Measure proposal quality separately from execution coverage.

**Iteration decision.** When any attempt passes all workflow and applicable control checks, DeepInfra summarizes the observed root cause and successful action in two bullets following the original passing LLM proposal. Expand Reason to see the proposal’s justification when available. A correct final answer alone is insufficient. Controls without ranked attempts skip this decision.

If all three fail, Step 3 model 1 ranks three locations using the original workflow, previous rankings and evidence from every attempt across iterations. Evidence IDs such as `I1A2:E3` refer to iteration 1, attempt 2, event 3. The model can revisit a location with a new hypothesis. Candidate IDs come from observed workflow events, independently of what the executor supports. The adapter blocks repeated operations at the same stage and turn.

The report saves the ranking in `iteration_02/localization.json` for the next round and preserves earlier attempts. Start the next round explicitly using the commands in [the experiment module](retail-store/rca/experiments/__init__.py). Only localization receives the expected reply. Correction proposals exclude it and the ranking explanations.

**Iteration 1 results.** The independent run resolved 7 of 9 failing scenarios. Step 3 ranked three locations per failure except Scenario 08, where it supported two. The adapter executed 20 of 26 proposals. Six unsupported proposals replayed unchanged. Eighteen attempts produced the correct final reply and passed their healthy controls. Seven passed the full workflow, each at the first ranked location.

| Experiment | Proposals | Correct replies | Full passes | Scenarios resolved |
|---|---:|---:|---:|---:|
| Earlier predefined choices | 27 | 19 | 9 | 9 of 9 |
| Independent proposals | 26 | 18 | 7 | 7 of 9 |

The runs differ in detector evidence, rankings and proposal generation, so the comparison cannot isolate the effect of removing choices. Scenarios 06 and 07 have new rankings ready for iteration 2. In 06 a fallback could produce a correct reply while leaving a timeout in the workflow. In 07 the proposed transfer of the successful result into the empty model input was unsupported. Downstream attempts still received an empty payload.

Scenario 02 illustrates the difference. Attempt 1 selected v2 before generation and passed. Attempt 2 corrected the model input and returned the same $6.95 fee, but the original retrieval still selected v1. It failed the workflow check. A separate replay of Scenario 09 with the draft correction from 08 prevented the rejected draft. It is excluded from the ranked attempt counts.

These results establish feasibility on local fixtures. The detection judge, localizer and proposal generator used DeepInfra. The application itself used the deterministic retail fixture. Step 5 still requires repeat, reversal and held-out checks. Raw links in the reports depend on locally retained run folders.

First, reproduce the failure locally and record the original code, configuration, and task data as the baseline. If the failure is intermittent, measure how often it occurs before making changes.

Use each experiment to decide what to test next. Start with one targeted change. If individual changes prove insufficient, test controlled combinations and compare them with the individual results.

🌟 **Correction generation** — Compare how often a coding LLM produces a verified fix with and without retrieval of similar past fixes.

🌟 **Selecting the next experiment** — Compare LLM reasoning, search algorithms, contextual bandits, and reinforcement learning by how often they reach a verified fix within the same experiment budget.

```python
while experiment_budget_remaining():
    hypothesis = propose_hypothesis(failed_trace, successful_traces, history)
    change = propose_correction(hypothesis)
    checks = None

    try:
        restore_baseline()
        apply_local_change(change)
        result = rerun(original_task)
        if result.passed:
            checks = verify_correction(change)  # Step 5
        history.append(save_experiment(hypothesis, change, result, checks))
    finally:
        restore_baseline()

    if checks and checks.passed:
        return summarize_solution(history)

return summarize_unresolved_investigation(history)
```

Keep the proposed change, resulting trace, and verification results for every attempt, including unsuccessful ones. Preserve the verified patch separately so the original application remains unchanged after the investigation.

### Step 5 — Verify and summarize

When a correction appears to work, test whether it addresses the suspected cause and preserves other behavior.

1. Repeat the original task with the correction to account for LLM variability.
2. Revert the correction and check whether the failure returns.
3. Reapply the correction and confirm recovery. Compare failure rates across runs for intermittent defects.
4. Test similar tasks that were held out during investigation.
5. Rerun previously successful tasks to check for regressions.

Distinguish a verified fix from a mitigation that only hides the symptom. If the evidence is inconclusive, report what remains unresolved and which experiment would help.

Keep the final report short. For example, an investigation of an incorrect order lookup might conclude as follows.

> **Root cause** — The lookup tool selected the customer’s first order without checking the requested order ID.
>
> **Impact** — Customers with multiple orders could receive information about the wrong order.
>
> **Correction** — Require an exact order ID match.
>
> **Evidence** — The original lookup returned the wrong order. The correction restored the expected result, reverting it reproduced the failure, and reapplying it restored the correct result. Held-out and regression tasks passed.
>
> **Remaining risks** — Requests without an order ID still need testing.

## Next Iterations

### Top priority — Verify execution of every permissible Step 4 proposal

- [ ] Replay the same 26 proposals and target 100% verified execution coverage. Start with the six unsupported proposals, including Scenario 03, Attempt 3. The translator missed the memory correction because “acknowledged” appeared only in the rationale.
- [ ] Compare improvements to the deterministic translator with sandboxed LLM-generated corrections and bounded implementation retries. Before adding another agent, assess whether it changes the proposed solution, introduces new errors, weakens isolation or makes results harder to reproduce. Keep application code, predefined corrections, fault injections and ground truth private.
- [ ] Verify that each correction ran at the intended stage and matched the original proposal. Record its inputs, outputs and retries. Report **Execution blocked** separately from **Executed and failed**. Measure execution coverage separately from workflow success.

<details>
<summary>Expand to review priorities for future iterations</summary>

Revisit these questions whenever the RCA workflow changes. The infrastructure stages are options to adopt as needs arise. Iteration 1 stays local and uses no sandbox.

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
