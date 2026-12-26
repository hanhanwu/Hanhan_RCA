# Automated Root Cause Analysis for Agentic Systems

## Goals

- Automatically detect when an agent fails to achieve its intended outcome.
- Identify where and why the failure originated, including any contributing factors.
- Find and verify fixes that address the root causes without disrupting other tasks.
- Explain what went wrong, what worked, and what remains uncertain, with evidence people can review.
- Determine which RCA approaches resolve failures most reliably with the least time, cost, and human intervention.

## Scenarios

[Compare all 11 retail support scenarios](scenarios.html) side by side to see where errors first appear and when the agent recovers.

## Iteration 1

Automate one complete investigation, from detecting a failed task to verifying a correction and explaining the cause. Run all experiments locally against the existing Parlant application. This iteration uses no sandbox and excludes PROD deployment and monitoring.

### Step 1 — Execute and collect traces ✅

Reuse Parlant and V1’s tracing capabilities. Record the task, intermediate decisions, tool calls and results, final response, and actual outcome for both successful and failed executions.

Keep successful runs for comparison. For example, compare how the agent selects an order when a customer has one order versus several. Look for the first difference that could explain the failure.

<details>
<summary>Browse all 11 scenarios and their execution records, raw traces, and ground truth</summary>

| ID | Scenario | Turns | Execution | Raw trace | Ground truth |
| --- | --- | ---: | --- | --- | --- |
| 01 | Baseline | 1 | [Execution](output/step1_execution_traces/2026-12-25T02-28-32.638661Z/executions/execution_01.json) | [Trace](output/step1_execution_traces/2026-12-25T02-28-32.638661Z/traces/execution_01.json) | [Ground truth](output/step1_execution_traces/2026-12-25T02-28-32.638661Z/ground_truth.json#L2) |
| 02 | Stale policy | 1 | [Execution](output/step1_execution_traces/2026-12-25T02-28-32.638661Z/executions/execution_02.json) | [Trace](output/step1_execution_traces/2026-12-25T02-28-32.638661Z/traces/execution_02.json) | [Ground truth](output/step1_execution_traces/2026-12-25T02-28-32.638661Z/ground_truth.json#L26) |
| 03 | Stale memory | 3 | [Execution](output/step1_execution_traces/2026-12-25T02-28-32.638661Z/executions/execution_03.json) | [Trace](output/step1_execution_traces/2026-12-25T02-28-32.638661Z/traces/execution_03.json) | [Ground truth](output/step1_execution_traces/2026-12-25T02-28-32.638661Z/ground_truth.json#L48) |
| 04 | Wrong order | 1 | [Execution](output/step1_execution_traces/2026-12-25T02-28-32.638661Z/executions/execution_04.json) | [Trace](output/step1_execution_traces/2026-12-25T02-28-32.638661Z/traces/execution_04.json) | [Ground truth](output/step1_execution_traces/2026-12-25T02-28-32.638661Z/ground_truth.json#L88) |
| 05 | Wrong backend result | 1 | [Execution](output/step1_execution_traces/2026-12-25T02-28-32.638661Z/executions/execution_05.json) | [Trace](output/step1_execution_traces/2026-12-25T02-28-32.638661Z/traces/execution_05.json) | [Ground truth](output/step1_execution_traces/2026-12-25T02-28-32.638661Z/ground_truth.json#L112) |
| 06 | Tool timeout | 1 | [Execution](output/step1_execution_traces/2026-12-25T02-28-32.638661Z/executions/execution_06.json) | [Trace](output/step1_execution_traces/2026-12-25T02-28-32.638661Z/traces/execution_06.json) | [Ground truth](output/step1_execution_traces/2026-12-25T02-28-32.638661Z/ground_truth.json#L135) |
| 07 | Missing tool result | 1 | [Execution](output/step1_execution_traces/2026-12-25T02-28-32.638661Z/executions/execution_07.json) | [Trace](output/step1_execution_traces/2026-12-25T02-28-32.638661Z/traces/execution_07.json) | [Ground truth](output/step1_execution_traces/2026-12-25T02-28-32.638661Z/ground_truth.json#L158) |
| 08 | Wrong draft | 1 | [Execution](output/step1_execution_traces/2026-12-25T02-28-32.638661Z/executions/execution_08.json) | [Trace](output/step1_execution_traces/2026-12-25T02-28-32.638661Z/traces/execution_08.json) | [Ground truth](output/step1_execution_traces/2026-12-25T02-28-32.638661Z/ground_truth.json#L180) |
| 09 | Review recovery | 1 | [Execution](output/step1_execution_traces/2026-12-25T02-28-32.638661Z/executions/execution_09.json) | [Trace](output/step1_execution_traces/2026-12-25T02-28-32.638661Z/traces/execution_09.json) | [Ground truth](output/step1_execution_traces/2026-12-25T02-28-32.638661Z/ground_truth.json#L204) |
| 10 | Stale order in follow up | 3 | [Execution](output/step1_execution_traces/2026-12-25T02-28-32.638661Z/executions/execution_10.json) | [Trace](output/step1_execution_traces/2026-12-25T02-28-32.638661Z/traces/execution_10.json) | [Ground truth](output/step1_execution_traces/2026-12-25T02-28-32.638661Z/ground_truth.json#L229) |
| 11 | Stale version | 3 | [Execution](output/step1_execution_traces/2026-12-25T02-28-32.638661Z/executions/execution_11.json) | [Trace](output/step1_execution_traces/2026-12-25T02-28-32.638661Z/traces/execution_11.json) | [Ground truth](output/step1_execution_traces/2026-12-25T02-28-32.638661Z/ground_truth.json#L270) |

</details>

### Step 2 — Detect failures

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
<summary>Step 2 detection results — 8 of 11 scenarios flagged</summary>

[Open the interactive Step 2 report](output/step2_failure_detection/2026-12-26T04-15-07.031563Z/report.html)

Across 17 turns, deterministic checks flagged 7 failures and the LLM judge flagged 22. One scenario showed recovery. Multiple checks can fail in the same turn.

The baseline passed. Both detectors missed two incorrect outcomes, **02 Stale policy** and **05 Wrong backend result**. In Scenario 02, the judge accepted the $8.95 fee because it matched the retrieved policy. The expected fee was $6.95.

The judge marked policy compliance **No Need** on 16 turns because no policy decision was required. **N/A** is reserved for a required policy that is unavailable for evaluation.

</details>

### Step 3 — Localize the suspected fault

Compare the failed trace with the expected behavior and similar successful traces. Ask the RCA agent to investigate these questions.

- Where did execution first diverge from expected behavior?
- Which component produced the incorrect result?
- Which upstream inputs or decisions influenced that component?
- What other explanations fit the evidence?
- Which experiment would distinguish those explanations?

Rank **up to three suspected fault locations**. For each, cite the supporting trace events and propose a test. The first visible error may originate further upstream, involve multiple components, or depend on information missing from the trace.

🌟 **Fault localization** — Compare LLM analysis, trace comparison, statistical fault localization, and learning-to-rank by how often each places the true fault in the top three.

### Step 4 — Iteratively experiment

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
