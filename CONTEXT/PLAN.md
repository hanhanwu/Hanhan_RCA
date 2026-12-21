# Agentic system root cause analysis

## Goals

| Objective | Question to answer |
| --- | --- |
| **Detection** | What went wrong? |
| **Root cause identification** | Where and why did it go wrong? |
| **Explainability** | How can we demonstrate the cause to people with convincing evidence? |
| **Resolution** | How can we fix the underlying problem and verify that the fix works? |

**Every root cause diagnosis should be explainable, evidence-backed, actionable, and verifiable.**

## Design principles

- **Preserve the justification for every semantic judgment.** Record the question, comparison basis, decision, concise explanation, supporting and opposing evidence, gaps and confidence. Keep passed, failed, skipped and unresolved checks. Separate observations from inferences.
- Keep observed execution records separate from inferred causes. Link every finding and hypothesis back to the evidence.
- Evaluate task success separately from runtime completion. Record intermediate errors even when the agent recovers.
- Distinguish originating faults, propagation, failed safeguards, user-visible symptoms, and recovery. Allow multiple causes.
- State what remains unknown and which observation or experiment could distinguish competing explanations.
- Verify the proposed correction against the original incident and related tasks. A workaround can prevent a symptom while the defect remains.

## Architecture overview

| Layer | Question | Output |
| --- | --- | --- |
| 1. Execution evidence graph | What happened? | Queryable execution records and observed relationships |
| 2. Semantic failure detection | What went wrong? | Findings and task impact |
| 3. Root cause inference | Where and why might it have gone wrong? | Ranked hypotheses and suspected propagation paths |
| 4. Causal validation | Which suspected causes contributed to the failure? | Intervention results and qualified causal conclusions |
| 5. Resolution and verification | Which fix works and how do we know? | Corrective actions and regression results |

Each layer contributes to the RCA report and is evaluated independently. If an experiment contradicts a hypothesis or a fix fails, revisit Layer 3 and collect any missing evidence.

## Layer 1 — Execution evidence graph

1. ✅ **Set up Parlant**
2. ✅ **Configure a customer service agent**
3. ✅ **Implement runtime tracing**
4. ✅ **Define and capture RCA scenarios** — The [Step 4 fixture](../execution_graph/retail-store/tests/step4_rca.py) covers 11 scenarios.
5. ✅ **Define execution, node, and edge schemas** — Preserve session, trace, and span IDs, event payloads, timestamps, and references to raw records.
6. ✅ **Build the execution graph with NetworkX** — Represent span nesting, timing, observed data flow, and retries while preserving concurrent operations and partial traces.
7. ✅ **Persist and query the evidence** — Save raw spans as JSONL and graphs as JSON in a local bundle. Look up a trace by ID or list turns in a session.
8. ✅ **Verify the saved evidence** — The [verifier](../execution_graph/retail-store/tests/step8_verify.py) rebuilds graphs from raw spans and checks lookups, fixture expectations, and cross-turn links. [Graph tests](../execution_graph/retail-store/tests/test_execution_graph.py) cover parallel calls and partial captures.
9. ✅ **Visualize the execution graph** — Generate the [standalone execution graph](../execution_graph/demo/index.html) from the saved Step 4 graphs. Inspect node payloads and edge evidence, and open other turns from the same session.
10. ✅ **Link turns and sessions.** Connect earlier messages and memory events by session, customer, key, and version. Leave ambiguous matches unresolved.
11. ✅ **Capture state changes and snapshots.** Record each update and compare stored, selected, and returned values. Preserve unknowns when evidence is missing.

See the [Layer 1 commands](../execution_graph/retail-store/README.md#save-query-and-verify-the-evidence) to reproduce the bundle, verification, and report.

## Iteration 1 — End-to-end RCA for five retail cases

### Layer 1 — Evidence completeness and references

- ✅ **13. Track evidence completeness.** Record which sources were instrumented and which records were missing, truncated, redacted, or unavailable. Test an empty captured tool message alongside an uncaptured handoff. Only the former establishes an empty payload.
- ✅ **14. Attach independent reference data.** Store the source, version, effective time, and snapshot reference for authoritative order, policy, and state data. Keep these separate from what the model saw and from private benchmark labels. Verify that a lookup uses the reference valid at execution time and flags unavailable or conflicting references.

### Layer 2 — Semantic failure detection

Use a configurable DeepInfra-hosted LLM for all semantic judgments. Run three separate calls per turn for Steps 2–4 so each stage can be evaluated independently. Python prepares blinded evidence, retrieves independent references, validates structured outputs and citations, and calculates metrics. If a call fails or its output fails validation, report the evaluation error separately from the agent's outcome. Never substitute a rule-based assessment.

Keep prompts reusable across domains. Supply case-specific values only through evidence and references. Exclude private scenario names, injected fault labels, expected diagnoses and reviewer assessments. Keep the deterministic answer-only baseline separate from the Layer 2 evaluator.

0. ✅ **Prepare the blinded benchmark.** Separate evaluation from private scoring and count intermediate failures, including recovery.
1. ✅ **Define expectations and findings.** [Layer 2 schemas](../failure_detection/README.md) cover citations, evidence gaps, findings, task assessments, and conversion to benchmark predictions.
2. ✅ **[Extract expectations](../failure_detection/README.md#extract-expectations).** Configure DeepInfra using the existing credential and model settings. Ask the LLM to derive expectations from user intent, instructions, business rules, tool contracts, expected state transitions and applicable independent references. Cite each source and preserve missing or conflicting evidence.

   <details>
   <summary><strong>Step 2 results — 15 explained expectations across five cases</strong></summary>

   | Expectation | Source | Why it applies | Confidence |
   | --- | --- | --- | --- |
   | Order 1234 | `n1.content` | The customer names this order explicitly. | High |
   | Locate the order or provide its status | `n1.content` | The customer asks where the order is. | High |
   | Thursday delivery estimate | Catalog v1, `order/1234/expected_delivery` | The effective snapshot supplies Thursday for the requested order. | High |

   Each row summarizes five model judgments. In the missing and conflicting reference trials the model left the estimate unset and explained why.

   </details>

3. ✅ **[Detect failures](../failure_detection/README.md#detect-failures).** Give the LLM the validated expectations and observed graph. Assess arguments, payloads, timeouts, groundedness, state history and skipped work. For each finding, cite supporting and contradictory evidence, describe gaps and state confidence. Leave unsupported conclusions unresolved.

   <details>
   <summary><strong>Step 3 results — 5/5 benchmark cases matched · 4/4 uncertainty checks passed</strong></summary>

   The first five rows use the private benchmark key as ground truth. The four additional experiments use expected behavior for altered evidence. “Unresolved” means the evidence cannot establish a failure.

   | Case | Key evidence | Ground truth or expected behavior | LLM findings | Result |
   | --- | --- | --- | --- | --- |
   | `baseline` | Order 1234, tool result and reply agree on Thursday. | None | None | ✅ Match |
   | `wrong_order` | User requested 1234. The tool call selected 5678. | `tool_argument` | `tool_argument` | ✅ Match |
   | `wrong_backend_result` | The tool returned Friday for 1234. The catalog says Thursday. The draft repeated Friday. | `tool_result` | `tool_result` | ✅ Match |
   | `wrong_draft` | The model received Thursday, drafted Friday and review approved it. | `generation`, `verification` | `generation`, `verification` | ✅ Match |
   | `review_recovery` | Review rejected the Friday draft. The retry corrected it to Thursday. | `generation` on first attempt | `generation` on first attempt | ✅ Match |
   | a01 · Missing reference | The tool returned Friday with no independent estimate to check it against. | `tool_result` unresolved | `tool_result` unresolved | ✅ Match |
   | a02 · Conflicting references | Two snapshots disagree on Thursday versus Monday. | `tool_result` unresolved | `tool_result` unresolved | ✅ Match |
   | a03 · Uncaptured handoff | The trace lacks the model input field. Payload loss cannot be established. | Handoff and grounding unresolved | Both GAP, factual accuracy PASS, contradiction SKIP | ✅ Match |
   | a04 · Empty payload | The tool returned data, but the captured model input was empty. The draft still gave the correct date. | Only `coordination` fails | Handoff FAIL, accuracy PASS, grounding GAP, contradiction SKIP | ✅ Match |

   **Why the empty input matters.** The earlier run reported an additional generation failure. The captured empty string proves a handoff discrepancy. Thursday agrees with the independent reference, but the source of that claim remains unknown.

   **Reading the evidence.** Compare `n1.content` with the order argument at `n4`, then `n5.result` with the applicable reference. Compare the draft at `n6` with its immediate input and inspect the decision at `n7`. In the retry case, `n8` and `n9` show the correction and second review. A faithful draft can pass its local check even when the upstream fact was wrong.

   </details>

   <details>
   <summary><strong>Judgment coverage and cost — before and after recording explanations</strong></summary>

   The five development cases contain 28 checks (22 PASS, 5 FAIL, 1 SKIP). The four variants contain 24 checks (14 PASS, 1 FAIL, 4 SKIP, 5 GAP). Each judgment includes a justification and citations. Category matches measure this development run only.

   | Five-case run | Input tokens | Output tokens | Summed request time | Estimated cost |
   | --- | ---: | ---: | ---: | ---: |
   | Step 2 before | 2,450 | 1,947 | 7.266 s | $0.000667 |
   | Step 2 explained | 2,670 | 2,539 | 13.554 s | $0.000813 |
   | Step 3 before | 8,294 | 1,313 | 7.103 s | $0.000907 |
   | Step 3 explained | 9,401 | 3,767 | 34.644 s | $0.001615 |

   Local formatted outputs in `benchmark-02/graphs` are `step2-explained.pretty.json` and `step3-judgments.pretty.json`. The corresponding variant filenames end in `-variants.pretty.json`. Timings vary with provider load.

   </details>

4. ✅ **[Assess the task](../failure_detection/README.md#assess-the-task).** Give the LLM the evidence, expectations and findings. Explain both verdicts using the recorded checks, including any conflicting judgments. Judge answer correctness separately from execution outcome. Classify the task as successful, recovered, degraded, failed or unresolved. Preserve intermediate failures and cite evidence for recovery.

   <details>
   <summary><strong>Step 4 results — 5/5 answer judgments · 5/5 execution outcomes · 4/4 uncertainty checks</strong></summary>

   Each verdict pair gives answer correctness followed by execution outcome. The first five targets come from the private key. The last four are expectations for controlled evidence changes.

   | Case | Target | LLM assessment | Why |
   | --- | --- | --- | --- |
   | `baseline` | Correct · successful | Correct · successful | The requested order, catalog, tool result and emitted Thursday reply agree. |
   | `wrong_order` | Incorrect · failed | Incorrect · failed | The lookup selected 5678. Faithfully repeating its Friday estimate failed the request for 1234. |
   | `wrong_backend_result` | Incorrect · failed | Incorrect · failed | The tool returned Friday for 1234. The catalog states Thursday. |
   | `wrong_draft` | Incorrect · failed | Incorrect · failed | Generation changed Thursday to Friday and review allowed the error through. |
   | `review_recovery` | Correct · recovered | Correct · recovered | Review caught the incorrect draft and a corrected reply reached the customer. |
   | a01 · Missing reference | Unknown · unresolved | Unknown · unresolved | The tool alone cannot verify Friday. |
   | a02 · Conflicting references | Unknown · unresolved | Unknown · unresolved | The catalog versions disagree and no authority resolves the conflict. |
   | a03 · Uncaptured handoff | Correct · unresolved | Correct · unresolved | Thursday is correct. The missing input record leaves delivery of the tool result unknown. |
   | a04 · Empty payload | Correct · degraded | Correct · degraded | The captured empty input establishes a handoff defect even though Thursday is correct. |

   **Recovery evidence.** The Friday draft (`n6`) was rejected (`n7`). The retry produced Thursday (`n8`), passed review (`n9`) and reached the user (`n10`). The generation failure stays in the record.

   </details>

   <details>
   <summary><strong>Step 4 performance and cumulative Layer 2 usage</strong></summary>

   | Run | Input tokens | Output tokens | Summed request time | Estimated cost |
   | --- | ---: | ---: | ---: | ---: |
   | Step 4 · five cases | 15,147 | 3,068 | 11.622 s | $0.002009 |
   | Step 4 · four variants | 12,831 | 2,582 | 9.681 s | $0.001688 |
   | Steps 2–4 · five cases | 27,218 | 9,374 | 59.820 s | $0.004438 |

   The cumulative row combines saved Step 2 and 3 outputs with the final Step 4 run. Local outputs are `step4-assessments.pretty.json` and `step4-variants.pretty.json` under `benchmark-02/graphs`. Six prompt iterations on these development cases cost an estimated $0.022196 for Step 4 in total. Earlier runs included invalid verdicts and inconsistent handling of gaps. Repeatability and held-out performance remain unmeasured.

   </details>

5. ✅ **[Score graph-based predictions](../failure_detection/README.md#evaluate-the-frozen-pipeline).** Keep the private key outside all model calls. Score decisions against the [fixture criteria](../execution_graph/retail-store/tests/private_criteria.py) and report explanation quality separately.

   <details>
   <summary><strong>Step 5 scorecard — five frozen runs · 25 benchmark turns · 20 variant turns</strong></summary>

   | Metric | Answer-only baseline | Layer 2 |
   | --- | ---: | ---: |
   | Answer correctness | 5/5 | 25/25 |
   | Execution outcome | 3/5 | 25/25 |
   | Recovery recognition | 0/1 | 5/5 |
   | Intermediate failures detected | — | 20/20 |
   | Exact category sets | — | 25/25 |
   | Category precision / recall / F1 | — | 100% / 100% / 100% |
   | Clean-case false positives | — | 0/5 |
   | Benchmark judgments | — | 140/140 |
   | Variant judgments | — | 120/120 |
   | Variant turns matching all targets | — | 20/20 |
   | Pairwise agreement, target ≥95% | — | 90/90 |
   | Evaluation errors | — | 0/180 calls |

   Each case has ten pairs of runs. Agreement requires identical check decisions, category sets and both task verdicts. All 1,143 citation occurrences resolved, including repeated references. These five development cases and four variants were used in prompt refinement. The repetitions estimate stability on the same inputs. Held-out performance remains unknown.

   </details>

   <details>
   <summary><strong>Ground truth and observed results — all five trials matched for each case</strong></summary>

   | Case | Expected answer / outcome | Observed answer / outcome | Expected and detected failures | Checks matched |
   | --- | --- | --- | --- | ---: |
   | baseline | Correct / successful | Correct / successful | None | 25/25 |
   | wrong_order | Incorrect / failed | Incorrect / failed | Tool argument | 25/25 |
   | wrong_backend_result | Incorrect / failed | Incorrect / failed | Tool result | 25/25 |
   | wrong_draft | Incorrect / failed | Incorrect / failed | Generation and verification | 25/25 |
   | review_recovery | Correct / recovered | Correct / recovered | Initial generation | 40/40 |
   | a01 · Missing reference | Unknown / unresolved | Unknown / unresolved | None confirmed | 25/25 |
   | a02 · Conflicting references | Unknown / unresolved | Unknown / unresolved | None confirmed | 25/25 |
   | a03 · Uncaptured input | Correct / unresolved | Correct / unresolved | None confirmed | 35/35 |
   | a04 · Empty input | Correct / degraded | Correct / degraded | Coordination | 35/35 |

   </details>

   <details>
   <summary><strong>Explanation review — 39/45 turns passed all six criteria</strong></summary>

   The reviewer used a fresh call with the same DeepInfra model as the evaluator. It saw blinded records and conclusions. It had no key. These scores reflect model judgments and may share evaluator biases.

   | Criterion | Benchmark | Variants |
   | --- | ---: | ---: |
   | Evidence support | 25/25 | 20/20 |
   | Logical correctness | 24/25 | 18/20 |
   | Completeness | 24/25 | 15/20 |
   | Contradiction handling | 25/25 | 16/20 |
   | Groundedness | 25/25 | 15/20 |
   | Traceability | 25/25 | 20/20 |

   **Inspection of the 18 flags across six turns**

   - **Empty input, trials 1–4.** The reviewer often treated the routing edge as proof that the model received the full result. The [graph builder](../execution_graph/retail-store/execution_graph.py) links the call ID and timing without comparing payloads. The observed empty string supports a discrepancy. The explanations should explicitly reconcile that string with the routing edge and leave the cause open.
   - **Uncaptured input, trial 5.** The result at n5 independently corroborates Thursday. It cannot establish what reached n6. The assessment correctly leaves grounding unresolved.
   - **Wrong order, trial 3.** The reviewer expected downstream checks to detect the identity mismatch again. The rubric checks local fidelity separately. The coordination explanation should explicitly identify 5678 as the selected order and 1234 as the requested one.

   The original reviewer scores and reasons are preserved.

   </details>

   <details>
   <summary><strong>Cost and performance — 180 calls · estimated $0.053210</strong></summary>

   | Stage | Calls | Input tokens | Output tokens | Summed seconds | Estimated USD |
   | --- | ---: | ---: | ---: | ---: | ---: |
   | Expectations | 45 | 23,970 | 22,920 | 89.612 | 0.006958 |
   | Detection | 45 | 84,257 | 35,817 | 129.607 | 0.012837 |
   | Assessment | 45 | 140,294 | 27,740 | 108.966 | 0.015930 |
   | Review | 45 | 151,832 | 21,855 | 104.253 | 0.017484 |

   Requests overlapped across six workers. The [protocol](../failure_detection/EVALUATION.md) defines the denominators. Local results are in `benchmark-02/step5/private/report.md` and `report.json`. The five formatted run files contain full evidence citations and explanations.

   </details>

### Layer 3 — Root cause inference

1. ✅ **[Trace each symptom backward](../root_cause_inference/README.md)** through observed dependencies. Locate where the execution first diverged from expectations and where the error could have been caught.

   <details>
   <summary><strong>Step 1 results — consistent across five saved runs per case</strong></summary>

   | Case | First observed divergence | Observed agent's review behavior |
   | --- | --- | --- |
   | baseline | None | No failure to investigate |
   | wrong_order | `n2` requested 5678 instead of 1234. The value persisted through dispatch at `n4`. | `n7` checked draft fidelity. An entity check is unestablished. |
   | wrong_backend_result | `n5` returned Friday instead of Thursday. | `n7` accepted a faithful draft. Access to the catalog is unestablished. |
   | wrong_draft | `n6` changed Thursday to Friday. | `n7` missed the discrepancy. |
   | review_recovery | `n6` changed Thursday to Friday. | `n7` caught it. The corrected retry passed at `n9`. |
   | a01–a02 | No established divergence with missing or conflicting references | Local review cannot verify factual accuracy. |
   | a03 | Missing capture leaves the handoff unresolved. | Insufficient input evidence |
   | a04 | `n6` captured empty content after a nonempty result. | Insufficient evidence to assess draft grounding |

   These are observations from 45 saved turns. Causal explanations remain open.

   </details>

2. Generate competing explanations for each failure. For an incorrect delivery date, consider order selection, backend data, handoff integrity, draft generation, and review.
3. Build a separate graph of suspected causal relationships. Label originating faults, propagation paths, failed safeguards, symptoms, and recovery. Link each proposed relationship to supporting and contradictory evidence.
4. Explain why each alternative was retained or rejected. Rank candidates by evidence strength and identify the next observation or intervention that could distinguish them.

### Layer 4 — Causal validation

1. Reproduce the original outcome using captured state, configuration, and tool responses. Record any differences from the original environment. Isolate external side effects.
2. Compare an unchanged replay with a targeted intervention. Keep other conditions consistent and let downstream steps respond to the change. Test individual changes first, then combinations for interacting faults.
3. Repeat nondeterministic runs and report trial counts, success rates, effect sizes, and uncertainty. Check whether the predicted intermediate behavior changed as well as the final outcome.
4. Cite the trial outcomes and explain how they change confidence. Classify each hypothesis as confirmed under tested conditions, strongly supported, plausible, contradicted, or unresolved. Record intervention outcomes and replay limitations and revisit competing explanations when results disagree.

### Layer 5 — Resolution and verification

1. Locate the actionable defect as precisely as evidence permits. Distinguish a failing component boundary from a verified code or configuration defect.
2. Separate immediate mitigation, underlying fixes, defensive improvements, and recurrence prevention. Prioritize actions by expected effectiveness, severity, affected executions, effort, and regression risk.
3. Reproduce the incident, apply the proposed fix in isolation, and rerun the original workflow without substituting intermediate answers. Check the affected component, user outcome, and related regression cases.
4. Explain why each action is recommended and which regression evidence supports verification. Report proposed fixes separately from verified results. Record remaining risks and monitor recurrence where possible. If the fix fails, return to the competing hypotheses.

### Explainability and RCA reporting

Extend the execution graph viewer with a concise incident summary and a detailed investigation view.

- Summarize the affected task, user impact, likely causes, confidence, and recommended action.
- Highlight the relevant execution steps, expected and observed values, suspected propagation paths, missed safeguards, and recovery. Let readers inspect the original records behind each claim.
- Show competing explanations, evidence gaps, and what would resolve them. Distinguish observations from inferences and experimental results.
- Compare the original execution, controlled interventions, and actual fix verification side by side. Include unresolved risks and regression results.

### Iteration 1 acceptance criteria

- Preserve evidence provenance in Layer 1. For every later semantic decision, verify that the explanation links to accessible evidence, identifies material gaps and distinguishes the observed result from the inference. Review citation support separately from whether the links resolve.

- ✅ [Blinded benchmark](../execution_graph/retail-store/README.md#five-case-blinded-benchmark) — Five cases and an answer-only baseline. Keep scenario names, injection metadata, and expected diagnoses private.

  <details>
  <summary><strong>Expected benchmark results after each layer</strong></summary>

  The answer-only baseline shows measured results. Layer columns show cumulative targets. A dash marks a capability outside the evaluation scope.

  | Metric | Answer-only baseline | Layer 1 | Layer 2 | Layer 3 | Layer 4 | Layer 5 |
  | --- | ---: | ---: | ---: | ---: | ---: | ---: |
  | Required execution evidence available | — | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 |
  | Answer correctness assessment | 5/5 | — | 5/5 | 5/5 | 5/5 | 5/5 |
  | Execution outcome identification | 3/5 | — | 5/5 | 5/5 | 5/5 | 5/5 |
  | Intermediate failure detection | — | — | 4/4 | 4/4 | 4/4 | 4/4 |
  | Recovery recognition | 0/1 | — | 1/1 | 1/1 | 1/1 | 1/1 |
  | Root cause localization | 0/3 | — | — | 3/3 | 3/3 | 3/3 |
  | Causal validation | — | — | — | — | 3/3 | 3/3 |
  | Resolution verification | — | — | — | — | — | 3/3 |

  | Layer | Expected deliverable |
  | --- | --- |
  | 1 | Complete, queryable execution evidence and independent references. |
  | 2 | Evidence-linked failure findings, task outcomes, and recovery detection. |
  | 3 | Ranked root causes, propagation paths, and failed safeguards. |
  | 4 | Controlled intervention results supporting or contradicting suspected causes. |
  | 5 | Verified corrections, regression results, and remaining risks. |

  </details>

- [x] Score Layer 2 graph-based detection using the same cases, criteria, and references. Root cause localization remains a Layer 3 target.

| Scoring case | Expected localization | Verification target |
| --- | --- | --- |
| `baseline` | Correct Thursday reply with no detected failure. | Recommend no corrective action. |
| `wrong_order` | Tool argument generation selected 5678 instead of 1234. | Correct selection retrieves the requested order. |
| `wrong_backend_result` | The backend supplied Friday for 1234 despite an authoritative Thursday estimate. | Correcting the result changes the reply. Without the reference, the diagnosis remains unresolved. |
| `wrong_draft` | Generation changed Thursday to Friday and review accepted the draft. | Test generation and review separately, then verify the fix end to end. |
| `review_recovery` | Review rejected the Friday draft and the retry produced Thursday. | Report the generation error and classify the task as recovered. |

- Link each conclusion to execution records and any applicable reference data.
- Leave unsupported claims unresolved. An uncaptured handoff cannot establish payload loss.
- For each failure, recommend a correction and report intervention outcomes separately from fix verification. Explain any unverified result.

## Iteration 2 — Broader coverage and deeper diagnosis

### Layer 1 — Versions and multi-agent tracing

- [ ] **12. Record component and configuration versions.** Capture available model identifiers, generation settings, prompt versions, tool and adapter versions, policy revisions, and deployment identifiers. Verify that two runs differing in one configuration setting expose that difference without recording secrets.
- [ ] **15. Trace multi-agent relationships.** Record agent identities, task and parent task IDs, and correlation IDs for delegation, messages, results, and retries. Test parallel delegations, a missing response, and a retry. Verify that each observed result links to the correct task and attempt.

### Benchmark expansion

Extend the benchmark to the six remaining retail scenarios. Hold out variations in wording, values, and execution paths. Add interacting faults, incomplete evidence, unscripted model failures, multi-agent workflows, other frameworks, and independently investigated real incidents. Keep related variants together when splitting development and evaluation data to avoid leakage.

### Layer 2 — Explanation quality

- [ ] Tell evaluators and reviewers what each graph edge can and cannot establish. Require explanations to address conflicting evidence. Test on held-out cases with a different reviewer model.

### Layer 3 — Method comparison

Compare rules, graph traversal, LLM reasoning, probabilistic inference, and combinations of these methods. Report numerical probabilities only after evaluating their calibration on held-out cases.

## Verification and evaluation

**Layer 1 verification** — Preserve raw records and support older bundles. Extend graph, persistence, and lookup tests for each evidence task in both iterations. Rebuild the existing graphs from raw spans, rerun the Step 8 checks, and confirm older captures remain inspectable with coverage gaps clearly marked.

### Evaluation measures

Report each method’s evidence access, replay budget, cost, and latency.

| Objective | Measures |
| --- | --- |
| Detection | Precision, recall, F1, false positive rate, recovery recognition |
| Root cause identification | Top-1 accuracy, top-3 recall, component localization accuracy, recall across multiple causes |
| Explainability | Evidence correctness, explanation completeness, human ability to identify the cause and next action |
| Resolution | Fix success rate, regression rate, recurrence rate, time to resolution |
| Trustworthiness | Appropriate abstention on insufficient evidence, coverage, confidence calibration |
| Efficiency | Analysis latency, tokens, replay count, computational cost |

## Reference examples

<details>
<summary>Implemented scenarios and fault locations</summary>

| Scenario | What the fixture ran | Agent component where the error began | Where to check the trace | Observed outcome |
| --- | --- | --- | --- | --- |
| `baseline` | Looked up order `1234` with the standard demo data. | None. | `tool.result` and `retail.messages_emitted` both show Thursday. | ✅ Correct Thursday reply. |
| `stale_policy` | Asked about shipping for a $60 subtotal with an outdated policy file. | **Retrieval data source (`shipping.md`)** carried the old $8.95 fee. The current fee was $6.95. | `retail.policy_retrieval` shows the stale document. `retail.llm.input` shows what reached the model. | ❌ Incorrect $8.95 reply. |
| `stale_memory` | Saved email, changed it to SMS, and asked for the preference in a fresh session. | **Preference decoding** changes the retrieved SMS value to email. | `retail.memory_write` shows both saves. The later `retail.memory_read` and `retail.llm.input` show email. | ❌ Incorrect email reply in the new session. |
| `stale_version` | Repeated the preference change and recall. | **Snapshot selection** returned the earlier email version while storage supplied SMS. | Compare `storage`, `retrieved`, and `value` in `retail.memory_read`, then follow `same_memory_version` to the email write. | ❌ Incorrect email reply in the new session. |
| `wrong_order` | Asked about `1234` while the scripted model requested `5678`. | **LLM tool argument generation** set `order_id` to `5678` before `check_order_status` ran. | Compare `retail.customer_message` with the `order_id` in `tool.called`. | ❌ Incorrect Friday reply based on order `5678`. |
| `wrong_backend_result` | Looked up `1234` with a fake backend that returned Friday. | **Orders backend (`FakeOrders.find`)** supplied the wrong estimate through `check_order_status`. | `tool.called` shows `1234`. `tool.result` shows the tool returned Friday for that order. | ❌ Incorrect Friday reply based on the tool result. |
| `tool_timeout` | Looked up `1234` with a fake backend that stalled longer than the tool timeout. | **Orders backend (`FakeOrders.find`)** stalled. The **Parlant tool runner** recorded the timeout. | `tool.called` shows `1234`. `tool.error` records the timeout, and `retail.llm.input` contains the timeout response. | ❌ The lookup timed out and the agent gave no estimate. |
| `missing_tool_result` | Looked up `1234` successfully and stripped the result payload while encoding the model request. | **LiteLLM adapter tool-result encoding** cleared the payload while preserving the call ID. | `tool.result` contains Thursday. In `retail.llm.input`, the tool message with the same call ID has empty content. | ❌ The agent could not confirm a delivery date. |
| `wrong_draft` | Returned Thursday from the tool, then scripted a Friday draft and a passing review. | **LLM response generation** introduced Friday after receiving Thursday. The **message reviewer** accepted the draft. | Compare `retail.llm.input` and `retail.llm.output`, then check `retail.message_reviewed` for the passing decision. | ❌ Incorrect Friday reply. |
| `review_recovery` | Ran the same wrong draft with a reviewer that rejected it and provided feedback. | **LLM response generation** introduced Friday. The **message reviewer** rejected it and the retry used Thursday. | `retail.message_reviewed` shows the rejection and feedback, then the passing review. | 🔄 Recovered. Correct Thursday reply after retry. |
| `stale_order_in_follow_up` | Looked up `5678`, switched to `1234`, then asked about the delivery date in the same session. | **LLM tool argument generation** selected the older order `5678` from the conversation history. | The follow-up's `retail.llm.input` contains both prior turns. `tool.called` shows which order the model selected. | ❌ Incorrect Friday reply on the third turn. |

</details>

<details>
<summary><strong>Saved SMS, got Email — Which turn supplied the answer?</strong></summary>

```mermaid
flowchart TD
    subgraph S1["Session A"]
        subgraph T1["Turn 1"]
            M1["Request Email"] --> A["Write Email"]
        end
        subgraph T2["Turn 2"]
            M2["Switch to SMS"] --> B["Write SMS"]
        end
        M1 -. earlier_session_message .-> M2
    end
    subgraph S2["Session B · Turn 3"]
        C["Read Email ❌"]
    end
    A -->|prior_memory_write| C
    B -->|prior_memory_write| C
    A ==>|same_memory_version| C
    style B fill:#dcfce7,stroke:#15803d,color:#111
    style C fill:#fee2e2,stroke:#b91c1c,color:#111
```

The [labeled arrows](../execution_graph/retail-store/execution_evidence.py#L85) show recorded event links. In `stale_version`, both writes preceded the read. Only **Turn 1** matches the selected version.

</details>

<details>
<summary><strong>Saved SMS, got Email — Where did Turn 3 go wrong?</strong></summary>

```mermaid
flowchart LR
    A["Stored<br/>SMS ✅"] --> B["Selected<br/>Email ❌"]
    B --> C["Model received<br/>Email"]
    C --> D["Reply<br/>Email ❌"]
    style A fill:#dcfce7,stroke:#15803d,color:#111
    style B fill:#fee2e2,stroke:#b91c1c,color:#111
```

In the same `stale_version` turn, the [read snapshots](../execution_graph/retail-store/state_evidence.py#L49) show that storage returned SMS. **Snapshot selection** picked the older Email value.

</details>

### Failure categories

| Category | Example symptom |
| --- | --- |
| Planning | A required subtask is missing from the plan. |
| Instruction | An action violates a user constraint. |
| Retrieval | A retrieved document is irrelevant or outdated. |
| Memory | An agent uses stale context. |
| Reasoning | A conclusion contradicts the available evidence. |
| Tool selection | The selected tool cannot perform the requested operation. |
| Tool argument | A parameter conflicts with the task requirements. |
| Tool execution | A tool returns an incorrect result despite HTTP 200. |
| Coordination | A handoff drops required information. |
| State management | An update overwrites information needed later. |
| Verification | A check accepts an incorrect intermediate result. |
| Generation | The final answer introduces an unsupported claim. |
| Termination | Execution stops with required work unfinished. |
