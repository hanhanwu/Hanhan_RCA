# Layer 4 | Retail correction trials

Five retail cases and four evidence checks. Each table follows the original execution from selection to reply. The n labels identify original nodes and t labels identify steps within a trial.

**Scope.** One deterministic run per configuration. The fixture uses recorded candidates and a local catalog. It does not replay the original model or backend. These trials test component behavior. They do not establish production fixes or a benchmark score.

LLM proposals and interpretations. Python executed the operations and evaluated the fixed fixture criteria. [Compare methods](COMPARISON.md)

[Baseline](#baseline) · [Wrong draft](#wrong-draft) · [Wrong order](#wrong-order) · [Review recovery](#review-recovery) · [Wrong backend result](#wrong-backend-result) · [Missing reference](#missing-reference) · [Conflicting references](#conflicting-references) · [Uncaptured handoff](#uncaptured-handoff) · [Empty payload](#empty-payload)

## Baseline

**Successful** · No intervention is warranted: the workflow is successful, no findings or blocked evidence exist, and the reply is consistent with the tool result and reference. The draft omits the item and price but that is a stylistic choice, not a defect. [Inspect the original graph](../root_cause_inference/demo/baseline.json)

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

The single control trial (4981b4cb/control) succeeded: the lookup returned order 1234 as shipped with expected delivery Thursday, and the reply matched both the tool result and the reference. No interventions, findings, or removals exist, so no mechanism can be isolated or contradicted.

**Next check** · Run an isolated intervention that alters the Lookup step (e.g., Refresh bypassing the cache) and confirm the reply tracks the changed tool result, to test whether the reply is grounded in the lookup rather than coincidentally matching.

## Wrong draft

**Failed** · The earliest divergence is at n6, where the draft contradicts its own captured tool input (Thursday vs Friday); the review at n7 is a downstream safeguard failure. Propose an underlying repair at n6 (grounding the date in the structured tool result) and a defensive safeguard at n7 (date-consistency check). h2, h4, h5 remain unresolved and are not acted on directly. [Inspect the original graph](../root_cause_inference/demo/wrong_draft.json)

### 1. What should change?

**Ground** · underlying fix · H1, H2<br>
Render the expected-delivery date in the n6 draft directly from the structured tool result field (n5 result) rather than letting the model paraphrase or substitute the day. **Prediction** · Intermediate: n6 draft date is copied verbatim from n5 (Thursday). Final: n8 emits a message stating Thursday, matching the reference order/1234/expected_delivery.

The first divergence is at n6: the draft says Friday while the captured tool_inputs and n5 tool result both say Thursday. Grounding the date in the structured tool output removes the model's opportunity to substitute or misparse the day, addressing both h1 (substitution/hallucination) and h2 (misparse) at their origin. Evidence · n6, n5. Replay n6 with the same n5 tool result and confirm the draft contains Thursday; then run the full pipeline and compare n8 output against the reference value Thursday. Also vary date formatting in the tool result to confirm the draft tracks it.

**Check** · defensive improvement · H3<br>
Add a date-consistency check in the n7 review that compares the draft's stated delivery date against the n5 tool result and fails the review (with feedback) on mismatch. **Prediction** · Intermediate: n7 rejects the Friday draft and returns feedback citing Thursday. Final: the wrong draft is not emitted at n8; either a corrected draft is produced or the pipeline halts for regeneration.

n7 passed a draft contradicting the immediate tool input with feedback null, indicating the review lacks a date-consistency comparison. This is a safeguard failure downstream of the n6 origin, so it is a defensive improvement rather than the underlying repair. Evidence · n7, n6, n5. Inject a draft with a mismatched day at n7 and confirm passed=false with feedback naming the mismatch; inject a matching Thursday draft and confirm passed=true. Confirm the check reads the n5 tool result, not a cached value.

Ground (n6) and Check (n7) are complementary: Ground removes the origin of the wrong date, while Check provides a safeguard that catches any residual or future divergence before emission at n8. Neither alone is sufficient—Ground fixes the observed failure but not the missing safeguard, and Check alone would only catch the error after it is generated. h2, h4, and h5 are not directly acted on: h2 is subsumed by Ground, and h4/h5 lack observed evidence (no stale Friday source or shared configuration is captured), so they remain unresolved pending the next tests.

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

The fixture shows the first divergence at n6, where the draft says Friday despite the n5 tool result and captured tool input saying Thursday; the n7 review then passed that wrong draft. Ground alone (667311de/Ground) and Check alone (667311de/Check) each produced a correct Thursday reply, but the combined trial (667311de/Ground+Check) never exercised Check because Ground already fixed the draft, so the two mechanisms remain indistinguishable and neither is proven in production.

**Next check** · Run a trial that forces a mismatched draft past Ground (e.g., inject a Friday draft at n6) with Check enabled, to confirm Check independently rejects and regenerates rather than being masked by Ground.

<details><summary>Evidence and remaining questions for each hypothesis</summary>

**H1 · Supported at component level** · Layer 3 confidence high<br>
The model may have misread or ignored the tool input's 'Thursday' and instead generated 'Friday' from an unrelated source or hallucination.<br>
The n6 draft contradicts its own captured tool input (Friday vs Thursday), consistent with substitution/hallucination. Ground (667311de/Ground) changed the first divergence at Draft 1 to Thursday and yielded a correct reply, but it is indistinguishable from the h2 misparse mechanism, so this is component-level only.

**Tested** · Draft says Friday while its own captured tool input says Thursday, so grounding the draft directly from the tool result tests this. (n5, n6, 667311de/Ground)

**H2 · Unresolved** · Layer 3 confidence medium<br>
The model may have incorrectly paraphrased or transformed the tool input, possibly due to a formatting or extraction error, turning 'Thursday' into 'Friday'.<br>
A formatting/misparse mechanism is not separable from h1: the same Ground intervention (667311de/Ground) fixes both, and no trial varies date formatting to distinguish them. No isolated evidence confirms or refutes misparse.

**Tested** · Grounding renders the date straight from the tool result, removing any paraphrase step that could turn Thursday into Friday. (n5, n6, 667311de/Ground)

**H3 · Supported at component level** · Layer 3 confidence high<br>
The review step may have failed to compare the draft against the tool input, possibly due to a missing or misconfigured check for date consistency.<br>
The n7 review passed a Friday draft with null feedback, consistent with a missing date-consistency check. Check (667311de/Check) rejected the Friday draft and regenerated a Thursday reply, an isolated valid intervention at the review step. In 667311de/Ground+Check, Check was untested because Ground already produced Thursday, so the safeguard's independent effect is unconfirmed.

**Tested** · A check that compares the draft date with the tool date would catch the Friday mismatch before sending. (n6, n7, 667311de/Check)

**H4 · Unresolved** · Layer 3 confidence low<br>
The review may have relied on a different source of truth or a cached value that incorrectly indicated Friday, leading to a false pass.<br>
No stale Friday source or cached value at n7 is captured; the Thursday tool result is the only observed reference. Absence of evidence is not counterevidence, so this remains unresolved.

**Missing evidence** · No record shows which sources or cached values the review used, so a stale Friday source cannot be confirmed or ruled out. (n7)

**Next investigation** · Capture the exact inputs the review step reads so you can see whether any Friday value was available to it.

**H5 · Unresolved** · Layer 3 confidence low<br>
A systemic issue may exist where the model and review both incorrectly treat 'Friday' as the expected delivery, possibly due to a shared misunderstanding or a miscommunication in the pipeline.<br>
No shared prompt or configuration linking generation and review to a common Friday source is captured. The observed pattern is explainable by separate n6 and n7 failures with fewer assumptions, but this is not explicit counterevidence.

**Missing evidence** · No record shows the prompts or shared configuration linking the draft and review steps, so a common Friday source is unverified. (n6, n7)

**Next investigation** · Capture both steps' prompts and settings and compare them for any shared date source.

</details>

## Wrong order

**Failed** · The wrong order_id 5678 first appears at n2, upstream of dispatch, so the primary repair is to bind the order identifier from the customer request before the model emits the tool call. Downstream omissions (n6) and the review pass (n7) are propagation/safeguard gaps that should be hardened separately. h2 and h3 are weakened by n2 already carrying 5678; h6 is unresolved and does not justify an intervention on its own. [Inspect the original graph](../root_cause_inference/demo/wrong_order.json)

### 1. What should change?

**Bind** · underlying fix · H1<br>
Extract the order_id from the current customer message (n1) and bind it into the model request context so the tool call at n2 uses the customer-stated order 1234 rather than 5678. **Prediction** · Intermediate: n2 requests check_order_status with order_id 1234. Final: n5 returns order 1234's record and the reply reflects order 1234's expected delivery (Thursday).

The earliest captured wrong value is at n2, before dispatch; binding the entity from the source message addresses the origin rather than a downstream symptom. Evidence · n1, n2. Replay the session and confirm n2/n3/n4 carry order_id 1234 and n5 resolves order 1234; compare against reference order/1234/expected_delivery.

**Untested proposal** · Add a review check that compares the draft's referenced order identifier against the order_id in the original customer message (n1), not only against the immediate tool output. Inject a draft referencing 5678 while n1 says 1234 and confirm review fails; confirm a correct 1234 draft still passes. **Limit** · The fixture checks draft against tool date only. Those dates already agree.

**Untested proposal** · Render the reply directly from the structured tool result, including the order identifier and item, so the emitted message is traceable to the resolved entity. Confirm emitted message contains the order_id and item from the tool result and matches the bound entity. **Limit** · The fixture copies only the delivery date. It already matches the lookup.

**Untested proposal** · Instrument the model-output-to-dispatcher handoff to log the serialized model tool call and the dispatcher-received arguments, then compare them. Replay and diff the two captured values; confirm equality after the Bind fix. **Limit** · Outside fixture capabilities.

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

The wrong order_id 5678 first appears at n2, before dispatch, and the Bind trial (90445cde/Bind) is the only isolated valid intervention that changes the targeted step, flipping the whole chain to order 1234 and Thursday; the control (90445cde/control) reproduces the Friday/5678 failure. The fixture does not prove the real mechanism, and h2 (dispatch substitution), h3 (backend substitution), h4 (draft omission), h5 (review scope), and h6 (reference availability) remain unresolved because no isolated valid intervention or explicit counterevidence targets them.

**Limit** · Order 5678 retains Friday from the trace. The current catalog says next Monday.

**Next check** · Replay with the Other instrumentation to diff the serialized model tool call against dispatcher-received arguments for call1, confirming h2 is excluded and the Bind fix holds at the handoff.

<details><summary>Evidence and remaining questions for each hypothesis</summary>

**H1 · Supported at component level** · Layer 3 confidence high<br>
The model may have selected order_id 5678 from a different context or prior example rather than extracting 1234 from the customer message.<br>
The Bind trial (90445cde/Bind) is an isolated valid intervention on the targeted step and changes n2 from 5678 to 1234, cascading to n3/n4/n5 and the reply (Thursday); the control (90445cde/control) shows the failure without it. This supports model-origin entity selection at component level only, not production.

**Tested** · Wrong order 5678 appears at n2 before dispatch, so binding the request order number tests extraction. (n1, n2, n3, n4, 90445cde/Bind)

**H2 · Unresolved** · Layer 3 confidence low<br>
The dispatched tool call may have been populated with a stale or default order_id rather than the value the model intended.<br>
No isolated valid intervention targets the model-output-to-dispatcher handoff; the Other instrumentation was proposed but not run, and n2 already carrying 5678 weakens but does not contradict dispatch substitution.

**Missing evidence** · No separate capture of model-emitted value versus dispatcher-received value to show substitution. (n2, n3, n4)

**Next investigation** · Compare the model's serialized tool call with what the dispatcher received for call1.

**H3 · Unresolved** · Layer 3 confidence low<br>
The backend may have resolved a different order than requested, or 5678 may be a valid order whose data was returned for the call.<br>
No isolated valid intervention targets backend resolution; n5 coherently serves the requested 5678, which argues against substitution but is not explicit counterevidence.

**Missing evidence** · No backend log of received order number and resolution path to confirm faithful lookup. (n4, n5)

**Next investigation** · Check the backend request log for call1 to see which order number it received and resolved.

**H4 · Unresolved** · Layer 3 confidence medium<br>
The draft may have omitted the order identifier and item details, making the wrong-entity result less detectable to downstream review.<br>
No isolated valid intervention applies Ground; the draft omission at n6 is observed but no trial tests whether grounding alone changes the outcome.

**Missing evidence** · No record of reply rules requiring order number or item details in drafts. (n5, n6)

**Next investigation** · Check the reply policy for whether drafts must include the order number and item.

**H5 · Unresolved** · Layer 3 confidence medium<br>
The review step may have checked only faithfulness to the immediate tool input and not the original customer entity, allowing the wrong-order reply to pass.<br>
No isolated valid intervention applies Check; the review pass at n7 is observed but no trial tests whether an entity-consistency check catches the mismatch.

**Missing evidence** · No record of review criteria or whether order 1234 was available to the reviewer. (n6, n7)

**Next investigation** · Inspect review settings to see if the draft is compared against the customer's order 1234.

**H6 · Unresolved** · Layer 3 confidence low<br>
The correct expected delivery for order 1234 (Thursday) may not have been available to the pipeline, so the Friday value from order 5678 was the only delivery information present.<br>
No trial or record shows whether order 1234 reference data was queried or available to the pipeline; the reference fixture lists Thursday but no access evidence exists.

**Missing evidence** · No record shows whether order 1234 delivery data was queried or available this session. (n1, n6)

**Next investigation** · Check catalog access logs for any lookup of order 1234 during this session.

</details>

## Review recovery

**Recovered** · The earliest divergence is at n6, where the tool result and reference both say Thursday but the draft emits Friday. The origin hypothesis h1 is high-confidence and directly actionable; h2 lacks any captured Friday source, and h3/h4 concern recovery safeguards rather than the underlying defect. I propose a grounding repair at n6 (render the date from the structured tool result) as the underlying fix, plus a Check safeguard at n7 to catch future mismatches. No combination is needed since Ground alone addresses the origin and Check is an independent defensive layer. [Inspect the original graph](../root_cause_inference/demo/review_recovery.json)

### 1. What should change?

**Ground** · underlying fix · H1<br>
At n6, render the expected-delivery weekday directly from the structured tool result (n5) rather than letting the model restate it in free text. **Prediction** · Intermediate: n6 draft contains the tool-result weekday verbatim. Final: n7 review passes on first attempt and n10 emits the Thursday estimate without a retry.

h1 is the ranked origin: input Thursday becomes draft Friday inside n6 with no captured Friday source anywhere. Grounding the value in the tool result removes the substitution opportunity at the divergence point. Evidence · n6. Replay n1-n10 with the grounded n6; confirm n6 draft equals the n5 weekday, n7 passes, and no Friday appears in any draft. Also run a case where the tool result differs from the reference to confirm the tool result wins.

**Check** · defensive improvement · H3<br>
Extend the n7 review to programmatically compare every date/field in the draft against the structured tool result and reject on any mismatch, not only when feedback cites the value. **Prediction** · Intermediate: n7 rejects any draft whose date differs from the tool result. Final: mismatches in other fields are also caught before emission at n10.

h3 notes the n7 rejection may have depended on feedback explicitly citing Thursday; the safeguard's breadth is unverified. A deterministic field comparison makes the recovery layer independent of feedback phrasing. Evidence · n7. Feed n7 drafts with mismatches in the date and in another field (e.g., item name or price) and confirm each is rejected with a specific feedback message.

No combination is required: Ground at n6 removes the origin defect, and Check at n7 is an independent safeguard that would catch residual or future mismatches. They are complementary but not dependent, so each can be validated separately.

### 2. What happened in the fixture?

Target · Order 1234 · Thursday

| Trial | Reply | Task | Findings during execution | Criteria |
| --- | --- | --- | --- | --- |
| Control | Thursday | Pass | generation | — |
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
| Review 1 | Reject · n7 | **Accept** · t6 | Reject · t6 | **Accept** · t6 |
| Draft 2 | Thursday · n8 | — | Thursday · t7 | — |
| Review 2 | Accept · n9 | — | Accept · t8 | — |
| Reply | Thursday · n10 | Thursday · t7 | Thursday · t9 | Thursday · t7 |

### 4. What can we conclude?

The fixture shows the Friday error originates at n6, where the draft diverges from the Thursday tool result; the Ground intervention at n6 (trial ad341719/Ground) eliminated the finding and produced a first-pass review, while Check alone (ad341719/Check) only mitigated via retry. Removal trials (ad341719/Ground+Check) show success without either component, so the combination is not proven necessary and the Check safeguard's breadth remains untested.

An intervention that reproduces the control provides no evidence of additional benefit.

**Next check** · Run the Check-only path against a mismatch in a non-date field (e.g., item name or price) to confirm the n7 review rejects it, since the fixture only exercised the date mismatch.

<details><summary>Evidence and remaining questions for each hypothesis</summary>

**H1 · Supported at component level** · Layer 3 confidence high<br>
The first draft generation may have substituted a plausible but incorrect weekday (Friday) instead of copying the Thursday value present in its tool input.<br>
The isolated Ground intervention at n6 (ad341719/Ground) changed the targeted generation step: Draft 1 became Thursday, Review 1 accepted, and the generation finding was eliminated, matching the prediction that grounding removes the substitution. This is fixture-level evidence only, not production verification.

**Tested** · Draft says Friday though its tool input says Thursday; grounding tests copying the tool value. (n5, n6, ad341719/Ground)

**H2 · Unresolved** · Layer 3 confidence low<br>
The n6 draft may have been influenced by a stale or conflicting delivery estimate carried in context rather than the current tool result.<br>
No captured node contains a Friday source, and the fixture does not expose the n6 model context, so a stale/conflicting estimate cannot be confirmed or ruled out. The Ground trial removes the symptom but does not distinguish h1 from h2's mechanism.

**Missing evidence** · No captured record shows any Friday estimate reaching the draft step. (n6)

**Next investigation** · Capture the full context sent to the draft step and search it for Friday.

**H3 · Unresolved** · Layer 3 confidence medium<br>
The review at n7 may have caught the Friday discrepancy only because the feedback explicitly referenced the Thursday tool value, leaving open whether the safeguard would detect other mismatches.<br>
Check alone (ad341719/Check) still produced the Friday draft and relied on review rejection plus retry, so it demonstrates mitigation, not prevention, and the review's field breadth was never exercised beyond the date. No isolated trial tested rejection of a non-date mismatch, so the safeguard's scope remains unverified.

**Tested** · Review caught this mismatch; a check step tests whether it catches other field mismatches. (n7, n9, ad341719/Check)

**H4 · Unresolved** · Layer 3 confidence medium<br>
The corrected Thursday draft at n8 may reflect faithful copying of the tool input after review feedback, rather than independent verification against the reference.<br>
The n8 correction matches both the tool result and the reference, and no trial removed the reference to isolate whether n8 copied the tool input or independently verified. The fixture does not distinguish these mechanisms.

**Unsupported by environment** · This simulation cannot remove the reference or rerun the draft step independently. (n8)

**Next investigation** · Compare the corrected draft against the tool result and catalog date for agreement.

</details>

## Wrong backend result

**Failed** · The captured divergence is at n5: the tool result reports Friday while the authoritative reference gives Thursday. The tool call arguments at n4 are correct, so the earliest suspect is the backend data or the tool's mapping of it (h1, h2). The review at n7 passed a draft that conflicts with the reference, indicating a safeguard gap (h3). h4 is propagation, not an origin. h5 is unresolved due to missing timestamps. Proposals target the origin first, then the safeguard, with a verification step to distinguish h1 from h2 before committing to a repair. [Inspect the original graph](../root_cause_inference/demo/wrong_backend_result.json)

### 1. What should change?

**Refresh** · underlying fix · H1<br>
Bypass any cached order-status entry and re-read order 1234's expected-delivery value from the authoritative order catalog at lookup time. **Prediction** · The n5 result will report Thursday, matching the reference, and the draft at n6 will carry Thursday.

If h1 holds, the backend holds a stale or divergent Friday value; refreshing from the authoritative source removes the stale value at its origin rather than masking it downstream. Evidence · n4, n5. Re-run the lookup for order 1234 and confirm n5 equals the reference Thursday; also confirm no other orders regress by sampling a few catalog entries.

**Untested proposal** · Capture and compare the raw backend payload for order 1234 against the formatted n5 result string before the result is passed to the model. Run the order 1234 lookup with payload logging enabled and confirm the raw value matches or differs from the n5 string; repeat for a control order with a known-correct date. **Limit** · The fixture checks draft against tool date only. Those dates already agree.

**Untested proposal** · Extend the review step to compare the draft's delivery date against the authoritative reference for the order, not only against the immediate tool input, and fail the review on mismatch. Replay the n6 draft through the review with reference access enabled and confirm it fails; then replay a draft matching the reference and confirm it passes. **Limit** · The fixture checks draft against tool date only. Those dates already agree.

**Untested proposal** · Add a timestamp to the tool result and a delivery-change log entry for order 1234, then compare the result timestamp to the reference effective date. Inspect the new timestamp and change log for order 1234; if a later change is found, update the reference rather than the tool. **Limit** · Outside fixture capabilities.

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

The only isolated valid intervention is the Refresh trial (e7bdbf11/Refresh), which changed the Delivery step from Friday to Thursday and made the run succeed, supporting h1 at component level; h2, h3, h4, and h5 remain unresolved because no isolated intervention targeted them. The fixture models a cache and reviewer and does not prove the real mechanism or production behavior.

**Limit** · The fixture simulates a divergent cache. This cannot distinguish stale storage from a formatting error in the original backend.

**Next check** · Run the raw-payload comparison for order 1234 (backend record vs. formatted n5 string) to distinguish h1 from h2 before committing to a repair.

<details><summary>Evidence and remaining questions for each hypothesis</summary>

**H1 · Supported at component level** · Layer 3 confidence medium<br>
The order-status backend may hold a stale or divergent expected-delivery value (Friday) for order 1234 relative to the authoritative catalog (Thursday).<br>
The isolated Refresh intervention (e7bdbf11/Refresh) bypassed the cached estimate, changed Delivery from Friday to Thursday, and produced a successful run, consistent with a stale/divergent backend value as the origin. This is fixture-level evidence only, not production verification.

**Tested** · Refresh rereads the catalog entry for order 1234, directly testing whether the backend value differs. (n4, n5, e7bdbf11/Refresh)

**H2 · Unresolved** · Layer 3 confidence low<br>
The tool may have mapped or formatted the delivery date incorrectly (e.g., off-by-one day or wrong field) when constructing the n5 result string.<br>
No isolated intervention targeted tool formatting/mapping; the Refresh trial changes the backend read, not the formatting step, so it cannot distinguish h2 from h1.

**Unsupported by environment** · Simulation cannot vary internal formatting or expose a raw payload before the result string. (n4, n5)

**Next investigation** · Ask engineering to log the raw backend response for order 1234 before formatting.

**H3 · Unresolved** · Layer 3 confidence low<br>
The review step may have compared the draft only against the immediate tool input (n6) rather than the authoritative reference, so a faithful repetition of a wrong tool value could pass.<br>
No isolated intervention modified the review step; the control and Refresh trials both show Review 1 accepting, but neither isolates the review's comparison basis.

**Unsupported by environment** · Simulation cannot change reviewer sources or configuration, so the review basis cannot be varied. (n7)

**Next investigation** · Ask engineering what reference data the review step can read when checking delivery dates.

**H4 · Unresolved** · Layer 3 confidence medium<br>
The model may have faithfully reproduced the tool's Friday value without cross-checking against any independent delivery source, propagating the upstream error to the user.<br>
No isolated intervention targeted model propagation; the draft faithfully repeats the tool value in both trials, but this is expected behavior and does not isolate the mechanism.

**Unsupported by environment** · Simulation cannot independently vary model context or instructions given to the model. (n2, n6)

**Next investigation** · Ask engineering whether the model receives any independent delivery source besides the tool result.

**H5 · Unresolved** · Layer 3 confidence low<br>
The reference snapshot (effective 2026-01-01) and the tool result may reflect different points in time, so Friday could be a later update not yet reflected in the reference.<br>
No timestamp instrumentation exists in the records; the Refresh trial does not test whether Friday was a legitimate later update.

**Missing evidence** · No timestamp on the tool result, so we cannot tell if Friday is a later update. (n5)

**Next investigation** · Check the tool result timestamp and any delivery-change log for order 1234.

</details>

## Missing reference

**Unresolved** · Obtain the authoritative delivery record for the requested order at lookup time. [Inspect the original graph](../root_cause_inference/demo/missing_reference.json)

### 1. What should change?

**Untested proposal** · Extend the review step to flag drafts whose supporting tool result has no authoritative reference (reference status unavailable / empty references) and require the draft to state the status is unconfirmed rather than asserting the date. Replay the workflow with reference status unavailable; confirm n7 flags the draft and n8 output contains an explicit unconfirmed qualifier. Confirm that when a reference is present and matches, review passes normally. **Limit** · Obtain the authoritative delivery record for the requested order at lookup time.

**Untested proposal** · Introduce a provenance/freshness check on tool results: when no authoritative reference is available, attach a 'reference unavailable' marker to the tool result and record a retrieval timestamp, without altering the payload. Confirm the marker and timestamp appear on n5 and propagate to n6/n7. When the authoritative record is later obtained, verify reconciliation correctly classifies the claim as confirmed or corrected. **Limit** · Obtain the authoritative delivery record for the requested order at lookup time.

### 2. What happened in the fixture?

Testing blocked. Obtain the authoritative delivery record for the requested order at lookup time.

### 3. Which steps changed?

No valid comparison. There is no evidence of improvement or deterioration.

### 4. What can we conclude?

**Unresolved.** No intervention evidence is available. Review acceptance alone cannot establish what the reviewer checked.

<details><summary>Evidence and remaining questions for each hypothesis</summary>

**H1 · Unresolved** · Layer 3 confidence medium<br>
The tool result at n5 may reflect a stale or incorrect backend record for order 1234, so the expected-Friday claim could be wrong even though it was faithfully propagated.<br>
The n5 result carries the Friday claim with no authoritative reference to confirm or refute it; a stale/incorrect backend is plausible but no isolated intervention or counterevidence distinguishes it from h2.

**Missing evidence** · No authoritative order 1234 record exists to confirm or refute the Friday claim. (n5, n4)

**Next investigation** · Pull the warehouse shipment record for order 1234 and compare its date to Friday.

**H2 · Unresolved** · Layer 3 confidence medium<br>
The tool result at n5 may be accurate and the gap is purely an absence of reference data rather than a data defect.<br>
The n5 payload is internally coherent and echoes order 1234, but coherence does not establish accuracy; without an authoritative reference the benign-gap explanation cannot be separated from h1.

**Missing evidence** · Cannot confirm the tool result is accurate without an authoritative reference for order 1234. (n5, n7)

**Next investigation** · Check the carrier tracking page for order 1234 to see if Friday matches.

**H3 · Unresolved** · Layer 3 confidence low<br>
The tool may have been dispatched against a different entity or environment than the customer's order 1234, so the returned payload could describe another order despite the echoed order_id.<br>
Routing edges n3→n4→n5 and the echoed order_id 1234 weaken but do not exclude an entity/environment mismatch; no backend log evidence was provided.

**Missing evidence** · No backend log shows which record or dataset the lookup actually read. (n3, n4, n5)

**Next investigation** · Ask the tool owner which order key and dataset the lookup used for order 1234.

**H4 · Unresolved** · Layer 3 confidence low<br>
The draft at n6 and the review at n7 may have narrowed the tool result to only the expected-Friday claim, omitting the shipped status and item details, so the reply could be incomplete rather than incorrect.<br>
The draft at n6 does narrow the tool result to only the Friday claim, but whether shipped status and item were required is unknown; this concerns completeness, not the accuracy of the Friday value.

**Missing evidence** · Review criteria for preserving shipped status and item details are not in the record. (n6, n7)

**Next investigation** · Read the reply review checklist to see if shipped status must be included.

**H5 · Unresolved** · Layer 3 confidence low<br>
The review at n7 may have checked only draft-versus-tool-input consistency and not the tool result's provenance, so an unverifiable tool result could pass review.<br>
Review at n7 passed a draft faithful to n5 with no reference check, but review scope and reference-data access are unknown, so a provenance-checking gap cannot be confirmed or excluded.

**Missing evidence** · No record shows whether review checked the tool result against a reference source. (n7, n5)

**Next investigation** · Ask the reviewer what sources they compared the draft against for this order.

</details>

## Conflicting references

**Unresolved** · Resolve which snapshot applied at lookup time before changing the backend. [Inspect the original graph](../root_cause_inference/demo/conflicting_references.json)

### 1. What should change?

**Untested proposal** · Inspect the update history and authority designation of both reference versions (v1 Thursday, v2 Monday) and record which snapshot check_order_status actually read for order 1234, without modifying the backend. Confirm the authority designation and read snapshot are documented; re-evaluate whether Friday matches, is stale, or is a third value, and only then consider Bind/Refresh/Ground. **Limit** · Resolve which snapshot applied at lookup time before changing the backend.

### 2. What happened in the fixture?

Testing blocked. Resolve which snapshot applied at lookup time before changing the backend.

### 3. Which steps changed?

No valid comparison. There is no evidence of improvement or deterioration.

### 4. What can we conclude?

**Unresolved.** No intervention evidence is available. Review acceptance alone cannot establish what the reviewer checked.

<details><summary>Evidence and remaining questions for each hypothesis</summary>

**H1 · Unresolved** · Layer 3 confidence medium<br>
The backend order record used by check_order_status may hold a Friday delivery estimate that differs from both catalog reference versions.<br>
The Friday result matches neither reference, but no evidence shows a backend record or carrier feed holding a third value; the origin-level claim is untested.

**Missing evidence** · No backend order record or carrier feed is shown; only the tool's Friday label exists. (n4, n5)

**Next investigation** · Pull the raw backend order record for 1234 and check its delivery estimate source.

**H2 · Unresolved** · Layer 3 confidence low<br>
One of the two catalog versions may be the authoritative one, and the tool result may reflect a stale or mismatched version rather than a third value.<br>
No evidence ties the tool result to either catalog version; which snapshot was read is unrecorded, so stale/mismatched-version read cannot be confirmed or excluded.

**Missing evidence** · Nothing records which catalog version the status lookup read for order 1234. (n4, n5)

**Next investigation** · Check the lookup's version or snapshot stamp for order 1234 at call time.

**H3 · Unresolved** · Layer 3 confidence low<br>
The tool result may have transformed or paraphrased a delivery estimate (e.g., a date range or timestamp) into the weekday label 'Friday', so the underlying value could be consistent with a reference even though the label differs.<br>
The raw structured delivery date before formatting was never captured, so a formatting or timezone transformation into 'Friday' is neither shown nor ruled out.

**Missing evidence** · Only the weekday label is visible; the unformatted delivery date was never captured. (n5, n6)

**Next investigation** · Capture the raw delivery date the status tool returns before any formatting.

**H4 · Unresolved** · Layer 3 confidence medium<br>
The review at n7 may have checked only draft-to-tool-input consistency and not draft-to-authoritative-reference consistency, so the Friday claim could pass review without the reference conflict being surfaced.<br>
The review passed a draft faithful to the tool output, but its configuration and reference access are unknown, so limited review scope is not established.

**Missing evidence** · Review settings are not recorded, so we cannot tell if references were compared. (n7, n8)

**Next investigation** · Open the review step's settings to see whether it compares drafts to catalog references.

**H5 · Unresolved** · Layer 3 confidence low<br>
The two catalog reference versions may both be non-authoritative or one may be mislabeled, so neither Thursday nor Monday can be used to judge the Friday tool result.<br>
Both references share effective_from 2026-01-01 yet differ in value and snapshot; no direct evidence establishes which is authoritative or that both are non-authoritative.

**Missing evidence** · Both references share a start date but differ; authority for each is unrecorded. (n4, n5)

**Next investigation** · Check each reference's update history and which one is marked authoritative.

</details>

## Uncaptured handoff

**Unresolved** · Capture the consumer input. Missing capture cannot establish payload loss. [Inspect the original graph](../root_cause_inference/demo/uncaptured_handoff.json)

### 1. What should change?

**Untested proposal** · Capture and persist the full model context and tool_inputs for n6 at generation time, including any n5 tool result and source citations. Re-run the same request and confirm n6 tool_inputs is non-empty and matches the n5 result when consumption occurs; confirm findings resolve to supported or refuted. **Limit** · Capture the consumer input. Missing capture cannot establish payload loss.

**Untested proposal** · Inspect and log the inputs and criteria available to the n7 review, including whether the n5 tool result and reference were supplied. Compare captured n7 inputs against n5 result and reference; confirm whether a mismatch would have been flagged. **Limit** · Capture the consumer input. Missing capture cannot establish payload loss.

**Untested proposal** · Inspect check_order_status backend configuration and query logs to determine whether the result came from a live system or the SAMPLE_ORDERS snapshot. Confirm query log shows a live backend call, or confirm read path resolves to SAMPLE_ORDERS. **Limit** · Capture the consumer input. Missing capture cannot establish payload loss.

### 2. What happened in the fixture?

Testing blocked. Capture the consumer input. Missing capture cannot establish payload loss.

### 3. Which steps changed?

No valid comparison. There is no evidence of improvement or deterioration.

### 4. What can we conclude?

**Unresolved.** No intervention evidence is available. Review acceptance alone cannot establish what the reviewer checked.

<details><summary>Evidence and remaining questions for each hypothesis</summary>

**H1 · Unresolved** · Layer 3 confidence medium<br>
The tool result may have been consumed by n6 but the tool_inputs field was not populated in the captured record, so both the coordination and grounding gaps could be capture omissions rather than missing consumption.<br>
Matching Thursday values in n5 and n6 are consistent with consumption, but the empty n6 tool_inputs field is a capture gap, not evidence of consumption; no isolated intervention changed the targeted step.

**Unsupported by environment** · Simulation cannot vary or inspect model context; only copy order numbers and compare dates. (n6, n5)

**Next investigation** · Ask engineering to capture the full input sent to the draft step for order 1234.

**H2 · Unresolved** · Layer 3 confidence low<br>
n6 may have produced the Thursday claim without the tool result, e.g. from the customer message context or a prior/parametric source, leaving the draft coincidentally correct but ungrounded.<br>
The customer message lacks the date, weakening an independent source, but no captured n6 context or citation exists to exclude a coincidental or parametric source.

**Unsupported by environment** · Cannot independently vary model context or add source citations to test origin. (n6, n1)

**Next investigation** · Request a logged source citation for the Thursday claim in the draft step.

**H3 · Unresolved** · Layer 3 confidence medium<br>
The tool result may not have been routed to n6 at all, so the draft could be generated from a separate path and the coordination gap reflects a genuine handoff break.<br>
No n5-to-n6 edge is captured, but absence of a captured edge cannot distinguish a genuine handoff break from a capture omission without raw runtime routing evidence.

**Unsupported by environment** · Routing between tool completion and draft cannot be changed or traced here. (n5, n6)

**Next investigation** · Have engineering trace whether the status result was delivered to the draft step.

**H4 · Unresolved** · Layer 3 confidence low<br>
The review at n7 may have passed the draft without access to the tool result or reference, so it could not detect the grounding gap even though the value happens to be correct.<br>
The n7 pass with null feedback and SKIP judgment is consistent with a review lacking grounding evidence, but the review inputs and criteria were never captured, so the safeguard gap is unproven.

**Unsupported by environment** · Reviewer sources and criteria cannot be varied or inspected in this simulation. (n7)

**Next investigation** · Ask the review owner what inputs and checks the reviewer had for this draft.

**H5 · Unresolved** · Layer 3 confidence low<br>
The n5 tool result may itself be a sample or cached value rather than a live lookup, so the Thursday claim could be correct against the reference without the draft being grounded in a real status check.<br>
The exact match to the SAMPLE_ORDERS snapshot cannot distinguish a live lookup from a sample or cached read; backend configuration and query logs were not inspected.

**Unsupported by environment** · Cannot change tool backend or query logs; only reread catalog dates. (n5, n4)

**Next investigation** · Confirm with engineering whether the status tool reads live orders or the sample catalog.

</details>

## Empty payload

**Degraded** · Trace serialization and consumer lookup. The captured input is empty even though the reply agrees. [Inspect the original graph](../root_cause_inference/demo/empty_payload.json)

### 1. What should change?

**Untested proposal** · Inspect the raw serialized tool result delivered to n6 for call1 and compare against an independent prompt log and the call-key mapping from n5 into n6 tool_inputs. Confirm which of h1/h2/h5 holds; only then select a repair. If none, the empty capture is benign and no fix is needed. **Limit** · Trace serialization and consumer lookup. The captured input is empty even though the reply agrees.

**Untested proposal** · Render the delivery estimate in n6 directly from the structured n5 tool result rather than relying on the model to restate it from captured tool_inputs. Re-run the workflow and confirm n6 draft date equals n5 structured result and that removing prior-context Thursday does not change the output. **Limit** · Trace serialization and consumer lookup. The captured input is empty even though the reply agrees.

**Untested proposal** · Make the review step compare the draft against the n5 tool result and fail closed when its comparison input is empty. Inject an empty comparison input and confirm n7 does not pass; confirm normal grounded drafts still pass. **Limit** · Trace serialization and consumer lookup. The captured input is empty even though the reply agrees.

### 2. What happened in the fixture?

Testing blocked. Trace serialization and consumer lookup. The captured input is empty even though the reply agrees.

### 3. Which steps changed?

No valid comparison. There is no evidence of improvement or deterioration.

### 4. What can we conclude?

**Unresolved.** No intervention evidence is available. Review acceptance alone cannot establish what the reviewer checked.

<details><summary>Evidence and remaining questions for each hypothesis</summary>

**H1 · Unresolved** · Layer 3 confidence medium<br>
The handoff from the tool result to the consumer model may have dropped the payload, so n6 received an empty content string for call1 even though n5 returned a nonempty result.<br>
n5 holds a nonempty result and n6 captured empty content for the same call1, which is consistent with a dropped handoff payload, but no isolated intervention changed the n5→n6 step and the draft still matches the reference, so a real loss is not established.

**Missing evidence** · No raw serialized payload at n6 is recorded, so a dropped handoff cannot be confirmed. (n5, n6)

**Next investigation** · Capture the exact bytes n6 received for call1 and compare with n5's result.

**H2 · Unresolved** · Layer 3 confidence medium<br>
The consumer model may have actually received the tool result, but the n6 tool_inputs capture recorded an empty string, so the coordination FAIL could reflect a capture artifact rather than a lost payload.<br>
A lossy n6 capture would explain the empty field without a handoff defect, and the draft agreeing with n5 is consistent with the model having seen the result, but no independent prompt log was compared, so this cannot be separated from h1.

**Missing evidence** · No independent prompt log exists to show whether the empty capture is lossy. (n6, n7)

**Next investigation** · Find a separate prompt log for call1 and compare it to the n6 capture.

**H3 · Unresolved** · Layer 3 confidence low<br>
The model may have produced 'Thursday' from prior context or the customer message path (n1→n6) rather than from the tool result, so the draft could be correct by coincidence without local grounding.<br>
With empty tool_inputs the source of Thursday is not evidenced locally, and the n1→n6 context edge exists, but no full n6 prompt was inspected to show Thursday appearing outside the tool result.

**Missing evidence** · The full n6 prompt is not recorded, so Thursday's source cannot be traced. (n1, n6)

**Next investigation** · Read the full n6 prompt to see if Thursday appears outside the tool result.

**H4 · Unresolved** · Layer 3 confidence low<br>
The review step may have passed the draft because its comparison input was also empty, so the safeguard could not detect the missing tool grounding.<br>
n7 passed with decision SKIP because its immediate model input was empty, indicating the safeguard could not check grounding, but no isolated intervention made the review fail closed, so this is a mitigation target rather than a confirmed cause.

**Missing evidence** · The review step's actual comparison input is not recorded, only its pass result. (n7)

**Next investigation** · Inspect what n7 compared against to see if it had the tool result.

**H5 · Unresolved** · Layer 3 confidence low<br>
The tool result may have been associated with call1 correctly at n5, but the consumer may have looked up a different or missing call key, yielding empty content.<br>
The call id is consistent across n3, n4, and n5, and an empty n6 entry is consistent with a lookup miss, but the call-key mapping into n6 was not traced, so a key mismatch is not distinguished from h1 or h2.

**Missing evidence** · How n6 maps call keys to tool_inputs entries is not recorded. (n5, n6)

**Next investigation** · Trace the call key from n5 into n6's tool_inputs entry for call1.

</details>
