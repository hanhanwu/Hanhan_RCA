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

**Input** — One agent turn, including the user request, available instructions and conversation context, execution events, and the final output or terminal error.

**Output** — A directed graph per turn. Nodes represent spans and events and preserve their inputs, outputs, and available metadata. Edges record observed relationships. Keep the session ID so related turns can be retrieved for multi-turn analysis. Layer 2 uses this evidence to evaluate suspected failures.

### Steps

1. ✅ **Set up Parlant**
2. ✅ **Configure a customer service agent**
3. ✅ **Implement runtime tracing**
4. ✅ **Define and capture RCA scenarios**

   <details>
   <summary>Initial RCA scenarios</summary>

   The [Step 4 fixture](../execution_graph/retail-store/tests/step4_rca.py) covers a successful baseline, unrecovered failures, and recovery. The wrong-order, wrong-backend, and wrong-draft cases produce the same Friday reply through different faults.

   | Scenario | Stage | Example scenario | Evidence RCA should use |
   | --- | --- | --- | --- |
   | `baseline` | End-to-end success | The agent looks up order `1234` and reports the correct Thursday estimate. | The tool result and final reply. |
   | `stale_policy` | Retrieval | The agent receives an outdated shipping policy. | The document returned and what reached the model. |
   | `stale_memory` | Cross-session memory | The customer changes email to SMS, but a new session recalls email. | Both writes, the later read, and the value passed to the model. |
   | `wrong_order` | Tool arguments | The agent checks order `5678` when the customer asked about `1234`. | The customer request, selected tool, and arguments. |
   | `wrong_backend_result` | Tool execution | The agent requests `1234`, but the backend returns the wrong delivery date. | The arguments, tool result, and expected value from the fixture. |
   | `tool_timeout` | Tool execution | The agent requests `1234`, but the backend stalls past the tool deadline. | The arguments, tool timeout event, and error delivered to the model. |
   | `missing_tool_result` | Tool-to-model handoff | The tool returns Thursday, but the model receives an empty tool response. | The successful tool result and the empty model input for the same call. |
   | `wrong_draft` | Response generation and verification | The tool returns Thursday, but the draft says Friday and the reviewer accepts it. | The model input, generated draft, review decision, and final reply. |
   | `review_recovery` | Verification and recovery | The reviewer rejects the wrong Friday draft and the next draft fixes it. | The draft, review decision, feedback, and final reply. |
   | `stale_order_in_follow_up` | Multi-turn context | A follow-up about the current order uses an order ID from an earlier turn. | The relevant messages, their turn traces, and the order ID passed to the tool. |

   </details>

   <details>
   <summary>Implemented scenarios and fault locations</summary>

   | Scenario | What the fixture ran | Agent component where the error began | Where to check the trace | Observed outcome |
   | --- | --- | --- | --- | --- |
   | `baseline` | Looked up order `1234` with the standard demo data. | None. | `tool.result` and `retail.messages_emitted` both show Thursday. | ✅ Correct Thursday reply. |
   | `stale_policy` | Asked about shipping for a $60 subtotal with an outdated policy file. | **Retrieval data source (`shipping.md`)** carried the old $8.95 fee. The current fee was $6.95. | `retail.policy_retrieval` shows the stale document. `retail.llm.input` shows what reached the model. | ❌ Incorrect $8.95 reply. |
   | `stale_memory` | Saved email, changed it to SMS, and asked for the preference in a fresh session. | **Preference decoding** changes the retrieved SMS value to email in the versioned fixture. Earlier captures injected this at `CustomerMetadata.get`. | `retail.memory_write` shows both saves. The later `retail.memory_read` and `retail.llm.input` show email. | ❌ Incorrect email reply in the new session. |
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
   <summary>stale_policy — Workflow comparison</summary>

   | Workflow step | ✅ Unmodified run | ❌ Fault-injected run |
   | --- | --- | --- |
   | Customer request | Shipping cost for a $60 subtotal | Same request |
   | Policy retrieval | Current `shipping.md` supplies **$6.95** | Fixture copy of `shipping.md` supplies **$8.95** |
   | Model input | Live model receives $6.95 | Scripted model receives $8.95 |
   | Final reply | $6.95 | $8.95 |

   </details>

5. ✅ **Define execution, node, and edge schemas** — Preserve session, trace, and span IDs, event payloads, timestamps, and references to raw records.
6. ✅ **Build the execution graph with NetworkX** — Represent span nesting, timing, observed data flow, and retries while preserving concurrent operations and partial traces. Generate a standalone HTML preview from the saved traces.
7. ✅ **Persist and query the evidence** — Save raw spans as JSONL and graphs as JSON in a local bundle. Look up a trace by ID or list turns in a session. Existing Step 4 captures can be used to build the bundle.
8. ✅ **Verify the saved evidence** — Check the reloaded graphs against raw spans and the Step 4 fixture expectations. Cover partial captures and missing evidence in the graph tests.

   <details>
   <summary>Verification results</summary>

   All 15 saved graphs matched the graphs rebuilt from their raw spans and passed trace and session lookup checks. The 14 scripted turns also passed the scenario checks below. [Verifier](../execution_graph/retail-store/tests/step8_verify.py)

   | Scenario | Evidence confirmed in the saved graph | Result |
   | --- | --- | --- |
   | `baseline` | Order `1234` returned Thursday, and the reply said Thursday. | Pass |
   | `stale_policy` | The outdated $8.95 policy reached the model. | Pass |
   | `stale_memory` | Both preference writes were preserved, and the later session received the old email value. | Pass |
   | `wrong_order` | The tool was called with `5678` for a request about `1234`. | Pass |
   | `wrong_backend_result` | The tool was called with `1234` and returned Friday. | Pass |
   | `tool_timeout` | The timeout was recorded and reached the model. | Pass |
   | `missing_tool_result` | The tool returned Thursday, and the model received an empty message for the same call. | Pass |
   | `wrong_draft` | The model received Thursday, drafted Friday, and the reviewer accepted it. | Pass |
   | `review_recovery` | The reviewer rejected Friday, its feedback reached the retry, and the final reply said Thursday. | Pass |
   | `stale_order_in_follow_up` | All three turns were retrievable in order, and the follow-up used the older order ID. | Pass |

   The graph tests passed checks for parallel tool calls and partial captures, including that an unrecorded tool handoff produces no edge. [Graph tests](../execution_graph/retail-store/tests/test_execution_graph.py)

   </details>

9. ✅ **Visualize the execution graph** — Generate the [standalone execution graph](../execution_graph/demo/index.html) from the saved Step 4 graphs. Inspect node payloads and edge evidence, and open other turns from the same session.

See the [Layer 1 commands](../execution_graph/retail-store/README.md#save-query-and-verify-the-evidence) to reproduce the bundle, verification, and report.

### Evidence tasks for Layers 2–5

Keep one graph per turn and add explicit links across graphs. Preserve the existing raw records and support older bundles that lack the new fields.

- [x] **10. Link turns and sessions.** Connect earlier messages and memory events by session, customer, key, and version. Leave ambiguous matches unresolved.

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

- [x] **11. Capture state changes and snapshots.** Record each update and compare stored, selected, and returned values. Preserve unknowns when evidence is missing.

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

- [ ] **12. Record component and configuration versions.** Capture available model identifiers, generation settings, prompt versions, tool and adapter versions, policy revisions, and deployment identifiers. Verify that two runs differing in one configuration setting expose that difference without recording secrets.
- [ ] **13. Track evidence completeness.** Record which sources were instrumented and which records were missing, truncated, redacted, or unavailable. Test an empty captured tool message alongside an uncaptured handoff. Only the former establishes an empty payload.
- [ ] **14. Attach independent reference data.** Store the source, version, effective time, and snapshot reference for authoritative order, policy, and state data. Keep these separate from what the model saw and from private benchmark labels. Verify that a lookup uses the reference valid at execution time and flags unavailable or conflicting references.
- [ ] **15. Trace multi-agent relationships.** Record agent identities, task and parent task IDs, and correlation IDs for delegation, messages, results, and retries. Test parallel delegations, a missing response, and a retry. Verify that each observed result links to the correct task and attempt.

**Verification** — Extend graph, persistence, and lookup tests for each task. Rebuild the existing graphs from raw spans, rerun the Step 8 checks, and confirm older captures remain inspectable with coverage gaps clearly marked.

## Layer 2 — Semantic failure detection

**Input** — The Layer 1 graph and any available criteria for judging the run, such as user constraints, tool specifications, or an expected answer.

**Output** — Findings linked to the relevant graph nodes. Each finding describes the expected and observed behavior, the evidence, and whether it supports or rules out a suspected failure or leaves it unresolved.

### Planned steps

1. Derive expectations from user intent, instructions, business rules, tool contracts, expected state transitions, and available authoritative references. Record the source of each expectation.
2. Combine deterministic checks for arguments, payloads, and timeouts with semantic evaluation of intent and groundedness. Compare state history and execution structure to detect stale reads, missing work, and skipped checks.
3. Assess individual steps and the overall task separately. Classify the task as successful, recovered, degraded, failed, or unresolved. For example, a rejected Friday draft followed by a correct Thursday reply is a recovered error.
4. Record the category, expected and observed behavior, node references, impact, supporting and contradictory evidence, missing information, and confidence for each finding. Evaluate without access to scenario names or injected fault labels.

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

## Layer 3 — Root cause inference

**Input** — Execution graphs, semantic findings, task expectations, and any relevant historical evidence.

1. Trace each symptom backward through observed dependencies. Locate where the execution first diverged from expectations and where the error could have been caught.
2. Generate competing explanations, including interacting faults. For an incorrect delivery date, consider order selection, backend data, handoff integrity, draft generation, and review.
3. Build a separate graph of suspected causal relationships. Label originating faults, propagation paths, failed safeguards, symptoms, and recovery. Link each proposed relationship to supporting and contradictory evidence.
4. Rank candidates by evidence strength and identify the next observation or intervention that could distinguish them. Compare rules, graph traversal, LLM reasoning, probabilistic inference, and combinations of these methods. Report numerical probabilities only after evaluating their calibration on held-out cases.

**Output** — Ranked hypotheses with implicated steps, component boundaries, evidence for and against each explanation, and unresolved questions. If the tool and reply agree on Friday and independent order data is unavailable, leave backend correctness unresolved.

## Layer 4 — Causal validation

**Input** — Ranked hypotheses, original execution evidence, and a reproducible test environment where available.

1. Reproduce the original outcome using captured state, configuration, and tool responses. Record any differences from the original environment. Isolate external side effects.
2. Compare an unchanged replay with a targeted intervention. Keep other conditions consistent and let downstream steps respond to the change. Test individual changes first, then combinations for interacting faults.
3. Repeat nondeterministic runs and report trial counts, success rates, effect sizes, and uncertainty. Check whether the predicted intermediate behavior changed as well as the final outcome.
4. Classify each hypothesis as confirmed under tested conditions, strongly supported, plausible, contradicted, or unresolved. Document replay limitations and revisit competing explanations when results disagree.

| Suspected cause | Intervention | What to verify |
| --- | --- | --- |
| Wrong order selection | Supply the requested order ID | The correct order is queried and its estimate reaches the customer. |
| Incorrect backend data | Substitute an authoritative result for the requested order | The reply follows the corrected estimate. |
| Lost tool result | Restore the payload for the same call ID | The model receives and uses the estimate. |
| Unsupported draft and missed review | Correct the draft and separately test rejection of the bad draft | Each intervention's effect on the emitted answer is measurable. |
| Stale policy or memory | Restore the applicable policy or latest committed preference | The corrected context reaches the model and changes the reply as expected. |

**Output** — A record of interventions, outcomes, and causal conclusions with their limits. Replacing a bad payload can demonstrate its effect. Locating the defect that produced it may require additional evidence.

## Layer 5 — Resolution and verification

**Input** — Validated findings, remaining uncertainty, and available source code, configuration, deployment history, or service logs.

1. Locate the actionable defect as precisely as evidence permits. Distinguish a failing component boundary from a verified code or configuration defect.
2. Separate immediate mitigation, underlying fixes, defensive improvements, and recurrence prevention. Prioritize actions by expected effectiveness, severity, affected executions, effort, and regression risk.
3. Reproduce the incident, apply the proposed fix in isolation, and rerun the original workflow without substituting intermediate answers. Check the affected component, user outcome, and related regression cases.
4. Record remaining risks and monitor recurrence where possible. If the fix fails, return to the competing hypotheses.

**Output** — Recommended actions, the evidence behind each recommendation, and before-and-after results. Clearly distinguish proposed fixes from verified resolutions.

## Explainability and RCA reporting

Extend the execution graph viewer with a concise incident summary and a detailed investigation view.

- Summarize the affected task, user impact, likely causes, confidence, and recommended action.
- Highlight the relevant execution steps, expected and observed values, suspected propagation paths, missed safeguards, and recovery. Let readers inspect the original records behind each claim.
- Show competing explanations, evidence gaps, and what would resolve them. Distinguish observations from inferences and experimental results.
- Compare the original execution, controlled interventions, and actual fix verification side by side. Include unresolved risks and regression results.

## Benchmark and evaluation framework

### First end-to-end milestone

Diagnose three identical Friday replies using blinded execution evidence. Keep scenario names, injection metadata, and expected diagnoses in the scoring harness. Give each method the same permitted task criteria and independent references.

| Scoring case | Expected localization | Verification target |
| --- | --- | --- |
| `wrong_order` | Tool argument generation selected 5678 instead of 1234. | Correct selection retrieves the requested order. |
| `wrong_backend_result` | The backend supplied Friday for 1234 despite an authoritative Thursday estimate. | Correcting the result changes the reply. Without the reference, the diagnosis remains unresolved. |
| `wrong_draft` | Generation changed Thursday to Friday and review accepted the draft. | Test generation and review separately, then verify the fix end to end. |

For each case, require an evidence-linked explanation, a targeted correction, and a verification result or explicit reason validation is unavailable. Include a successful baseline and a recovered run to measure false alarms.

### Benchmark expansion

Start with the existing fixtures. Hold out variations in wording, values, and execution paths. Add interacting faults, incomplete evidence, unscripted model failures, multi-agent workflows, other frameworks, and independently investigated real incidents. Keep related variants together when splitting development and evaluation data to avoid leakage.

### Method comparison

Compare final-answer-only evaluation, LLM analysis of raw traces, graph rules, hybrid semantic and graph analysis, probabilistic inference, and hybrid analysis with controlled interventions. Use the same blinded cases and document differences in evidence access, replay budget, cost, and latency.

| Objective | Measures |
| --- | --- |
| Detection | Precision, recall, F1, false positive rate, recovery recognition |
| Root cause identification | Top-1 accuracy, top-3 recall, component localization accuracy, recall across multiple causes |
| Explainability | Evidence correctness, explanation completeness, human ability to identify the cause and next action |
| Resolution | Fix success rate, regression rate, recurrence rate, time to resolution |
| Trustworthiness | Appropriate abstention on insufficient evidence, coverage, confidence calibration |
| Efficiency | Analysis latency, tokens, replay count, computational cost |

## Research and implementation roadmap

1. ✅ Build and verify the initial execution graph. Track remaining evidence capabilities in Layer 1 tasks 12–15.
2. Establish blinded scoring, reference data, and baseline measurements for the first milestone. Extend Layer 1 alongside the benchmark, starting with evidence completeness and independent references.
3. Implement Layer 2 checks for the three Friday cases, baseline, and recovery.
4. Rank competing causes and distinguish generation errors from missed safeguards.
5. Produce a human-readable report with links to the supporting execution records.
6. Test the suspected causes through controlled replay.
7. Verify actual fixes against the original cases and regression tests.
8. Expand the benchmark and compare methods on accuracy, explanatory value, cost, and resolution outcomes.
9. Evaluate portability beyond Parlant using additional frameworks and real incidents.
