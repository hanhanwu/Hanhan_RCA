# Agentic system root cause analysis

## Layer 1 — Execution graph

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
   | `stale_memory` | Saved email, changed it to SMS, and asked for the preference in a fresh session. | **Customer metadata read (`CustomerMetadata.get`)** returned the old email value after SMS was saved. | `retail.memory_write` shows both saves. The later `retail.memory_read` and `retail.llm.input` show email. | ❌ Incorrect email reply in the new session. |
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

## Layer 2 — Semantic failure understanding

**Input** — The Layer 1 graph and any available criteria for judging the run, such as user constraints, tool specifications, or an expected answer.

**Output** — Findings linked to the relevant graph nodes. Each finding describes the expected and observed behavior, the evidence, and whether it supports or rules out a suspected failure or leaves it unresolved.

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

## Layer 3 — Probabilistic root cause inference

**Input** — The Layer 1 graph, Layer 2 findings, and any available historical data on how often candidate causes and symptoms occur together.

**Output** — A ranked list of possible root causes for the observed outcome. Each candidate includes an estimated probability, the implicated execution steps, and evidence for and against it. The result highlights missing evidence that makes competing explanations hard to distinguish.
