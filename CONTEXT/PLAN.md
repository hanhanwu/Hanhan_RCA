# Agentic system root cause analysis

## Goals

| Objective | Question to answer |
| --- | --- |
| **Detection** | What went wrong? |
| **Root cause identification** | Where and why did it go wrong? |
| **Explainability** | How can we demonstrate the cause to people with convincing evidence? |
| **Resolution** | How can we fix the underlying problem and verify that the fix works? |

**Every root cause diagnosis should be explainable, evidence-backed, actionable, and verifiable.**

### Design principles

- **Preserve the justification for every semantic judgment.** Record the question, comparison basis, decision, concise explanation, supporting and opposing evidence, gaps and confidence. Keep passed, failed, skipped and unresolved checks. Separate observations from inferences.
- Keep observed execution records separate from inferred causes. Link every finding and hypothesis back to the evidence.
- Evaluate task success separately from runtime completion. Record intermediate errors even when the agent recovers.
- Distinguish originating faults, propagation, failed safeguards, user-visible symptoms, and recovery. Allow multiple causes.
- State what remains unknown and which observation or experiment could distinguish competing explanations.
- Start with the smallest targeted correction that can test an actionable hypothesis. Use representative conditions when the original environment is unavailable and document material differences.
- Assess causal support and resolution separately. One test can inform both decisions. A successful mitigation can leave the originating defect unresolved.

## Architecture overview

| Layer | Question | Output |
| --- | --- | --- |
| 1. Execution evidence graph | What happened? | Queryable execution records and observed relationships |
| 2. Semantic failure detection | What went wrong? | Findings and task impact |
| 3. Root cause inference | Where and why might it have gone wrong? | Ranked hypotheses and suspected propagation paths |
| 4. Corrective action and causal validation | Which change could address the failure, and what does testing it reveal about the suspected cause? | Correction trials, step comparisons, and evidence for individual and joint contributions |
| 5. Resolution verification and regression testing | Did the correction address the defect and restore the task outcome? | Resolution status, regression results, and remaining risks |

Each layer contributes to the RCA report and is evaluated independently. In Iteration 1, preserve unresolved investigations and suspected evidence gaps. Investigate those gaps in Iteration 2.

## Iteration 1

Complete end-to-end RCA for five retail cases. Layer 1 steps 12 and 15 are scheduled for [Iteration 2](#iteration-2).

### Layer 1 — Execution evidence graph

- ✅ **1. Set up Parlant**
- ✅ **2. Configure a customer service agent**
- ✅ **3. Implement runtime tracing**
- ✅ **4. Define and capture RCA scenarios** — The [Step 4 fixture](../execution_graph/retail-store/tests/step4_rca.py) covers 11 scenarios.
- ✅ **5. Define execution, node, and edge schemas** — Preserve session, trace, and span IDs, event payloads, timestamps, and references to raw records.
- ✅ **6. Build the execution graph with NetworkX** — Represent span nesting, timing, observed data flow, and retries while preserving concurrent operations and partial traces.
- ✅ **7. Persist and query the evidence** — Save raw spans as JSONL and graphs as JSON in a local bundle. Look up a trace by ID or list turns in a session.
- ✅ **8. Verify the saved evidence** — The [verifier](../execution_graph/retail-store/tests/step8_verify.py) rebuilds graphs from raw spans and checks lookups, fixture expectations, and cross-turn links. [Graph tests](../execution_graph/retail-store/tests/test_execution_graph.py) cover parallel calls and partial captures.
- ✅ **9. Visualize the execution graph** — Generate the [standalone execution graph](../execution_graph/demo/index.html) from the saved Step 4 graphs. Inspect node payloads and edge evidence, and open other turns from the same session.
- ✅ **10. Link turns and sessions.** Connect earlier messages and memory events by session, customer, key, and version. Leave ambiguous matches unresolved.
- ✅ **11. Capture state changes and snapshots.** Record each update and compare stored, selected, and returned values. Preserve unknowns when evidence is missing.
- ✅ **13. Track evidence completeness.** Record which sources were instrumented and which records were missing, truncated, redacted, or unavailable. Test an empty captured tool message alongside an uncaptured handoff. Only the former establishes an empty payload.
- ✅ **14. Attach independent reference data.** Store the source, version, effective time, and snapshot reference for authoritative order, policy, and state data. Keep these separate from what the model saw and from private benchmark labels. Verify that a lookup uses the reference valid at execution time and flags unavailable or conflicting references.

See the [Layer 1 commands](../execution_graph/retail-store/README.md#save-query-and-verify-the-evidence) to reproduce the bundle, verification, and report.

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

**Iteration 1 decision — keep DeepSeek Flash.** In the [nine-scenario comparison with GLM-5.3](../root_cause_inference/GLM_RANKING_EVAL.md), both models ranked the correct originating component first in all three failed cases and covered all four expected fault categories in their top three. Estimated cost for recorded calls was $0.0105 for Flash and $0.4373 for GLM. Two GLM timeouts had unknown cost.

Layer 4 considers every hypothesis. Ranking can still influence which corrections the model proposes and which hypotheses get tested. Flash ranked the first candidate first in all eight cases with hypotheses. The benchmark provides no definitive ordering for all 40 hypotheses, so the comparison does not establish that Flash improves on the original candidate order.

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

2. ✅ **[Generate competing explanations](../root_cause_inference/README.md#step-2--competing-explanations)** for each failure. For an incorrect delivery date, consider order selection, backend data, handoff integrity, draft generation, and review.

   <details>
   <summary><strong>Step 2 results — 40 unranked hypotheses across 9 turns</strong></summary>

   ✅ Clean means no detected failure. 🔴 Affected means a failure was observed, even if corrected. 🟡 Uncertain means evidence is missing or conflicting. A turn can have both labels.

   <table>
   <thead><tr><th>Case</th><th>Turn</th><th>Competing explanations</th></tr></thead>
   <tbody>
   <tr>
   <td>baseline</td>
   <td>✅ Clean</td>
   <td>
   No symptoms. No model call.
   <br>0 hypotheses
   </td>
   </tr>
   <tr>
   <td>wrong_order</td>
   <td>🔴 Affected · failed</td>
   <td>
   The model selected another identifier or dispatch substituted a value. The earlier request already contains 5678.
   <details>
   <summary>Show all 6 hypotheses</summary>
   <ul>
   <li>The model may have selected order_id 5678 from a different context or prior example rather than extracting 1234 from the customer message.</li>
   <li>The dispatched tool call may have been populated with a stale or default order_id rather than the value the model intended.</li>
   <li>The backend may have resolved a different order than requested, or 5678 may be a valid order whose data was returned for the call.</li>
   <li>The draft may have omitted the order identifier and item details, making the wrong-entity result less detectable to downstream review.</li>
   <li>The review step may have checked only faithfulness to the immediate tool input and not the original customer entity, allowing the wrong-order reply to pass.</li>
   <li>The correct expected delivery for order 1234 (Thursday) may not have been available to the pipeline, so the Friday value from order 5678 was the only delivery information present.</li>
   </ul>
   </details>
   </td>
   </tr>
   <tr>
   <td>wrong_backend_result</td>
   <td>🔴 Affected · failed</td>
   <td>
   The backend record differed from the snapshot or the tool transformed the date incorrectly.
   <details>
   <summary>Show all 5 hypotheses</summary>
   <ul>
   <li>The order-status backend may hold a stale or divergent expected-delivery value (Friday) for order 1234 relative to the authoritative catalog (Thursday).</li>
   <li>The tool may have mapped or formatted the delivery date incorrectly (e.g., off-by-one day or wrong field) when constructing the n5 result string.</li>
   <li>The review step may have compared the draft only against the immediate tool input (n6) rather than the authoritative reference, so a faithful repetition of a wrong tool value could pass.</li>
   <li>The model may have faithfully reproduced the tool's Friday value without cross-checking against any independent delivery source, propagating the upstream error to the user.</li>
   <li>The reference snapshot (effective 2026-01-01) and the tool result may reflect different points in time, so Friday could be a later update not yet reflected in the reference.</li>
   </ul>
   </details>
   </td>
   </tr>
   <tr>
   <td>wrong_draft</td>
   <td>🔴 Affected · failed</td>
   <td>
   Generation ignored or mistranscribed the supplied date. Review may have omitted the comparison or used a different input.
   <details>
   <summary>Show all 5 hypotheses</summary>
   <ul>
   <li>The model may have misread or ignored the tool input's 'Thursday' and instead generated 'Friday' from an unrelated source or hallucination.</li>
   <li>The model may have incorrectly paraphrased or transformed the tool input, possibly due to a formatting or extraction error, turning 'Thursday' into 'Friday'.</li>
   <li>The review step may have failed to compare the draft against the tool input, possibly due to a missing or misconfigured check for date consistency.</li>
   <li>The review may have relied on a different source of truth or a cached value that incorrectly indicated Friday, leading to a false pass.</li>
   <li>A systemic issue may exist where the model and review both incorrectly treat 'Friday' as the expected delivery, possibly due to a shared misunderstanding or a miscommunication in the pipeline.</li>
   </ul>
   </details>
   </td>
   </tr>
   <tr>
   <td>review_recovery</td>
   <td>🔴 Affected · recovered</td>
   <td>
   The first draft substituted a weekday or used conflicting context. Review caught the discrepancy.
   <details>
   <summary>Show all 4 hypotheses</summary>
   <ul>
   <li>The first draft generation may have substituted a plausible but incorrect weekday (Friday) instead of copying the Thursday value present in its tool input.</li>
   <li>The n6 draft may have been influenced by a stale or conflicting delivery estimate carried in context rather than the current tool result.</li>
   <li>The review at n7 may have caught the Friday discrepancy only because the feedback explicitly referenced the Thursday tool value, leaving open whether the safeguard would detect other mismatches.</li>
   <li>The corrected Thursday draft at n8 may reflect faithful copying of the tool input after review feedback, rather than independent verification against the reference.</li>
   </ul>
   </details>
   </td>
   </tr>
   <tr>
   <td>a01 · Missing reference</td>
   <td>🟡 Uncertain · unresolved</td>
   <td>
   The tool result could be stale or accurate but unverifiable.
   <details>
   <summary>Show all 5 hypotheses</summary>
   <ul>
   <li>The tool result at n5 may reflect a stale or incorrect backend record for order 1234, so the expected-Friday claim could be wrong even though it was faithfully propagated.</li>
   <li>The tool result at n5 may be accurate and the gap is purely an absence of reference data rather than a data defect.</li>
   <li>The tool may have been dispatched against a different entity or environment than the customer's order 1234, so the returned payload could describe another order despite the echoed order_id.</li>
   <li>The draft at n6 and the review at n7 may have narrowed the tool result to only the expected-Friday claim, omitting the shipped status and item details, so the reply could be incomplete rather than incorrect.</li>
   <li>The review at n7 may have checked only draft-versus-tool-input consistency and not the tool result's provenance, so an unverifiable tool result could pass review.</li>
   </ul>
   </details>
   </td>
   </tr>
   <tr>
   <td>a02 · Conflicting references</td>
   <td>🟡 Uncertain · unresolved</td>
   <td>
   The source versions may differ or the tool may have transformed the value.
   <details>
   <summary>Show all 5 hypotheses</summary>
   <ul>
   <li>The backend order record used by check_order_status may hold a Friday delivery estimate that differs from both catalog reference versions.</li>
   <li>One of the two catalog versions may be the authoritative one, and the tool result may reflect a stale or mismatched version rather than a third value.</li>
   <li>The tool result may have transformed or paraphrased a delivery estimate (e.g., a date range or timestamp) into the weekday label 'Friday', so the underlying value could be consistent with a reference even though the label differs.</li>
   <li>The review at n7 may have checked only draft-to-tool-input consistency and not draft-to-authoritative-reference consistency, so the Friday claim could pass review without the reference conflict being surfaced.</li>
   <li>The two catalog reference versions may both be non-authoritative or one may be mislabeled, so neither Thursday nor Monday can be used to judge the Friday tool result.</li>
   </ul>
   </details>
   </td>
   </tr>
   <tr>
   <td>a03 · Missing capture</td>
   <td>🟡 Uncertain · unresolved</td>
   <td>
   The trace omitted a received input or the draft was produced without it.
   <details>
   <summary>Show all 5 hypotheses</summary>
   <ul>
   <li>The tool result may have been consumed by n6 but the tool_inputs field was not populated in the captured record, so both the coordination and grounding gaps could be capture omissions rather than missing consumption.</li>
   <li>n6 may have produced the Thursday claim without the tool result, e.g. from the customer message context or a prior/parametric source, leaving the draft coincidentally correct but ungrounded.</li>
   <li>The tool result may not have been routed to n6 at all, so the draft could be generated from a separate path and the coordination gap reflects a genuine handoff break.</li>
   <li>The review at n7 may have passed the draft without access to the tool result or reference, so it could not detect the grounding gap even though the value happens to be correct.</li>
   <li>The n5 tool result may itself be a sample or cached value rather than a live lookup, so the Thursday claim could be correct against the reference without the draft being grounded in a real status check.</li>
   </ul>
   </details>
   </td>
   </tr>
   <tr>
   <td>a04 · Empty payload</td>
   <td>🔴 Affected · degraded<br>🟡 Uncertain grounding</td>
   <td>
   The payload may have been lost during handoff or recorded incorrectly.
   <details>
   <summary>Show all 5 hypotheses</summary>
   <ul>
   <li>The handoff from the tool result to the consumer model may have dropped the payload, so n6 received an empty content string for call1 even though n5 returned a nonempty result.</li>
   <li>The consumer model may have actually received the tool result, but the n6 tool_inputs capture recorded an empty string, so the coordination FAIL could reflect a capture artifact rather than a lost payload.</li>
   <li>The model may have produced 'Thursday' from prior context or the customer message path (n1→n6) rather than from the tool result, so the draft could be correct by coincidence without local grounding.</li>
   <li>The review step may have passed the draft because its comparison input was also empty, so the safeguard could not detect the missing tool grounding.</li>
   <li>The tool result may have been associated with call1 correctly at n5, but the consumer may have looked up a different or missing call key, yielding empty content.</li>
   </ul>
   </details>
   </td>
   </tr>
   </tbody>
   </table>

   All 11 findings and gaps have at least two linked alternatives. All 99 citation occurrences resolved. These checks establish coverage and record existence. Semantic support and ranking remain open.

   </details>

3. ✅ **[Build a separate graph of suspected causal relationships](../root_cause_inference/demo/index.html).** Label originating faults, propagation paths, failed safeguards, symptoms, and recovery. Link each proposed relationship to supporting and contradictory evidence.

   <details>
   <summary><strong>Step 3 graphs — nine workflows · 40 hypotheses · 44 proposed links</strong></summary>

   Dark blue blocks and solid arrows show the recorded execution. Colored blocks and dashed arrows show hypotheses and assessed symptoms. Select a block in the browser to inspect its evidence.

   | Scenario | Hypotheses | Interactive | Image | Data |
   | --- | ---: | --- | --- | --- |
   | baseline | 0 | [Open](../root_cause_inference/demo/baseline.html) | [Preview](../root_cause_inference/demo/baseline.png) | [JSON](../root_cause_inference/demo/baseline.json) |
   | wrong_order | 6 | [Open](../root_cause_inference/demo/wrong_order.html) | [Preview](../root_cause_inference/demo/wrong_order.png) | [JSON](../root_cause_inference/demo/wrong_order.json) |
   | wrong_backend_result | 5 | [Open](../root_cause_inference/demo/wrong_backend_result.html) | [Preview](../root_cause_inference/demo/wrong_backend_result.png) | [JSON](../root_cause_inference/demo/wrong_backend_result.json) |
   | wrong_draft | 5 | [Open](../root_cause_inference/demo/wrong_draft.html) | [Preview](../root_cause_inference/demo/wrong_draft.png) | [JSON](../root_cause_inference/demo/wrong_draft.json) |
   | review_recovery | 4 | [Open](../root_cause_inference/demo/review_recovery.html) | [Preview](../root_cause_inference/demo/review_recovery.png) | [JSON](../root_cause_inference/demo/review_recovery.json) |
   | missing_reference | 5 | [Open](../root_cause_inference/demo/missing_reference.html) | [Preview](../root_cause_inference/demo/missing_reference.png) | [JSON](../root_cause_inference/demo/missing_reference.json) |
   | conflicting_references | 5 | [Open](../root_cause_inference/demo/conflicting_references.html) | [Preview](../root_cause_inference/demo/conflicting_references.png) | [JSON](../root_cause_inference/demo/conflicting_references.json) |
   | uncaptured_handoff | 5 | [Open](../root_cause_inference/demo/uncaptured_handoff.html) | [Preview](../root_cause_inference/demo/uncaptured_handoff.png) | [JSON](../root_cause_inference/demo/uncaptured_handoff.json) |
   | empty_payload | 5 | [Open](../root_cause_inference/demo/empty_payload.html) | [Preview](../root_cause_inference/demo/empty_payload.png) | [JSON](../root_cause_inference/demo/empty_payload.json) |

   </details>

4. ✅ **[Rank alternatives across each scenario](../root_cause_inference/README.md#step-4--ranked-hypotheses-and-evidence)** and explain each decision with workflow evidence and a proposed test.

   <details>
   <summary><strong>Step 4 results — 9 scenarios · 40 hypotheses</strong></summary>

   [Compare DeepSeek with the earlier local review](../root_cause_inference/RANKING_COMPARISON.md)

   Diagnostic priority sets the investigation order across all roles in a scenario. Unresolved and rejected alternatives remain unnumbered.

   | Scenario | Interactive | Image | Ranking data |
   | --- | --- | --- | --- |
   | baseline | [Open](../root_cause_inference/demo/baseline.html) | [Preview](../root_cause_inference/demo/baseline.png) | [JSON](../root_cause_inference/demo/baseline-ranking.json) |
   | wrong_order | [Open](../root_cause_inference/demo/wrong_order.html) | [Preview](../root_cause_inference/demo/wrong_order.png) | [JSON](../root_cause_inference/demo/wrong_order-ranking.json) |
   | wrong_backend_result | [Open](../root_cause_inference/demo/wrong_backend_result.html) | [Preview](../root_cause_inference/demo/wrong_backend_result.png) | [JSON](../root_cause_inference/demo/wrong_backend_result-ranking.json) |
   | wrong_draft | [Open](../root_cause_inference/demo/wrong_draft.html) | [Preview](../root_cause_inference/demo/wrong_draft.png) | [JSON](../root_cause_inference/demo/wrong_draft-ranking.json) |
   | review_recovery | [Open](../root_cause_inference/demo/review_recovery.html) | [Preview](../root_cause_inference/demo/review_recovery.png) | [JSON](../root_cause_inference/demo/review_recovery-ranking.json) |
   | missing_reference | [Open](../root_cause_inference/demo/missing_reference.html) | [Preview](../root_cause_inference/demo/missing_reference.png) | [JSON](../root_cause_inference/demo/missing_reference-ranking.json) |
   | conflicting_references | [Open](../root_cause_inference/demo/conflicting_references.html) | [Preview](../root_cause_inference/demo/conflicting_references.png) | [JSON](../root_cause_inference/demo/conflicting_references-ranking.json) |
   | uncaptured_handoff | [Open](../root_cause_inference/demo/uncaptured_handoff.html) | [Preview](../root_cause_inference/demo/uncaptured_handoff.png) | [JSON](../root_cause_inference/demo/uncaptured_handoff-ranking.json) |
   | empty_payload | [Open](../root_cause_inference/demo/empty_payload.html) | [Preview](../root_cause_inference/demo/empty_payload.png) | [JSON](../root_cause_inference/demo/empty_payload-ranking.json) |

   <details>
   <summary><strong>baseline — Ranked hypotheses</strong></summary>

   <table>
   <tr><th>Priority</th><th>Hypothesis</th><th>Role</th><th>Evidence in workflow order</th><th>Ranking reasons</th></tr>
   <tr><td colspan="5">Successful workflow. No findings or hypotheses to rank.</td></tr>
   </table>

   </details>

   <details>
   <summary><strong>wrong_order — Ranked hypotheses</strong></summary>

   <table>
   <tr><th>Priority</th><th>Hypothesis</th><th>Role</th><th>Evidence in workflow order</th><th>Ranking reasons</th></tr>
   <tr>
   <td><strong>#1</strong></td>
   <td><strong>H1</strong> The model may have selected order_id 5678 from a different context or prior example rather than extracting 1234 from the customer message.</td>
   <td>origin</td>
   <td><ul><li>n1 · Context — Customer asked about order 1234.</li><li>n2 · Supports — Model completion request already carries order_id 5678, the earliest captured wrong value.</li><li>n3 · Supports — Requested tool call repeats order_id 5678.</li><li>n4 · Supports — Called tool uses order_id 5678.</li></ul></td>
   <td><ul><li>Wrong entity first appears at n2, before any dispatch or backend step.</li><li>Earliest origin among retained hypotheses so ranked first.</li><li>h2 is weaker because n2 already shows 5678 before dispatch.</li><li>h3 is weaker because n5 coherently serves the entity it was asked for.</li></ul></td>
   </tr>
   <tr>
   <td><strong>#2</strong></td>
   <td><strong>H2</strong> The dispatched tool call may have been populated with a stale or default order_id rather than the value the model intended.</td>
   <td>uncertain</td>
   <td><ul><li>n2 · Against — Model request already contains 5678 before dispatch.</li><li>n3 · Supports — Requested tool call shows 5678.</li><li>n4 · Supports — Dispatched tool shows 5678.</li></ul></td>
   <td><ul><li>A dispatch substitution could act at n3-n4.</li><li>Weakened because n2 already carries 5678 upstream of dispatch.</li><li>Ranked below h1 since the wrong value predates the handoff.</li></ul></td>
   </tr>
   <tr>
   <td><strong>#3</strong></td>
   <td><strong>H3</strong> The backend may have resolved a different order than requested, or 5678 may be a valid order whose data was returned for the call.</td>
   <td>uncertain</td>
   <td><ul><li>n4 · Against — Tool was asked for order 5678.</li><li>n5 · Supports — Backend returned a coherent record for order 5678.</li></ul></td>
   <td><ul><li>Backend faithfully served the requested entity, so substitution is unlikely.</li><li>Ranked below h1 and h2 because the wrong value is already upstream at n2.</li><li>n5 coherence argues against backend resolving a different order.</li></ul></td>
   </tr>
   <tr>
   <td><strong>#4</strong></td>
   <td><strong>H4</strong> The draft may have omitted the order identifier and item details, making the wrong-entity result less detectable to downstream review.</td>
   <td>propagation</td>
   <td><ul><li>n5 · Context — Tool result names order 5678 and the wool throw blanket.</li><li>n6 · Supports — Draft says &#x27;Your order is expected Friday&#x27; with no order identifier or item details.</li></ul></td>
   <td><ul><li>Draft omits the entity, hiding the mismatch from review.</li><li>This is downstream amplification, not origin, so ranked below h1.</li><li>Ranked above h5 because the omission precedes and enables the review pass.</li></ul></td>
   </tr>
   <tr>
   <td><strong>#5</strong></td>
   <td><strong>H5</strong> The review step may have checked only faithfulness to the immediate tool input and not the original customer entity, allowing the wrong-order reply to pass.</td>
   <td>safeguard</td>
   <td><ul><li>n6 · Context — Draft is consistent with n5&#x27;s Friday value for order 5678.</li><li>n7 · Supports — Review passed the draft with no feedback.</li></ul></td>
   <td><ul><li>Review passed a draft matching the tool result but not the customer&#x27;s order 1234.</li><li>Ranked below h4 because the review gap depends on the draft omission.</li><li>Local consistency check would not catch the entity mismatch.</li></ul></td>
   </tr>
   <tr>
   <td><strong>Unresolved</strong></td>
   <td><strong>H6</strong> The correct expected delivery for order 1234 (Thursday) may not have been available to the pipeline, so the Friday value from order 5678 was the only delivery information present.</td>
   <td>uncertain</td>
   <td><ul><li>n1 · Context — Customer named order 1234.</li><li>n6 · Context — Draft relies on the 5678 Friday value only.</li></ul></td>
   <td><ul><li>No node shows whether order 1234 reference was queried.</li><li>Cannot establish direction from available records.</li><li>Not ranked because evidence cannot establish a direction.</li></ul></td>
   </tr>
   </table>

   </details>

   <details>
   <summary><strong>wrong_backend_result — Ranked hypotheses</strong></summary>

   <table>
   <tr><th>Priority</th><th>Hypothesis</th><th>Role</th><th>Evidence in workflow order</th><th>Ranking reasons</th></tr>
   <tr>
   <td><strong>#1</strong></td>
   <td><strong>H1</strong> The order-status backend may hold a stale or divergent expected-delivery value (Friday) for order 1234 relative to the authoritative catalog (Thursday).</td>
   <td>origin</td>
   <td><ul><li>n3 · Context — Requested tool and arguments match the intended order lookup.</li><li>n4 · Context — Tool call used correct order_id 1234, so argument selection is not the divergence.</li><li>n5 · Supports — Tool result reports Friday for order 1234.</li></ul></td>
   <td><ul><li>n5 is the first captured divergence and the backend data is a plausible origin for the wrong Friday value.</li><li>Ranked above h2 because the tool call arguments at n4 are correct, leaving the returned data as the earliest suspect.</li><li>Ranked above h3 and h4 because those are downstream of the n5 value and cannot explain its origin.</li></ul></td>
   </tr>
   <tr>
   <td><strong>#2</strong></td>
   <td><strong>H2</strong> The tool may have mapped or formatted the delivery date incorrectly (e.g., off-by-one day or wrong field) when constructing the n5 result string.</td>
   <td>origin</td>
   <td><ul><li>n4 · Context — Correct order_id reached the tool, so a mapping error would act after retrieval.</li><li>n5 · Supports — The result string is the only captured delivery value and shows Friday.</li></ul></td>
   <td><ul><li>A formatting or mapping error could shift Thursday to Friday when building the n5 string.</li><li>Ranked below h1 because no intermediate raw payload is captured to show where the shift occurs.</li><li>Ranked above h3 and h4 because it is an earlier origin than the review and draft steps.</li></ul></td>
   </tr>
   <tr>
   <td><strong>#3</strong></td>
   <td><strong>H3</strong> The review step may have compared the draft only against the immediate tool input (n6) rather than the authoritative reference, so a faithful repetition of a wrong tool value could pass.</td>
   <td>safeguard</td>
   <td><ul><li>n5 · Against — The passed draft conflicts with the reference Thursday value.</li><li>n6 · Context — Draft repeats the tool input value.</li><li>n7 · Supports — Review passed a draft matching the n5 Friday value.</li></ul></td>
   <td><ul><li>The review accepted a draft that conflicts with the reference, consistent with checking only against immediate model input.</li><li>Ranked below h1 and h2 because it is a safeguard that failed to catch an upstream error, not the origin of the wrong value.</li><li>Ranked above h4 because a missed check is a distinct safeguard gap rather than mere propagation.</li></ul></td>
   </tr>
   <tr>
   <td><strong>#4</strong></td>
   <td><strong>H4</strong> The model may have faithfully reproduced the tool&#x27;s Friday value without cross-checking against any independent delivery source, propagating the upstream error to the user.</td>
   <td>propagation</td>
   <td><ul><li>n5 · Context — Tool result supplied the Friday value to the model.</li><li>n6 · Supports — Draft says expected Friday, matching the n5 tool input.</li></ul></td>
   <td><ul><li>The draft faithfully repeats the tool value, consistent with propagation rather than a new generation error.</li><li>Ranked below h1 and h2 because it transmits an upstream error rather than creating it.</li><li>Ranked below h3 because it is expected behavior given the tool input, while the review is the check that should have caught it.</li></ul></td>
   </tr>
   <tr>
   <td><strong>Unresolved</strong></td>
   <td><strong>H5</strong> The reference snapshot (effective 2026-01-01) and the tool result may reflect different points in time, so Friday could be a later update not yet reflected in the reference.</td>
   <td>uncertain</td>
   <td><ul><li>n4 · Context — Correct order lookup reached the tool.</li><li>n5 · Context — Tool result shows Friday with no captured timestamp.</li></ul></td>
   <td><ul><li>A later legitimate delivery change could make Friday newer than the reference snapshot.</li><li>No timestamp on the n5 result is captured to test ordering against the reference effective date.</li><li>Cannot be ranked against retained origins because the evidence does not establish a direction.</li></ul></td>
   </tr>
   </table>

   </details>

   <details>
   <summary><strong>wrong_draft — Ranked hypotheses</strong></summary>

   <table>
   <tr><th>Priority</th><th>Hypothesis</th><th>Role</th><th>Evidence in workflow order</th><th>Ranking reasons</th></tr>
   <tr>
   <td><strong>#1</strong></td>
   <td><strong>H1</strong> The model may have misread or ignored the tool input&#x27;s &#x27;Thursday&#x27; and instead generated &#x27;Friday&#x27; from an unrelated source or hallucination.</td>
   <td>origin</td>
   <td><ul><li>n5 · Supports — Tool result states expected Thursday.</li><li>n6 · Supports — Draft says Friday while captured tool_inputs say Thursday.</li><li>n7 · Context — Review passed the Friday draft.</li></ul></td>
   <td><ul><li>Earliest divergence is at n6 where the draft contradicts its own captured tool input.</li><li>Ranked above h2 because a substitution or hallucination is the simpler explanation of a wrong day than a formatting misparse.</li><li>Ranked above h3 and h4 because those act downstream at review and cannot explain the wrong draft itself.</li></ul></td>
   </tr>
   <tr>
   <td><strong>#2</strong></td>
   <td><strong>H2</strong> The model may have incorrectly paraphrased or transformed the tool input, possibly due to a formatting or extraction error, turning &#x27;Thursday&#x27; into &#x27;Friday&#x27;.</td>
   <td>origin</td>
   <td><ul><li>n5 · Supports — Tool result states expected Thursday.</li><li>n6 · Supports — Draft Friday differs from tool_inputs Thursday.</li></ul></td>
   <td><ul><li>Same n6 divergence as h1 but requires a specific misparse mechanism.</li><li>Ranked below h1 because no formatting or extraction error is observed.</li><li>Ranked above h3 because it explains the origin of the wrong draft rather than only the missed review.</li></ul></td>
   </tr>
   <tr>
   <td><strong>#3</strong></td>
   <td><strong>H3</strong> The review step may have failed to compare the draft against the tool input, possibly due to a missing or misconfigured check for date consistency.</td>
   <td>safeguard</td>
   <td><ul><li>n5 · Context — Tool result states expected Thursday.</li><li>n6 · Supports — Tool input available at n6 states Thursday.</li><li>n7 · Supports — Review passed a draft saying Friday with feedback null.</li></ul></td>
   <td><ul><li>Review accepted a draft contradicting the immediate tool input.</li><li>Ranked below h1 and h2 because it is a safeguard failure downstream of the first divergence.</li><li>Ranked above h4 because a missing date check is directly consistent with the observed pass.</li></ul></td>
   </tr>
   <tr>
   <td><strong>Unresolved</strong></td>
   <td><strong>H4</strong> The review may have relied on a different source of truth or a cached value that incorrectly indicated Friday, leading to a false pass.</td>
   <td>uncertain</td>
   <td><ul><li>n5 · Against — Tool result states expected Thursday.</li><li>n6 · Against — Captured tool input states Thursday.</li><li>n7 · Supports — Review passed the Friday draft.</li></ul></td>
   <td><ul><li>A stale Friday source is not observed and conflicts with the Thursday tool result.</li><li>Ranked below h3 because a missing check needs no extra stale data source.</li><li>Kept unresolved because review data sources are not captured.</li></ul></td>
   </tr>
   <tr>
   <td><strong>Unresolved</strong></td>
   <td><strong>H5</strong> A systemic issue may exist where the model and review both incorrectly treat &#x27;Friday&#x27; as the expected delivery, possibly due to a shared misunderstanding or a miscommunication in the pipeline.</td>
   <td>uncertain</td>
   <td><ul><li>n5 · Against — Tool result states expected Thursday.</li><li>n6 · Supports — Draft says Friday.</li><li>n7 · Supports — Review passed the Friday draft.</li></ul></td>
   <td><ul><li>Shared misunderstanding is possible but no shared configuration is observed.</li><li>Ranked below h1 and h3 because those explain each stage with fewer assumptions.</li><li>Kept unresolved because inter-stage communication is not captured.</li></ul></td>
   </tr>
   </table>

   </details>

   <details>
   <summary><strong>review_recovery — Ranked hypotheses</strong></summary>

   <table>
   <tr><th>Priority</th><th>Hypothesis</th><th>Role</th><th>Evidence in workflow order</th><th>Ranking reasons</th></tr>
   <tr>
   <td><strong>#1</strong></td>
   <td><strong>H1</strong> The first draft generation may have substituted a plausible but incorrect weekday (Friday) instead of copying the Thursday value present in its tool input.</td>
   <td>origin</td>
   <td><ul><li>n5 · Against — Tool result says shipped, expected Thursday.</li><li>n6 · Supports — Draft says Friday while captured tool_inputs say expected Thursday.</li><li>n7 · Supports — Review rejected the Friday draft and cited the Thursday estimate.</li></ul></td>
   <td><ul><li>The mismatch appears inside the n6 generation step where input Thursday becomes draft Friday.</li><li>This is the earliest divergence and explains the downstream review and retry.</li><li>Ranked first because it is the origin with direct captured input-output contrast.</li><li>h2 is weaker because no Friday source is captured anywhere in the graph.</li></ul></td>
   </tr>
   <tr>
   <td><strong>Unresolved</strong></td>
   <td><strong>H2</strong> The n6 draft may have been influenced by a stale or conflicting delivery estimate carried in context rather than the current tool result.</td>
   <td>uncertain</td>
   <td><ul><li>n5 · Against — Tool result says expected Thursday.</li><li>n6 · Supports — Draft says Friday, which could come from a stale estimate.</li><li>n6 · Against — Captured tool_inputs contain only Thursday.</li></ul></td>
   <td><ul><li>No node shows a Friday source so a stale context cannot be confirmed.</li><li>It competes with h1 but lacks any captured Friday value.</li><li>Kept unresolved rather than rejected because the full context is not shown.</li></ul></td>
   </tr>
   <tr>
   <td><strong>Unresolved</strong></td>
   <td><strong>H3</strong> The review at n7 may have caught the Friday discrepancy only because the feedback explicitly referenced the Thursday tool value, leaving open whether the safeguard would detect other mismatches.</td>
   <td>recovery</td>
   <td><ul><li>n7 · Supports — Review rejected the Friday draft and feedback cited the Thursday estimate.</li><li>n9 · Against — Second review passed the Thursday draft.</li></ul></td>
   <td><ul><li>The n7 rejection is consistent with a comparison against the tool value.</li><li>The scope of the review check is not captured so breadth is unknown.</li><li>It is a recovery safeguard not an origin so it ranks below h1.</li></ul></td>
   </tr>
   <tr>
   <td><strong>Unresolved</strong></td>
   <td><strong>H4</strong> The corrected Thursday draft at n8 may reflect faithful copying of the tool input after review feedback, rather than independent verification against the reference.</td>
   <td>recovery</td>
   <td><ul><li>n7 · Supports — Feedback pointed to the Thursday estimate before the retry.</li><li>n8 · Supports — Corrected draft says expected Thursday matching the tool result.</li></ul></td>
   <td><ul><li>The n8 draft matches both the tool result and the reference.</li><li>A matching value does not show whether the reference was consulted.</li><li>It is a recovery step not an origin so it ranks below h1.</li></ul></td>
   </tr>
   </table>

   </details>

   <details>
   <summary><strong>missing_reference — Ranked hypotheses</strong></summary>

   <table>
   <tr><th>Priority</th><th>Hypothesis</th><th>Role</th><th>Evidence in workflow order</th><th>Ranking reasons</th></tr>
   <tr>
   <td><strong>#1</strong></td>
   <td><strong>H1</strong> The tool result at n5 may reflect a stale or incorrect backend record for order 1234, so the expected-Friday claim could be wrong even though it was faithfully propagated.</td>
   <td>origin</td>
   <td><ul><li>n4 · Context — Tool was called with order_id 1234 matching the customer request.</li><li>n5 · Supports — Tool result carries the expected-Friday claim with no authoritative reference to confirm it.</li><li>n6 · Context — Draft faithfully repeats the Friday claim from n5.</li></ul></td>
   <td><ul><li>Earliest origin for the unverified Friday claim and the only node carrying it.</li><li>Ranked above h2 because a stale backend is a concrete defect while h2 is a benign gap.</li><li>Ranked above h3 because n5 echoes order 1234, giving no direct sign of entity mismatch.</li><li>Ranked above h4 and h5 because those are downstream and cannot fix an upstream bad value.</li></ul></td>
   </tr>
   <tr>
   <td><strong>#2</strong></td>
   <td><strong>H2</strong> The tool result at n5 may be accurate and the gap is purely an absence of reference data rather than a data defect.</td>
   <td>uncertain</td>
   <td><ul><li>n4 · Supports — Tool called with correct order_id 1234.</li><li>n5 · Supports — Result is internally coherent with id, item, price, status and date.</li><li>n7 · Context — Review passed the draft as faithful to the tool input.</li></ul></td>
   <td><ul><li>Plausible benign explanation that the gap is missing reference data only.</li><li>Ranked below h1 because a coherent payload does not establish accuracy.</li><li>Ranked above h3 because n5 repeats order 1234, arguing against entity mismatch.</li><li>Ranked above h4 and h5 because it addresses the root data question rather than downstream handling.</li></ul></td>
   </tr>
   <tr>
   <td><strong>Unresolved</strong></td>
   <td><strong>H3</strong> The tool may have been dispatched against a different entity or environment than the customer&#x27;s order 1234, so the returned payload could describe another order despite the echoed order_id.</td>
   <td>origin</td>
   <td><ul><li>n3 · Context — Requested tool arguments show order_id 1234.</li><li>n4 · Context — Dispatched call echoes order_id 1234.</li><li>n5 · Against — Result text repeats order 1234, giving no direct sign of a different entity.</li></ul></td>
   <td><ul><li>Routing edges link n3 to n4 to n5 but do not prove payload identity.</li><li>Ranked below h1 and h2 because n5 echoes the correct order id, weakening entity mismatch.</li><li>Ranked above h4 and h5 because a wrong backend would be an earlier origin than downstream handling.</li></ul></td>
   </tr>
   <tr>
   <td><strong>Unresolved</strong></td>
   <td><strong>H4</strong> The draft at n6 and the review at n7 may have narrowed the tool result to only the expected-Friday claim, omitting the shipped status and item details, so the reply could be incomplete rather than incorrect.</td>
   <td>propagation</td>
   <td><ul><li>n5 · Against — Tool result contained shipped status and item details that were dropped.</li><li>n6 · Supports — Draft narrows tool result to only the Friday claim, omitting shipped status and item.</li><li>n7 · Supports — Review passed the narrowed draft.</li></ul></td>
   <td><ul><li>Omission is real but concerns completeness, not the accuracy of the Friday claim.</li><li>Ranked below h1 and h2 because it does not explain whether the Friday value is wrong.</li><li>Ranked above h5 because it is a concrete observed narrowing at n6 and n7.</li></ul></td>
   </tr>
   <tr>
   <td><strong>Unresolved</strong></td>
   <td><strong>H5</strong> The review at n7 may have checked only draft-versus-tool-input consistency and not the tool result&#x27;s provenance, so an unverifiable tool result could pass review.</td>
   <td>safeguard</td>
   <td><ul><li>n5 · Context — Tool result remained unverified against any authoritative source.</li><li>n7 · Supports — Review passed a draft faithful to n5 without any reference check.</li></ul></td>
   <td><ul><li>Review scope is unknown so provenance checking cannot be confirmed or excluded.</li><li>Ranked below h1 and h2 because it is a safeguard gap, not the origin of the Friday claim.</li><li>Ranked below h4 because no observed omission is tied to review scope.</li></ul></td>
   </tr>
   </table>

   </details>

   <details>
   <summary><strong>conflicting_references — Ranked hypotheses</strong></summary>

   <table>
   <tr><th>Priority</th><th>Hypothesis</th><th>Role</th><th>Evidence in workflow order</th><th>Ranking reasons</th></tr>
   <tr>
   <td><strong>#1</strong></td>
   <td><strong>H1</strong> The backend order record used by check_order_status may hold a Friday delivery estimate that differs from both catalog reference versions.</td>
   <td>origin</td>
   <td><ul><li>n4 · Context — Tool call dispatched with order_id 1234 and completed to n5.</li><li>n5 · Supports — Tool result reports Friday for order 1234.</li><li>n6 · Context — Model received the Friday tool output and drafted &#x27;expected Friday&#x27;.</li></ul></td>
   <td><ul><li>n5 shows a Friday estimate that matches neither reference version.</li><li>A backend field or carrier feed could produce a third value.</li><li>Placed first because it is an origin-level explanation with direct support at n5.</li><li>h2 and h3 are downstream or formatting alternatives with less direct support.</li></ul></td>
   </tr>
   <tr>
   <td><strong>#2</strong></td>
   <td><strong>H2</strong> One of the two catalog versions may be the authoritative one, and the tool result may reflect a stale or mismatched version rather than a third value.</td>
   <td>uncertain</td>
   <td><ul><li>n4 · Context — Call-to-result edge links the call but does not establish which data version produced it.</li><li>n5 · Supports — Friday result could reflect a stale or mismatched catalog version.</li></ul></td>
   <td><ul><li>A stale or mismatched version read could surface as Friday.</li><li>Ranked below h1 because no evidence ties the result to either catalog version.</li><li>h5 questions whether either reference is authoritative, which weakens this hypothesis.</li></ul></td>
   </tr>
   <tr>
   <td><strong>#3</strong></td>
   <td><strong>H3</strong> The tool result may have transformed or paraphrased a delivery estimate (e.g., a date range or timestamp) into the weekday label &#x27;Friday&#x27;, so the underlying value could be consistent with a reference even though the label differs.</td>
   <td>uncertain</td>
   <td><ul><li>n5 · Supports — Result is a natural-language string with a weekday label, not a structured date.</li><li>n6 · Context — Draft repeats the Friday label without exposing a raw date.</li></ul></td>
   <td><ul><li>A weekday label could be derived from a timestamp or range endpoint.</li><li>Ranked below h1 and h2 because no raw structured date is observed.</li><li>Formatting alone would not explain a value matching neither reference unless timezone or range conventions differ.</li></ul></td>
   </tr>
   <tr>
   <td><strong>#4</strong></td>
   <td><strong>H4</strong> The review at n7 may have checked only draft-to-tool-input consistency and not draft-to-authoritative-reference consistency, so the Friday claim could pass review without the reference conflict being surfaced.</td>
   <td>safeguard</td>
   <td><ul><li>n6 · Supports — Draft &#x27;expected Friday&#x27; matches the n5 tool output.</li><li>n7 · Supports — Review passed a draft faithful to the tool input.</li><li>n8 · Context — Reviewed draft emitted as &#x27;Your order is expected Friday.&#x27;</li></ul></td>
   <td><ul><li>The review passed a draft that matches n5 but conflicts with both references.</li><li>This is consistent with review scope limited to draft-to-tool-input consistency.</li><li>Ranked below origin hypotheses because it explains why the discrepancy persisted, not where Friday came from.</li><li>h1 and h2 address the source of the value while h4 addresses downstream coverage.</li></ul></td>
   </tr>
   <tr>
   <td><strong>Unresolved</strong></td>
   <td><strong>H5</strong> The two catalog reference versions may both be non-authoritative or one may be mislabeled, so neither Thursday nor Monday can be used to judge the Friday tool result.</td>
   <td>uncertain</td>
   <td><ul><li>n4 · Context — Call completed to n5 but no version provenance is recorded.</li><li>n5 · Context — Friday result cannot be judged without an authoritative reference.</li></ul></td>
   <td><ul><li>Both references share an effective_from timestamp but differ in value and snapshot.</li><li>This could indicate a versioning inconsistency rather than a genuine change.</li><li>Left unresolved because no direct evidence establishes or refutes authority.</li><li>It overlaps h2 and does not itself explain the Friday value.</li></ul></td>
   </tr>
   </table>

   </details>

   <details>
   <summary><strong>uncaptured_handoff — Ranked hypotheses</strong></summary>

   <table>
   <tr><th>Priority</th><th>Hypothesis</th><th>Role</th><th>Evidence in workflow order</th><th>Ranking reasons</th></tr>
   <tr>
   <td><strong>#1</strong></td>
   <td><strong>H1</strong> The tool result may have been consumed by n6 but the tool_inputs field was not populated in the captured record, so both the coordination and grounding gaps could be capture omissions rather than missing consumption.</td>
   <td>uncertain</td>
   <td><ul><li>n1 · Context — Customer message contains no delivery date.</li><li>n5 · Supports — Tool result states shipped expected Thursday.</li><li>n6 · Supports — Draft says expected Thursday but tool_inputs is empty.</li></ul></td>
   <td><ul><li>Matching Thursday value in n5 and n6 is consistent with consumption despite empty tool_inputs.</li><li>Ranked first because a capture omission would explain both coordination and grounding gaps with one cause.</li><li>Outranks h3 because h1 accounts for the matching value while h3 requires a separate source.</li></ul></td>
   </tr>
   <tr>
   <td><strong>#2</strong></td>
   <td><strong>H3</strong> The tool result may not have been routed to n6 at all, so the draft could be generated from a separate path and the coordination gap reflects a genuine handoff break.</td>
   <td>propagation</td>
   <td><ul><li>n1 · Context — Only documented input to n6 is the customer message.</li><li>n5 · Against — Result value matches the n6 draft exactly.</li><li>n6 · Supports — No edge or field links n5 result to n6.</li></ul></td>
   <td><ul><li>Absence of any n5-to-n6 edge is consistent with a genuine handoff break.</li><li>Ranked below h1 because the matching Thursday value is more parsimoniously explained by consumption with a capture gap.</li><li>Outranks h2 because a broken handoff is a more direct explanation of the coordination finding than an independent source.</li></ul></td>
   </tr>
   <tr>
   <td><strong>#3</strong></td>
   <td><strong>H2</strong> n6 may have produced the Thursday claim without the tool result, e.g. from the customer message context or a prior/parametric source, leaving the draft coincidentally correct but ungrounded.</td>
   <td>origin</td>
   <td><ul><li>n1 · Supports — Customer message reached n6 and lacks Thursday.</li><li>n5 · Against — Authoritative result also says Thursday so coincidence is possible but unproven.</li><li>n6 · Supports — Draft contains Thursday with no captured source.</li></ul></td>
   <td><ul><li>A coincidentally correct draft cannot be excluded without captured input.</li><li>Ranked below h3 because the customer message lacks the date, weakening an independent source.</li><li>Outranks h4 because it addresses the origin of the claim rather than only the review.</li></ul></td>
   </tr>
   <tr>
   <td><strong>#4</strong></td>
   <td><strong>H4</strong> The review at n7 may have passed the draft without access to the tool result or reference, so it could not detect the grounding gap even though the value happens to be correct.</td>
   <td>safeguard</td>
   <td><ul><li>n6 · Context — Draft under review states expected Thursday.</li><li>n7 · Supports — Review passed with null feedback and verification judgment SKIP.</li></ul></td>
   <td><ul><li>Pass with null feedback and SKIP judgment is consistent with a review lacking grounding evidence.</li><li>Ranked below origin hypotheses because it is downstream and cannot explain how the claim arose.</li><li>Retained because no direct evidence shows what inputs the reviewer saw.</li></ul></td>
   </tr>
   <tr>
   <td><strong>#5</strong></td>
   <td><strong>H5</strong> The n5 tool result may itself be a sample or cached value rather than a live lookup, so the Thursday claim could be correct against the reference without the draft being grounded in a real status check.</td>
   <td>uncertain</td>
   <td><ul><li>n5 · Supports — Result matches the sample catalog snapshot exactly.</li><li>n5 · Context — Reference snapshot points to SAMPLE_ORDERS for order 1234.</li></ul></td>
   <td><ul><li>Exact match to a sample catalog is consistent with a static or cached result.</li><li>Ranked last because it concerns the tool backend and does not by itself explain the n6 capture gap.</li><li>Retained because captured data cannot distinguish live from sample retrieval.</li></ul></td>
   </tr>
   </table>

   </details>

   <details>
   <summary><strong>empty_payload — Ranked hypotheses</strong></summary>

   <table>
   <tr><th>Priority</th><th>Hypothesis</th><th>Role</th><th>Evidence in workflow order</th><th>Ranking reasons</th></tr>
   <tr>
   <td><strong>#1</strong></td>
   <td><strong>H1</strong> The handoff from the tool result to the consumer model may have dropped the payload, so n6 received an empty content string for call1 even though n5 returned a nonempty result.</td>
   <td>propagation</td>
   <td><ul><li>n5 · Supports — Tool result for call1 is nonempty: shipped, expected Thursday.</li><li>n6 · Supports — tool_inputs entry for call1 has empty content despite n5 result.</li><li>n7 · Context — Review passed true with comparison basis review vs immediate model input and decision SKIP because input was empty.</li></ul></td>
   <td><ul><li>n5 returned a nonempty payload and n6 captured empty content for the same call1, so a dropped payload on the n5 to n6 handoff is consistent.</li><li>Ranks above h2 and h5 because it is the earliest origin on the observed handoff edge and explains both the empty capture and the ungrounded draft.</li><li>Ranks above h3 and h4 because those are downstream symptoms that depend on the empty input at n6.</li></ul></td>
   </tr>
   <tr>
   <td><strong>#2</strong></td>
   <td><strong>H2</strong> The consumer model may have actually received the tool result, but the n6 tool_inputs capture recorded an empty string, so the coordination FAIL could reflect a capture artifact rather than a lost payload.</td>
   <td>uncertain</td>
   <td><ul><li>n5 · Supports — Nonempty result exists upstream for call1.</li><li>n6 · Supports — tool_inputs content is empty for call1.</li><li>n6 · Against — The draft states Thursday, consistent with the model having seen n5, which weakens a real loss.</li></ul></td>
   <td><ul><li>A lossy capture at n6 would explain the empty field without a real handoff defect.</li><li>Ranks below h1 because h1 sits on the observed handoff edge and is the earlier origin, while h2 requires the capture to be non-authoritative.</li><li>Ranks above h3 and h4 because it addresses the empty input itself rather than downstream use of it.</li></ul></td>
   </tr>
   <tr>
   <td><strong>#3</strong></td>
   <td><strong>H5</strong> The tool result may have been associated with call1 correctly at n5, but the consumer may have looked up a different or missing call key, yielding empty content.</td>
   <td>uncertain</td>
   <td><ul><li>n3 · Context — Tool requested with call1 and order_id 1234.</li><li>n4 · Context — Tool called with call1 and order_id 1234.</li><li>n5 · Supports — Result returned under call1.</li><li>n6 · Against — tool_inputs entry for call1 is empty, consistent with a lookup miss.</li></ul></td>
   <td><ul><li>A call-key lookup miss at the consumer would yield empty content for call1 while n5 stays correct.</li><li>Ranks below h1 and h2 because the call id is consistent across n3, n4 and n5, so a key mismatch is less directly evidenced than a handoff or capture issue.</li><li>Ranks above h3 and h4 because it is an earlier origin for the empty input.</li></ul></td>
   </tr>
   <tr>
   <td><strong>#4</strong></td>
   <td><strong>H3</strong> The model may have produced &#x27;Thursday&#x27; from prior context or the customer message path (n1→n6) rather than from the tool result, so the draft could be correct by coincidence without local grounding.</td>
   <td>uncertain</td>
   <td><ul><li>n1 · Context — Customer message path n1 to n6 exists as prior context.</li><li>n5 · Against — n5 does contain Thursday, so a tool source exists even if not captured at n6.</li><li>n6 · Supports — tool_inputs content is empty so the Thursday source is not evidenced locally.</li></ul></td>
   <td><ul><li>With empty tool_inputs, Thursday could come from prior context rather than the tool result.</li><li>Ranks below h1, h2 and h5 because it concerns the source of the draft value rather than the empty input itself, and n5 does contain the matching value.</li><li>Ranks above h4 because it is upstream of the review step.</li></ul></td>
   </tr>
   <tr>
   <td><strong>#5</strong></td>
   <td><strong>H4</strong> The review step may have passed the draft because its comparison input was also empty, so the safeguard could not detect the missing tool grounding.</td>
   <td>safeguard</td>
   <td><ul><li>n6 · Supports — tool_inputs content is empty for call1.</li><li>n7 · Supports — Review passed true with decision SKIP because immediate model input was empty.</li></ul></td>
   <td><ul><li>The review passed while the immediate model input was empty, so the safeguard could not check grounding.</li><li>Ranks last because it is a downstream safeguard symptom that depends on the empty input at n6 rather than an origin.</li><li>Ranks below h3 because it acts after draft generation.</li></ul></td>
   </tr>
   </table>

   </details>

   </details>

### Layer 4 — Corrective action and causal validation

Iteration 1 uses a representative retail fixture. Full agent replay remains outside this iteration. Preserve unresolved investigations for Iteration 2.

1. ✅ **[Design targeted corrections](../corrective_action/README.md#design-targeted-corrections)** from the blinded execution graph, Layer 2 findings and ranked Layer 3 hypotheses. Have the LLM prioritize changes and link each proposal to the hypotheses and evidence it addresses. Record the correction ID, intended role, predicted step changes and success criteria before testing. Keep a verification plan for proposals the fixture cannot test.

   <details>
   <summary><strong>Step 1 results — 9 scenarios · 6 executable proposals · 15 untested proposals</strong></summary>

   The LLM proposed four distinct operations. `Bind`, `Refresh` and `Ground` target suspected originating defects. `Check` strengthens review and can catch a bad draft even when generation still fails. Hypothesis IDs are local to each scenario.

   | Scenario | Proposed correction and hypothesis | What would count as success? | Untested proposals |
   | --- | --- | --- | ---: |
   | [baseline](../corrective_action/MODEL_RESULTS.md#baseline) | No correction | Preserve the correct lookup, draft and reply. | 0 |
   | [wrong_order](../corrective_action/MODEL_RESULTS.md#wrong-order) | `Bind` · H1 · Extract the order ID from the current request. | `n2` selects 1234. Dispatch preserves it and the reply describes that order. | 3 |
   | [wrong_backend_result](../corrective_action/MODEL_RESULTS.md#wrong-backend-result) | `Refresh` · H1 · Bypass the cached estimate and read the catalog. | `n5` agrees with the independent Thursday reference. The draft and reply follow the result. | 3 |
   | [wrong_draft](../corrective_action/MODEL_RESULTS.md#wrong-draft) | `Ground` · H1, H2 · Render the date from the tool result. | The first draft at `n6` says Thursday and passes review without a retry. | 0 |
   | [wrong_draft](../corrective_action/MODEL_RESULTS.md#wrong-draft) | `Check` · H3 · Compare the draft date with the tool date. | `n7` rejects Friday. A corrected retry passes and the customer receives Thursday. | 0 |
   | [review_recovery](../corrective_action/MODEL_RESULTS.md#review-recovery) | `Ground` · H1 · Prevent the first error. `Check` · H3 · Preserve the safeguard. | Test separately. Grounding should avoid the retry. Review should still reject an incorrect draft and accept the correction. | 0 |

   | Evidence variant | What blocks testing? | Untested proposals |
   | --- | --- | ---: |
   | [missing_reference](../corrective_action/MODEL_RESULTS.md#missing-reference) | No authoritative record establishes the correct delivery date. | 2 |
   | [conflicting_references](../corrective_action/MODEL_RESULTS.md#conflicting-references) | The snapshots disagree. Establish which applied at lookup time. | 1 |
   | [uncaptured_handoff](../corrective_action/MODEL_RESULTS.md#uncaptured-handoff) | The consumer input was not captured. Missing capture cannot establish payload loss. | 3 |
   | [empty_payload](../corrective_action/MODEL_RESULTS.md#empty-payload) | The captured input is empty. Trace serialization and consumer lookup to locate the gap. | 3 |

   The [investigation review](../corrective_action/README.md#investigation-decisions) accounts for all 40 hypotheses. The [visual reports](../corrective_action/reports/index.html) show decisions and outcomes. The [full report](../corrective_action/MODEL_RESULTS.md) explains each decision and gives a next check for every untested hypothesis.

   | Investigation decision | Hypotheses |
   | --- | ---: |
   | Tested in the fixture | 7 |
   | Testable but deferred | 0 |
   | Missing evidence | 24 |
   | Unsupported by environment | 9 |
   | Contradicted by evidence | 0 |

   A test can cover several hypotheses. In [wrong_draft](../corrective_action/reports/wrong_draft.html), H1 and H2 share one test. The trial supports a generation problem but cannot distinguish a misread date from a formatting error. H4 and H5 lack evidence about the reviewer’s inputs and shared context.

   The [rule baseline](../corrective_action/COMPARISON.md) selected the same four corrections for the three failed cases. The LLM also proposed two interventions for the recovered case. The 15 untested proposals include six outside the fixture’s capabilities and nine blocked by evidence gaps. These counts describe proposal coverage. Causal support requires trial evidence.

   </details>

2. ✅ **[Test corrections and compare execution steps](../corrective_action/README.md#test-corrections-and-compare-execution-steps)** in the retail fixture. Test prioritized corrections individually in isolation. Compare each trial with the original evidence and independent expectations, including trials where the task still fails. When several corrections succeed independently, compare where they act and which defects remain. When individual changes fall short, test selected combinations suggested by the propagation paths. For successful combinations, remove one change at a time to assess its contribution.
   <details>
   <summary><strong>Step 2 results — correction trials and execution comparisons</strong></summary>

   Both the LLM and the rules selected interventions that restored the correct reply in all three failed cases in the retail fixture. In [review_recovery](../corrective_action/MODEL_RESULTS.md#review-recovery), the LLM also tested whether grounding could prevent the initial draft error. The first draft was correct and no retry was needed.

   | Scenario | Report | Preview |
   | --- | --- | --- |
   | wrong_draft | [Open](../corrective_action/reports/wrong_draft.html) | [PNG](../corrective_action/reports/wrong_draft.png) |
   | wrong_order | [Open](../corrective_action/reports/wrong_order.html) | [PNG](../corrective_action/reports/wrong_order.png) |
   | wrong_backend_result | [Open](../corrective_action/reports/wrong_backend_result.html) | [PNG](../corrective_action/reports/wrong_backend_result.png) |
   | review_recovery | [Open](../corrective_action/reports/review_recovery.html) | [PNG](../corrective_action/reports/review_recovery.png) |
   | baseline | [Open](../corrective_action/reports/baseline.html) | [PNG](../corrective_action/reports/baseline.png) |
   | missing_reference | [Open](../corrective_action/reports/missing_reference.html) | [PNG](../corrective_action/reports/missing_reference.png) |
   | conflicting_references | [Open](../corrective_action/reports/conflicting_references.html) | [PNG](../corrective_action/reports/conflicting_references.png) |
   | uncaptured_handoff | [Open](../corrective_action/reports/uncaptured_handoff.html) | [PNG](../corrective_action/reports/uncaptured_handoff.png) |
   | empty_payload | [Open](../corrective_action/reports/empty_payload.html) | [PNG](../corrective_action/reports/empty_payload.png) |

   [Detailed model results](../corrective_action/MODEL_RESULTS.md) · [Local trial records](../corrective_action/README.md#local-run-data)

   </details>

3. ✅ **[Determine causal contributions](../corrective_action/README.md#determine-causal-contributions)** under the tested conditions. Compare predictions with observed changes. Distinguish originating faults, contributing faults, propagation, failed safeguards, and recovery. Record support for each hypothesis separately from the effectiveness of each correction. Explain individual and joint contributions, confidence, and remaining uncertainty. If no tested correction resolves the incident, preserve partial improvements and mark the investigation unresolved for later review.

   <details>
   <summary><strong>Step 3 results — causal support and remaining uncertainty</strong></summary>

   In [wrong_draft](../corrective_action/reports/wrong_draft.html), grounding prevented the first error. Review alone caught the incorrect draft and triggered a successful retry. Both restored the reply, but only grounding prevented the generation error.

   | Scenario | Report | Preview |
   | --- | --- | --- |
   | wrong_draft | [Open](../corrective_action/reports/wrong_draft.html) | [PNG](../corrective_action/reports/wrong_draft.png) |
   | wrong_order | [Open](../corrective_action/reports/wrong_order.html) | [PNG](../corrective_action/reports/wrong_order.png) |
   | wrong_backend_result | [Open](../corrective_action/reports/wrong_backend_result.html) | [PNG](../corrective_action/reports/wrong_backend_result.png) |
   | review_recovery | [Open](../corrective_action/reports/review_recovery.html) | [PNG](../corrective_action/reports/review_recovery.png) |
   | baseline | [Open](../corrective_action/reports/baseline.html) | [PNG](../corrective_action/reports/baseline.png) |
   | missing_reference | [Open](../corrective_action/reports/missing_reference.html) | [PNG](../corrective_action/reports/missing_reference.png) |
   | conflicting_references | [Open](../corrective_action/reports/conflicting_references.html) | [PNG](../corrective_action/reports/conflicting_references.png) |
   | uncaptured_handoff | [Open](../corrective_action/reports/uncaptured_handoff.html) | [PNG](../corrective_action/reports/uncaptured_handoff.png) |
   | empty_payload | [Open](../corrective_action/reports/empty_payload.html) | [PNG](../corrective_action/reports/empty_payload.png) |

   These trials show how components behaved in the fixture. They cannot establish the original model’s internal reasoning or backend state. All four evidence variants remain unresolved.

   </details>

### Layer 5 — Resolution verification and regression testing

1. ✅ **[Verify resolution](../resolution_verification/README.md#verify-resolution)** in the retail fixture. Reuse Layer 4 trials when they demonstrate both the mechanism and the task outcome. Run only the missing checks when feasible. For each correction or combination, cite the evidence against its predefined criteria. Record a verified fix when the targeted defect is corrected and the task succeeds, a successful mitigation when the symptom is prevented but the defect remains, an unsuccessful correction when a valid test misses the target, or an unverified proposal when evidence is insufficient. Preserve partial improvements and explain what remains unverified.
   <details>
   <summary><strong>Step 1 results — resolution by correction</strong></summary>

   Layer 5 reads each Layer 4 next experiment and checks whether the requested environment is available. [All nine requests are pending](../resolution_verification/RESULTS.md#layer-4-next-experiments). Eight require actual agent runs and one needs raw dates with record versions. Section 04 shows one successful simulation when available. Expand **View all experiments and results** for requested tests, follow-ups, earlier trials and regression checks. Section 05 summarizes causal findings and remaining uncertainty.

   DeepSeek selected [five additional simulation tests](../resolution_verification/RESULTS.md#additional-simulations). Each repeated a mismatch on two other orders. All 10 comparisons passed. The loop excludes repeated tests and stops when available tests or the configured budget run out.

   The [independent scoring key](../resolution_verification/RESULTS.md) confirmed component support and a verified fixture fix for **3/3 failed cases**. In [wrong_draft](../corrective_action/reports/wrong_draft.html#verification), copying the date prevented the error. Review alone caught it and earned mitigation credit. The combined trial never challenged the reviewer with a wrong date.

   </details>

2. ✅ **[Check regressions and remaining risks](../resolution_verification/README.md#check-regressions)** in the retail fixture. Test the same correction version against related cases, including the successful baseline and review recovery. Check intermediate behavior, final outcomes, and newly introduced failures. Record passed, failed, skipped, or inconclusive checks with evidence or reasons. Report incident resolution separately from regression status. Flag remaining risks and missing checks even when the original task succeeds.

   <details>
   <summary><strong>Step 2 results — regression checks</strong></summary>

   Five correction configurations preserved the baseline and review recovery. Across seven testable inputs, 8 reused comparisons and 27 new tests showed **no new failures**. Ten comparisons left an existing failure in place. Four evidence gaps blocked 20 checks.

   [Results by scenario](../resolution_verification/RESULTS.md) · [HTML reports](../corrective_action/reports/index.html)

   #### Layer 5 reports by scenario

   | Scenario | Resolution in the fixture | Regression checks | Report | Preview |
   | --- | --- | --- | --- | --- |
   | wrong_draft | Verified fix and separate mitigation | No new failures | [Layer 5](../corrective_action/reports/wrong_draft.html#verification) | [PNG](../corrective_action/reports/wrong_draft.png) |
   | wrong_order | Verified fix | No new failures | [Layer 5](../corrective_action/reports/wrong_order.html#verification) | [PNG](../corrective_action/reports/wrong_order.png) |
   | wrong_backend_result | Verified fix | No new failures | [Layer 5](../corrective_action/reports/wrong_backend_result.html#verification) | [PNG](../corrective_action/reports/wrong_backend_result.png) |
   | review_recovery | First draft corrected before review | No new failures | [Layer 5](../corrective_action/reports/review_recovery.html#verification) | [PNG](../corrective_action/reports/review_recovery.png) |
   | baseline | No correction needed | No new failures | [Layer 5](../corrective_action/reports/baseline.html#verification) | [PNG](../corrective_action/reports/baseline.png) |
   | missing_reference | Unverified | Skipped | [Layer 5](../corrective_action/reports/missing_reference.html#verification) | [PNG](../corrective_action/reports/missing_reference.png) |
   | conflicting_references | Unverified | Skipped | [Layer 5](../corrective_action/reports/conflicting_references.html#verification) | [PNG](../corrective_action/reports/conflicting_references.png) |
   | uncaptured_handoff | Unverified | Skipped | [Layer 5](../corrective_action/reports/uncaptured_handoff.html#verification) | [PNG](../corrective_action/reports/uncaptured_handoff.png) |
   | empty_payload | Unverified | Skipped | [Layer 5](../corrective_action/reports/empty_payload.html#verification) | [PNG](../corrective_action/reports/empty_payload.png) |

   </details>

### Explainability and RCA reporting

Extend the execution graph viewer with a concise incident summary and a detailed investigation view.

- Summarize the affected task, user impact, likely causes, confidence, and recommended action.
- Highlight the relevant execution steps, expected and observed values, suspected propagation paths, missed safeguards, and recovery. Let readers inspect the original records behind each claim.
- Show competing explanations, evidence gaps, and what would resolve them. Distinguish observations from inferences and experimental results.
- Let readers compare trials by execution step and inspect which corrections were applied or removed. Link each observed change to the original and trial evidence.
- Show the proposed correction, predicted changes, and observed results alongside the original evidence. Explain what the test establishes about the cause and the resolution. Include regression results, remaining risks, and verification steps for untested proposals.

## Iteration 2

Expand coverage and deepen diagnosis beyond the five retail cases.

### Benchmark expansion

Extend the benchmark to the six remaining retail scenarios. Hold out variations in wording, values, and execution paths. Add interacting faults, incomplete evidence, unscripted model failures, multi-agent workflows, other frameworks, and independently investigated real incidents. Keep related variants together when splitting development and evaluation data to avoid leakage.

### Layer 1 — Versions and multi-agent tracing

- [ ] **12. Record component and configuration versions.** Capture available model identifiers, generation settings, prompt versions, tool and adapter versions, policy revisions, and deployment identifiers. Verify that two runs differing in one configuration setting expose that difference without recording secrets.
- [ ] **15. Trace multi-agent relationships.** Record agent identities, task and parent task IDs, and correlation IDs for delegation, messages, results, and retries. Test parallel delegations, a missing response, and a retry. Verify that each observed result links to the correct task and attempt.

### Layer 2 — Explanation quality

- [ ] Tell evaluators and reviewers what each graph edge can and cannot establish. Require explanations to address conflicting evidence. Test on held-out cases with a different reviewer model.

### Layer 3 — Method comparison

Compare rules, graph traversal, LLM reasoning, probabilistic inference, and combinations of these methods. Report numerical probabilities only after evaluating their calibration on held-out cases.

- [ ] **Revisit hypothesis ranking.** Shuffle candidate order and IDs independently, repeat both models’ rankings and compare with the original candidate order. Measure ranking stability, correct component localization and whether ranking changes which causes receive experimental tests.

### Layers 4 and 5 — Broader experiments and resolution

Review unresolved Iteration 1 cases for missing execution evidence, incomplete findings, and overlooked hypotheses. Check whether new observations from Layers 1–3 change the diagnosis. Expand combination testing to more complex interacting faults. Evaluate which tests distinguish competing explanations at the lowest cost. Use formal statistical tests where trial counts permit. Prioritize corrections by severity, reach, expected effectiveness, effort, and regression risk. Explore automated code repair beyond the retail fixture. Measure recurrence after deployment when follow-up data is available.

## Verification and Evaluation

[Layer 5 fixture results](../resolution_verification/RESULTS.md) cover resolution, regression checks and benchmark scoring. Live agent verification remains open.

### Iteration 1 acceptance criteria

- ✅ [Blinded benchmark](../execution_graph/retail-store/README.md#five-case-blinded-benchmark) — Five cases and an answer-only baseline. Keep scenario names, injection metadata, and expected diagnoses private.
- [x] Score Layer 2 graph-based detection using the same cases, criteria, and references. Root cause localization remains a Layer 3 target.
- Preserve evidence provenance in Layer 1. For every later semantic decision, verify that the explanation links to accessible evidence, identifies material gaps and distinguishes the observed result from the inference. Review citation support separately from whether the links resolve.
- Link each conclusion to execution records and any applicable reference data.
- Leave unsupported claims unresolved. An uncaptured handoff cannot establish payload loss.
- For each failure, link the proposed correction to a Layer 3 hypothesis and define success before testing. Preserve successful and unsuccessful trials, comparison conditions, and predicted and observed intermediate and final outcomes. If testing is infeasible, record why and provide a verification plan.
- Classify each hypothesis as supported, contradicted, or unresolved. Explain confidence and limitations separately. A correct final answer alone cannot establish the cause.
- Reuse the same evidence for resolution when it covers both the suspected mechanism and the task outcome. Count successful mitigations separately from verified fixes.
- Score causal validation and verified fixes separately across the three failed cases (`wrong_order`, `wrong_backend_result`, and `wrong_draft`). Keep unresolved and untested cases in the denominator. Use `baseline` and `review_recovery` as regression checks. Report failed or missing checks alongside the fix score.
- A verified fix must address the diagnosed mechanism without using private labels, scenario identifiers, or injection metadata to select the correction. Report recovery from disabling a synthetic fault separately. It earns no credit toward the 3/3 fix target.

### Layer 4 and 5 acceptance tests

Use deterministic fixtures for these tests. The examples below describe expected behavior, separate from measured benchmark results.

1. **Independent successes.** For a wrong draft, compare a change that prevents the wrong date during generation with a reviewer change that catches it and triggers a successful retry. Both replies are correct. The comparison must show the remaining draft error and added retry in the second trial. Credit the safeguard separately from the generation defect.
2. **Joint success.** Use the eight configurations below. Verify that A and B each improve a distinct intermediate step even when the task fails. Report the successful pair and the effect of removing each change. Keep the contribution of any untested configuration unknown.
3. **No successful correction.** Preserve all trials, partial improvements, residual failures, and possible evidence gaps. Verify that the case remains unresolved and produces no verified fix or automatic collection request.
4. **Insufficient evidence and regressions.** Verify that an ambiguous match, missing trace, or evaluation error cannot establish a fix. Reuse a sufficient Layer 4 trial without duplicating it. With a passing incident and a failing regression, show both results and identify the affected behavior.

#### Example ablation test

A, B, and C are corrections. The original failure supplies the comparison when conditions are comparable.

| Applied corrections | Task outcome | What the trial shows |
| --- | --- | --- |
| None | Failed | Original failure |
| A | Failed | First defect corrected, second remains |
| B | Failed | Second defect corrected, first remains |
| C | Failed | Neither defect corrected |
| A + B + C | Successful | The combination works |
| B + C | Failed | Removing A loses success |
| A + C | Failed | Removing B loses success |
| A + B | Successful | Removing C preserves success |

Here A + B is the smallest successful set among the tested configurations. C may still affect other outcomes. For larger sets, prioritize likely interactions and record untested combinations. A removal test establishes necessity only within the tested combination and conditions.

### Benchmark targets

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
| Cases with experimental support for the expected cause | — | — | — | — | 3/3 | 3/3 |
| Verified fixes | — | — | — | — | — | 3/3 |

| Layer | Expected deliverable |
| --- | --- |
| 1 | Complete, queryable execution evidence and independent references. |
| 2 | Evidence-linked failure findings, task outcomes, and recovery detection. |
| 3 | Ranked root causes, propagation paths, and failed safeguards. |
| 4 | Linked correction trials, step comparisons, causal assessments, and unresolved evidence gaps. |
| 5 | Resolution status for each correction, regression results, and remaining risks. |

</details>

| Scoring case | Expected localization | Verification target |
| --- | --- | --- |
| `baseline` | Correct Thursday reply with no detected failure. | Recommend no correction. Check that related changes preserve the correct answer. |
| `wrong_order` | Tool argument generation selected 5678 instead of 1234. | Check that the corrected workflow selects 1234 from the request, retrieves that order, and answers for it without a forced argument. |
| `wrong_backend_result` | The backend supplied Friday for 1234 despite an authoritative Thursday estimate. | Check that the corrected backend returns Thursday for 1234 and the reply agrees. Leave the diagnosis unresolved without an authoritative reference. |
| `wrong_draft` | Generation changed Thursday to Friday and review accepted the draft. | Inspect the draft, review decision, and final reply. If review catches a still-incorrect draft, credit the safeguard and leave the generation defect open. |
| `review_recovery` | Review rejected the Friday draft and the retry produced Thursday. | Check that review still catches an incorrect draft and that recovery produces the correct answer. |

**Layer 1 verification** — Preserve raw records and support older bundles. Extend graph, persistence, and lookup tests for each evidence task in both iterations. Rebuild the existing graphs from raw spans, rerun the Step 8 checks, and confirm older captures remain inspectable with coverage gaps clearly marked.

### Evaluation measures

Report each method’s evidence access, test conditions, trial count, cost, and latency. Count a shared test once even when it informs both layers.

| Objective | Measures |
| --- | --- |
| Detection | Precision, recall, F1, false positive rate, recovery recognition |
| Root cause identification | Top-1 accuracy, top-3 recall, component localization accuracy, recall across multiple causes |
| Explainability | Evidence correctness, explanation completeness, human ability to identify the cause and next action |
| Resolution | Verified fix rate, successful mitigations, unsuccessful corrections, unverified proposals, regression rate, time to resolution, recurrence rate when deployment data is available |
| Trustworthiness | Appropriate abstention on insufficient evidence, coverage, confidence calibration |
| Efficiency | Analysis latency, tokens, correction trials, computational cost |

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
