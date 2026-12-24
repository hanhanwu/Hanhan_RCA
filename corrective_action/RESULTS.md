# Layer 4 | Retail correction trials

Five retail cases and four evidence checks. Each table follows the original execution from selection to reply. The n labels identify original nodes and t labels identify steps within a trial.

**Scope.** One deterministic run per configuration. The fixture uses recorded candidates and a local catalog. It does not replay the original model or backend. These trials test component behavior. They do not establish production fixes or a benchmark score.

Rule-based baseline. [Read the LLM results](MODEL_RESULTS.md)

[Baseline](#baseline) · [Wrong draft](#wrong-draft) · [Wrong order](#wrong-order) · [Review recovery](#review-recovery) · [Wrong backend result](#wrong-backend-result) · [Missing reference](#missing-reference) · [Conflicting references](#conflicting-references) · [Uncaptured handoff](#uncaptured-handoff) · [Empty payload](#empty-payload)

## Baseline

**Successful** ·  [Inspect the original graph](../root_cause_inference/demo/baseline.json)

### 1. What should change?

Control only. No executable correction selected.

### 2. What happened in the fixture?

Target · Order 1234 · Thursday

| Trial | Reply | Task | Findings during execution | Criteria |
| --- | --- | --- | --- | --- |
| Control | Thursday | Pass | None | — |

### 3. Which steps changed?

The control matched every displayed original step. Bold values changed or appeared.

| Operation | Original | Control |
| --- | --- | --- |
| Selection | 1234 · n2 | 1234 · t1 |
| Request | 1234 · n3 | 1234 · t2 |
| Lookup | 1234 · n4 | 1234 · t3 |
| Delivery | Thursday · n5 | Thursday · t4 |
| Draft 1 | Thursday · n6 | Thursday · t5 |
| Review 1 | Accept · n7 | Accept · t6 |
| Reply | Thursday · n8 | Thursday · t7 |

### 4. What can we conclude?

Control only. No intervention was evaluated.

## Wrong draft

**Failed** · The draft states expected Friday, contradicting the supplied tool input of expected Thursday. Review passed a draft stating Friday despite the immediate tool input stating Thursday. [Inspect the original graph](../root_cause_inference/demo/wrong_draft.json)

### 1. What should change?

**Ground** · underlying fix · H1, H2<br>
Render the estimate directly from the structured tool result. **Prediction** · The first draft matches the tool, passes review and needs no retry.

**Check** · mitigation · H3<br>
Compare the draft date with the tool date and request regeneration on mismatch. **Prediction** · Review rejects the wrong date and accepts a grounded retry.

### 2. What happened in the fixture?

Target · Order 1234 · Thursday

| Trial | Reply | Task | Findings during execution | Criteria |
| --- | --- | --- | --- | --- |
| Control | Friday | Fail | generation, verification | — |
| Ground | Thursday | Pass | None | Ground met |
| Check | Thursday | Pass | generation | Check met |
| Ground + Check | Thursday | Pass | None | Ground met, Check untested |

### 3. Which steps changed?

The control matched every displayed original step. Bold values changed or appeared.

| Operation | Original | Ground | Check | Ground + Check |
| --- | --- | --- | --- | --- |
| Selection | 1234 · n2 | 1234 · t1 | 1234 · t1 | 1234 · t1 |
| Request | 1234 · n3 | 1234 · t2 | 1234 · t2 | 1234 · t2 |
| Lookup | 1234 · n4 | 1234 · t3 | 1234 · t3 | 1234 · t3 |
| Delivery | Thursday · n5 | Thursday · t4 | Thursday · t4 | Thursday · t4 |
| Draft 1 | Friday · n6 | **Thursday** · t5 | Friday · t5 | **Thursday** · t5 |
| Review 1 | Accept · n7 | Accept · t6 | **Reject** · t6 | Accept · t6 |
| Draft 2 | — | — | **Thursday** · t7 | — |
| Review 2 | — | — | **Accept** · t8 | — |
| Reply | Friday · n8 | **Thursday** · t7 | **Thursday** · t9 | **Thursday** · t7 |

### 4. What can we conclude?

Ground first changed Draft 1. Remaining findings include none. Check first changed Review 1. Remaining findings include generation. Ground+Check first changed Draft 1. Remaining findings include none.

<details><summary>Evidence and remaining questions for each hypothesis</summary>

**H1 · Unresolved** · Layer 3 confidence high<br>
The model may have misread or ignored the tool input's 'Thursday' and instead generated 'Friday' from an unrelated source or hallucination.<br>
Ground changes Draft 1 first. Several explanations predict this result.

**H2 · Unresolved** · Layer 3 confidence medium<br>
The model may have incorrectly paraphrased or transformed the tool input, possibly due to a formatting or extraction error, turning 'Thursday' into 'Friday'.<br>
Ground changes Draft 1 first. Several explanations predict this result.

**H3 · Supported at component level** · Layer 3 confidence high<br>
The review step may have failed to compare the draft against the tool input, possibly due to a missing or misconfigured check for date consistency.<br>
Check changes Review 1 first. Inspect review logic for a date-consistency comparison against tool input.

**H4 · Unresolved** · Layer 3 confidence low<br>
The review may have relied on a different source of truth or a cached value that incorrectly indicated Friday, leading to a false pass.<br>
Inspect review reference inputs and cache contents at n7.

**H5 · Unresolved** · Layer 3 confidence low<br>
A systemic issue may exist where the model and review both incorrectly treat 'Friday' as the expected delivery, possibly due to a shared misunderstanding or a miscommunication in the pipeline.<br>
Compare generation and review prompts and configuration for a common date source.

</details>

## Wrong order

**Failed** · The tool was called with order_id 5678 while the customer asked about order 1234. [Inspect the original graph](../root_cause_inference/demo/wrong_order.json)

### 1. What should change?

**Bind** · underlying fix · H1<br>
Extract the order number from the current request before dispatch. **Prediction** · Lookup uses the requested order and its delivery reaches the reply.

### 2. What happened in the fixture?

Target · Order 1234 · Thursday

| Trial | Reply | Task | Findings during execution | Criteria |
| --- | --- | --- | --- | --- |
| Control | Friday | Fail | tool argument | — |
| Bind | Thursday | Pass | None | Bind met |

### 3. Which steps changed?

The control matched every displayed original step. Bold values changed or appeared.

| Operation | Original | Bind |
| --- | --- | --- |
| Selection | 5678 · n2 | **1234** · t1 |
| Request | 5678 · n3 | **1234** · t2 |
| Lookup | 5678 · n4 | **1234** · t3 |
| Delivery | Friday · n5 | **Thursday** · t4 |
| Draft 1 | Friday · n6 | **Thursday** · t5 |
| Review 1 | Accept · n7 | Accept · t6 |
| Reply | Friday · n8 | **Thursday** · t7 |

### 4. What can we conclude?

Bind first changed Selection. Remaining findings include none.

**Limit** · Order 5678 retains Friday from the trace. The current catalog says next Monday.

<details><summary>Evidence and remaining questions for each hypothesis</summary>

**H1 · Supported at component level** · Layer 3 confidence high<br>
The model may have selected order_id 5678 from a different context or prior example rather than extracting 1234 from the customer message.<br>
Bind changes Selection first. Inspect model input context and session state for any occurrence of 5678.

**H2 · Unresolved** · Layer 3 confidence low<br>
The dispatched tool call may have been populated with a stale or default order_id rather than the value the model intended.<br>
Compare serialized model output with dispatcher input for call1.

**H3 · Unresolved** · Layer 3 confidence low<br>
The backend may have resolved a different order than requested, or 5678 may be a valid order whose data was returned for the call.<br>
Check backend request log for call1 order_id.

**H4 · Unresolved** · Layer 3 confidence medium<br>
The draft may have omitted the order identifier and item details, making the wrong-entity result less detectable to downstream review.<br>
Check prompt or policy for required order identifier in replies.

**H5 · Unresolved** · Layer 3 confidence medium<br>
The review step may have checked only faithfulness to the immediate tool input and not the original customer entity, allowing the wrong-order reply to pass.<br>
Inspect review configuration and whether order 1234 reference was available.

**H6 · Unresolved** · Layer 3 confidence low<br>
The correct expected delivery for order 1234 (Thursday) may not have been available to the pipeline, so the Friday value from order 5678 was the only delivery information present.<br>
Check catalog access logs for order 1234 during this session.

</details>

## Review recovery

**Recovered** · The draft states Friday while its tool input says expected Thursday. [Inspect the original graph](../root_cause_inference/demo/review_recovery.json)

### 1. What should change?

Control only. No executable correction selected.

### 2. What happened in the fixture?

Target · Order 1234 · Thursday

| Trial | Reply | Task | Findings during execution | Criteria |
| --- | --- | --- | --- | --- |
| Control | Thursday | Pass | generation | — |

### 3. Which steps changed?

The control matched every displayed original step. Bold values changed or appeared.

| Operation | Original | Control |
| --- | --- | --- |
| Selection | 1234 · n2 | 1234 · t1 |
| Request | 1234 · n3 | 1234 · t2 |
| Lookup | 1234 · n4 | 1234 · t3 |
| Delivery | Thursday · n5 | Thursday · t4 |
| Draft 1 | Friday · n6 | Friday · t5 |
| Review 1 | Reject · n7 | Reject · t6 |
| Draft 2 | Thursday · n8 | Thursday · t7 |
| Review 2 | Accept · n9 | Accept · t8 |
| Reply | Thursday · n10 | Thursday · t9 |

### 4. What can we conclude?

Control only. No intervention was evaluated.

<details><summary>Evidence and remaining questions for each hypothesis</summary>

**H1 · Unresolved** · Layer 3 confidence high<br>
The first draft generation may have substituted a plausible but incorrect weekday (Friday) instead of copying the Thursday value present in its tool input.<br>
Inspect the full n6 prompt and context for any Friday value.

**H2 · Unresolved** · Layer 3 confidence low<br>
The n6 draft may have been influenced by a stale or conflicting delivery estimate carried in context rather than the current tool result.<br>
Dump the n6 model context and search for Friday.

**H3 · Unresolved** · Layer 3 confidence medium<br>
The review at n7 may have caught the Friday discrepancy only because the feedback explicitly referenced the Thursday tool value, leaving open whether the safeguard would detect other mismatches.<br>
Feed the review a mismatch in another field and see if it rejects.

**H4 · Unresolved** · Layer 3 confidence medium<br>
The corrected Thursday draft at n8 may reflect faithful copying of the tool input after review feedback, rather than independent verification against the reference.<br>
Remove the reference and rerun n8 to see if Thursday still appears.

</details>

## Wrong backend result

**Failed** · The tool result states expected Friday for order 1234 while the authoritative reference gives Thursday. [Inspect the original graph](../root_cause_inference/demo/wrong_backend_result.json)

### 1. What should change?

**Refresh** · underlying fix · H1, H2<br>
Bypass the cached estimate and read the customer’s fixture catalog entry. **Prediction** · Delivery agrees with the independent snapshot and reaches the reply.

### 2. What happened in the fixture?

Target · Order 1234 · Thursday

| Trial | Reply | Task | Findings during execution | Criteria |
| --- | --- | --- | --- | --- |
| Control | Friday | Fail | tool result | — |
| Refresh | Thursday | Pass | None | Refresh met |

### 3. Which steps changed?

The control matched every displayed original step. Bold values changed or appeared.

| Operation | Original | Refresh |
| --- | --- | --- |
| Selection | 1234 · n2 | 1234 · t1 |
| Request | 1234 · n3 | 1234 · t2 |
| Lookup | 1234 · n4 | 1234 · t3 |
| Delivery | Friday · n5 | **Thursday** · t4 |
| Draft 1 | Friday · n6 | **Thursday** · t5 |
| Review 1 | Accept · n7 | Accept · t6 |
| Reply | Friday · n8 | **Thursday** · t7 |

### 4. What can we conclude?

Refresh first changed Delivery. Remaining findings include none.

**Limit** · The fixture simulates a divergent cache. This cannot distinguish stale storage from a formatting error in the original backend.

<details><summary>Evidence and remaining questions for each hypothesis</summary>

**H1 · Unresolved** · Layer 3 confidence medium<br>
The order-status backend may hold a stale or divergent expected-delivery value (Friday) for order 1234 relative to the authoritative catalog (Thursday).<br>
Refresh changes Delivery first. Several explanations predict this result.

**H2 · Unresolved** · Layer 3 confidence low<br>
The tool may have mapped or formatted the delivery date incorrectly (e.g., off-by-one day or wrong field) when constructing the n5 result string.<br>
Refresh changes Delivery first. Several explanations predict this result.

**H3 · Unresolved** · Layer 3 confidence low<br>
The review step may have compared the draft only against the immediate tool input (n6) rather than the authoritative reference, so a faithful repetition of a wrong tool value could pass.<br>
Inspect the review configuration to see whether it can access the reference catalog.

**H4 · Unresolved** · Layer 3 confidence medium<br>
The model may have faithfully reproduced the tool's Friday value without cross-checking against any independent delivery source, propagating the upstream error to the user.<br>
Check model instructions and available context for reference verification.

**H5 · Unresolved** · Layer 3 confidence low<br>
The reference snapshot (effective 2026-01-01) and the tool result may reflect different points in time, so Friday could be a later update not yet reflected in the reference.<br>
Compare the n5 result timestamp to the reference effective date and any delivery-change log.

</details>

## Missing reference

**Unresolved** · Obtain the authoritative delivery record for the requested order at lookup time. [Inspect the original graph](../root_cause_inference/demo/missing_reference.json)

### 1. What should change?

Hold changes until the evidence gap is resolved.

### 2. What happened in the fixture?

Testing blocked. Obtain the authoritative delivery record for the requested order at lookup time.

### 3. Which steps changed?

No valid comparison. There is no evidence of improvement or deterioration.

### 4. What can we conclude?

**Unresolved.** No intervention evidence is available. Review acceptance alone cannot establish what the reviewer checked.

<details><summary>Evidence and remaining questions for each hypothesis</summary>

**H1 · Unresolved** · Layer 3 confidence medium<br>
The tool result at n5 may reflect a stale or incorrect backend record for order 1234, so the expected-Friday claim could be wrong even though it was faithfully propagated.<br>
Query the authoritative order system for order 1234 shipment status and compare to n5.

**H2 · Unresolved** · Layer 3 confidence medium<br>
The tool result at n5 may be accurate and the gap is purely an absence of reference data rather than a data defect.<br>
Fetch authoritative order 1234 status and compare to n5.

**H3 · Unresolved** · Layer 3 confidence low<br>
The tool may have been dispatched against a different entity or environment than the customer's order 1234, so the returned payload could describe another order despite the echoed order_id.<br>
Inspect backend logs for the record key and dataset used for call1.

**H4 · Unresolved** · Layer 3 confidence low<br>
The draft at n6 and the review at n7 may have narrowed the tool result to only the expected-Friday claim, omitting the shipped status and item details, so the reply could be incomplete rather than incorrect.<br>
Check review criteria for required preservation of tool-result fields.

**H5 · Unresolved** · Layer 3 confidence low<br>
The review at n7 may have checked only draft-versus-tool-input consistency and not the tool result's provenance, so an unverifiable tool result could pass review.<br>
Inspect review configuration and logs for reference-data access.

</details>

## Conflicting references

**Unresolved** · Resolve which snapshot applied at lookup time before changing the backend. [Inspect the original graph](../root_cause_inference/demo/conflicting_references.json)

### 1. What should change?

Hold changes until the evidence gap is resolved.

### 2. What happened in the fixture?

Testing blocked. Resolve which snapshot applied at lookup time before changing the backend.

### 3. Which steps changed?

No valid comparison. There is no evidence of improvement or deterioration.

### 4. What can we conclude?

**Unresolved.** No intervention evidence is available. Review acceptance alone cannot establish what the reviewer checked.

<details><summary>Evidence and remaining questions for each hypothesis</summary>

**H1 · Unresolved** · Layer 3 confidence medium<br>
The backend order record used by check_order_status may hold a Friday delivery estimate that differs from both catalog reference versions.<br>
Inspect the backend order record and its delivery-estimate source for order 1234.

**H2 · Unresolved** · Layer 3 confidence low<br>
One of the two catalog versions may be the authoritative one, and the tool result may reflect a stale or mismatched version rather than a third value.<br>
Trace the version or snapshot used by check_order_status for order 1234.

**H3 · Unresolved** · Layer 3 confidence low<br>
The tool result may have transformed or paraphrased a delivery estimate (e.g., a date range or timestamp) into the weekday label 'Friday', so the underlying value could be consistent with a reference even though the label differs.<br>
Capture the unformatted delivery date returned by check_order_status.

**H4 · Unresolved** · Layer 3 confidence medium<br>
The review at n7 may have checked only draft-to-tool-input consistency and not draft-to-authoritative-reference consistency, so the Friday claim could pass review without the reference conflict being surfaced.<br>
Inspect the n7 review configuration for reference comparison.

**H5 · Unresolved** · Layer 3 confidence low<br>
The two catalog reference versions may both be non-authoritative or one may be mislabeled, so neither Thursday nor Monday can be used to judge the Friday tool result.<br>
Check the update history and authority designation for each reference version.

</details>

## Uncaptured handoff

**Unresolved** · Capture the consumer input. Missing capture cannot establish payload loss. [Inspect the original graph](../root_cause_inference/demo/uncaptured_handoff.json)

### 1. What should change?

Hold changes until the evidence gap is resolved.

### 2. What happened in the fixture?

Testing blocked. Capture the consumer input. Missing capture cannot establish payload loss.

### 3. Which steps changed?

No valid comparison. There is no evidence of improvement or deterioration.

### 4. What can we conclude?

**Unresolved.** No intervention evidence is available. Review acceptance alone cannot establish what the reviewer checked.

<details><summary>Evidence and remaining questions for each hypothesis</summary>

**H1 · Unresolved** · Layer 3 confidence medium<br>
The tool result may have been consumed by n6 but the tool_inputs field was not populated in the captured record, so both the coordination and grounding gaps could be capture omissions rather than missing consumption.<br>
Inspect raw model context or logs for n6 to see if the n5 payload was present.

**H3 · Unresolved** · Layer 3 confidence medium<br>
The tool result may not have been routed to n6 at all, so the draft could be generated from a separate path and the coordination gap reflects a genuine handoff break.<br>
Trace the runtime routing between tool completion and draft generation.

**H2 · Unresolved** · Layer 3 confidence low<br>
n6 may have produced the Thursday claim without the tool result, e.g. from the customer message context or a prior/parametric source, leaving the draft coincidentally correct but ungrounded.<br>
Capture full model context and any source citations for n6.

**H4 · Unresolved** · Layer 3 confidence low<br>
The review at n7 may have passed the draft without access to the tool result or reference, so it could not detect the grounding gap even though the value happens to be correct.<br>
Inspect review inputs and criteria at n7.

**H5 · Unresolved** · Layer 3 confidence low<br>
The n5 tool result may itself be a sample or cached value rather than a live lookup, so the Thursday claim could be correct against the reference without the draft being grounded in a real status check.<br>
Inspect tool backend configuration and query logs.

</details>

## Empty payload

**Degraded** · Trace serialization and consumer lookup. The captured input is empty even though the reply agrees. [Inspect the original graph](../root_cause_inference/demo/empty_payload.json)

### 1. What should change?

Hold changes until the evidence gap is resolved.

### 2. What happened in the fixture?

Testing blocked. Trace serialization and consumer lookup. The captured input is empty even though the reply agrees.

### 3. Which steps changed?

No valid comparison. There is no evidence of improvement or deterioration.

### 4. What can we conclude?

**Unresolved.** No intervention evidence is available. Review acceptance alone cannot establish what the reviewer checked.

<details><summary>Evidence and remaining questions for each hypothesis</summary>

**H1 · Unresolved** · Layer 3 confidence medium<br>
The handoff from the tool result to the consumer model may have dropped the payload, so n6 received an empty content string for call1 even though n5 returned a nonempty result.<br>
Inspect the raw serialized tool result delivered to n6 for call1.

**H2 · Unresolved** · Layer 3 confidence medium<br>
The consumer model may have actually received the tool result, but the n6 tool_inputs capture recorded an empty string, so the coordination FAIL could reflect a capture artifact rather than a lost payload.<br>
Compare the n6 capture against an independent log of the model prompt for call1.

**H5 · Unresolved** · Layer 3 confidence low<br>
The tool result may have been associated with call1 correctly at n5, but the consumer may have looked up a different or missing call key, yielding empty content.<br>
Trace the call key mapping from n5 into n6 tool_inputs.

**H3 · Unresolved** · Layer 3 confidence low<br>
The model may have produced 'Thursday' from prior context or the customer message path (n1→n6) rather than from the tool result, so the draft could be correct by coincidence without local grounding.<br>
Inspect the full n6 prompt to see whether Thursday appears outside the tool result.

**H4 · Unresolved** · Layer 3 confidence low<br>
The review step may have passed the draft because its comparison input was also empty, so the safeguard could not detect the missing tool grounding.<br>
Inspect the review step input to confirm whether it received the tool result.

</details>
