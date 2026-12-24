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

**Failed** · Two user-visible defects are evidenced: the draft at n6 substitutes Friday for the tool's Thursday (origin, h1/h2), and the review at n7 passed the mismatch (safeguard, h3). The reference catalog independently confirms Thursday. Propose an underlying repair at generation (Ground) and a defensive safeguard at review (Check), ordered by priority. No combination is needed because the two operations act on distinct nodes and neither depends on the other; running both is complementary, not coupled. [Inspect the original graph](../root_cause_inference/demo/wrong_draft.json)

### 1. What should change?

**Ground** · underlying fix · H1, H2<br>
Render the expected-delivery date in the draft directly from the structured tool result field rather than letting the model paraphrase or regenerate it. **Prediction** · Intermediate: the draft's date is copied verbatim from the tool result field. Final: emitted message states Thursday, matching the reference catalog.

The tool result at n5 and the captured tool input at n6 both say Thursday, yet the draft says Friday; grounding the date in the structured field removes the substitution step that h1 (misread/hallucination) and h2 (paraphrase/extraction error) both implicate. Evidence · n6. Replay the request; assert the draft date equals the tool result date and the reference value Thursday, and that no Friday appears in n6 or n8.

**Check** · defensive improvement · H3<br>
Add a review rule that compares the draft's stated delivery date against the tool result date and fails the draft on mismatch, requesting regeneration. **Prediction** · Intermediate: a Friday draft is rejected with feedback at n7. Final: only drafts consistent with the tool date reach n8.

The review at n7 passed a draft that visibly contradicted its input; a date-consistency comparison is the missing safeguard that would have caught the n6 defect even if grounding regresses. Evidence · n7. Inject a draft with a wrong date and confirm n7 sets passed=false with feedback; confirm a correct Thursday draft still passes.

No combination is warranted: Ground at n6 and Check at n7 are independent, non-overlapping interventions on different nodes, and neither operation's behavior depends on the other. Applying both is complementary (repair plus safeguard) but not a combined operation.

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

The fixture shows the draft at n6 turning the tool's Thursday into Friday, and the review at n7 accepting that mismatch; Ground alone (667311de/Ground) and Check alone (667311de/Check) each produced a correct Thursday reply, so the two mechanisms remain distinguishable only at component level and neither is proven in production. The Ground+Check trial (667311de/Ground+Check) cannot separate them because Ground already fixed the draft, leaving Check untested.

**Next check** · Run a trial with Check enabled but Ground disabled on a draft that still says Friday, and confirm n7 rejects it with feedback and a regenerated Thursday draft reaches n8.

<details><summary>Evidence and remaining questions for each hypothesis</summary>

**H1 · Unresolved** · Layer 3 confidence medium<br>
The model may have misread or ignored the tool input's 'Thursday' and instead generated 'Friday' from an unrelated source or hallucination.<br>
The draft at n6 says Friday while its captured tool input says Thursday, consistent with misreading or hallucination, but no isolated intervention distinguishes h1 from h2; Ground (667311de/Ground) removes the substitution without revealing which internal step caused it, and the model's reasoning at n6 is not captured.

**Tested** · Draft changed Thursday to Friday despite matching tool input; copying the date directly tests this. (n5, n6, 667311de/Ground)

**H2 · Unresolved** · Layer 3 confidence medium<br>
The model may have incorrectly paraphrased or transformed the tool input, possibly due to a formatting or extraction error, turning 'Thursday' into 'Friday'.<br>
A paraphrase or extraction error also fits the Thursday-to-Friday change, and no intermediate extraction is recorded; Ground (667311de/Ground) fixes the output but cannot separate h2 from h1, so the mechanism stays unresolved.

**Tested** · No intermediate extraction is visible; rendering the estimate from the structured result tests transformation error. (n5, n6, 667311de/Ground)

**H3 · Supported at component level** · Layer 3 confidence medium<br>
The review step may have failed to compare the draft against the tool input, possibly due to a missing or misconfigured check for date consistency.<br>
The control review at n7 passed a draft visibly contradicting its Thursday input, and the isolated Check trial (667311de/Check) rejected the Friday draft at Review 1 and accepted a regenerated Thursday draft, showing the missing date comparison is the safeguard gap; this is fixture-level only.

**Tested** · Review passed a visible Thursday-to-Friday mismatch; adding a date comparison tests the missed check. (n6, n7, 667311de/Check)

**H4 · Unresolved** · Layer 3 confidence low<br>
The review may have relied on a different source of truth or a cached value that incorrectly indicated Friday, leading to a false pass.<br>
No evidence shows the reviewer read an independent cached Friday value; the Check trial (667311de/Check) shows a date comparison catches the mismatch, but reviewer data sources are not captured, so a stale-source explanation is neither supported nor contradicted.

**Unsupported by environment** · Simulation cannot vary reviewer sources or trace independent lookups; only draft and lookup dates can be compared. (n7)

**Next investigation** · Ask the store manager to confirm which system the review step reads for delivery dates.

**H5 · Unresolved** · Layer 3 confidence low<br>
A systemic issue may exist where the model and review both incorrectly treat 'Friday' as the expected delivery, possibly due to a shared misunderstanding or a miscommunication in the pipeline.<br>
Both stages ending on Friday is fully explained by the draft passing to review; the recorded input at n6 says Thursday, giving no shared Friday signal, and no trial isolates a common cause from simple draft propagation.

**Missing evidence** · No record shows what context generation and review shared; the recorded input says Thursday. (n5, n6, n7)

**Next investigation** · Capture the full prompt and review inputs for one order to see if both contain Friday.

</details>

## Wrong order

**Failed** · The failure originates at entity selection (n2), where the model substituted order 5678 for the requested 1234, and propagates unchecked because the review step (n7) validated only faithfulness to the immediate tool output rather than the original customer entity. The primary repair is to bind the order identifier from the current request before dispatch; a secondary safeguard is to widen the review check to compare against the original request entity. Backend and dispatch-substitution hypotheses are ruled out by matching values across n2–n4. [Inspect the original graph](../root_cause_inference/demo/wrong_order.json)

### 1. What should change?

**Bind** · underlying fix · H1<br>
Extract the order_id from the current customer message (n1) and bind it as the authoritative argument for check_order_status before the model emits the tool request, so the model cannot substitute a different identifier. **Prediction** · Intermediate: the tool request at n3 carries order_id 1234. Final: the tool result at n5 reflects order 1234 (expected Thursday), and the draft at n6 reports Thursday instead of Friday.

The first wrong identifier appears at n2 and persists unchanged through n3 and n4, so the divergence is at selection, not dispatch. Binding the entity from the request addresses the origin directly. Evidence · n1, n2, n3. Replay the same request with binding enabled and confirm n3/n4 arguments equal 1234 and n5 returns the 1234 delivery date; also replay the h1 next_test (remove examples containing 5678) to confirm selection returns to 1234.

**Untested proposal** · Extend the review step to compare the draft's referenced order identifier and delivery facts against the original customer request entity (n1), not only against the immediate tool input, and fail the review on mismatch. Inspect review inputs and criteria (h5 next_test) to confirm the original identifier is present; replay the failing trace and confirm n7 fails and n8 does not emit the wrong-order reply. **Limit** · The fixture checks draft against tool date only. Those dates already agree.

**Untested proposal** · Require the draft reply to include the order identifier and item details so mismatches are visible to reviewers and customers. Replay with order ID included in the draft (h4 next_test) and measure whether review flags the mismatch more often; confirm emitted messages at n8 contain the correct identifier. **Limit** · Outside fixture capabilities.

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

The control trace shows the wrong order (5678) first appearing at entity selection and propagating unchanged through dispatch, tool result, draft, and an accepting review, while the Bind intervention alone flipped selection to 1234 and produced the correct Thursday reply. This is fixture-level evidence only; the real mechanism and the Check/Other safeguards remain unverified.

**Limit** · Order 5678 retains Friday from the trace. The current catalog says next Monday.

**Next check** · Replay the failing trace with the widened review Check (original order_id 1234 in review inputs) to confirm it flags the 5678/Friday draft and blocks emission at n8.

<details><summary>Evidence and remaining questions for each hypothesis</summary>

**H1 · Supported at component level** · Layer 3 confidence medium<br>
The model may have selected order_id 5678 from a different context or prior example rather than extracting 1234 from the customer message.<br>
The isolated Bind intervention changed only the selection step and corrected the whole chain (t1/t2/t3 to 1234, t4 Thursday, t7 Thursday), while the control kept 5678 from selection onward. This supports selection as the origin at fixture level; the prior-example source remains unconfirmed.

**Tested** · Wrong order 5678 first appears at model selection, before dispatch or review. (n1, n2, n3, n4, 90445cde/Bind)

**H5 · Unresolved** · Layer 3 confidence medium<br>
The review step may have checked only faithfulness to the immediate tool input and not the original customer entity, allowing the wrong-order reply to pass.<br>
Review accepted a faithful Friday date for the wrong order in the control, but no isolated intervention widened the review scope, so the narrow-comparison mechanism is untested.

**Missing evidence** · No record shows what the reviewer compared or which criteria were applied. (n6, n7)

**Next investigation** · Ask the reviewer what they checked and whether the customer's order 1234 was visible to them.

**H4 · Unresolved** · Layer 3 confidence high<br>
The draft may have omitted the order identifier and item details, making the wrong-entity result less detectable to downstream review.<br>
The draft and reply omit the order identifier and item, but no trial added them, so the effect on detection is unmeasured.

**Missing evidence** · No record shows whether replies were required to include the order number. (n6, n7, n8)

**Next investigation** · Check the reply instructions and whether reviewers were told to verify the order number.

**H3 · Unresolved** · Layer 3 confidence medium<br>
The backend may have resolved a different order than requested, or 5678 may be a valid order whose data was returned for the call.<br>
The tool returned data matching the dispatched 5678, consistent with a valid second order, but no dispatch record or registry lookup isolates backend resolution from selection.

**Missing evidence** · No backend record shows which order was received or how 5678 was resolved. (n4, n5)

**Next investigation** · Pull the order lookup record for 5678 and confirm it matches the blanket and Friday date.

**H6 · Unresolved** · Layer 3 confidence low<br>
The correct expected delivery for order 1234 (Thursday) may not have been available to the pipeline, so the Friday value from order 5678 was the only delivery information present.<br>
Only Friday appears in captured tool input; no trial audits whether order 1234's Thursday reference was accessible at runtime.

**Missing evidence** · No record shows whether order 1234's Thursday date was looked up at all. (n5, n6)

**Next investigation** · Check whether the pipeline queried order 1234 and what date it returned.

**H2 · Contradicted** · Layer 3 confidence high<br>
The dispatched tool call may have been populated with a stale or default order_id rather than the value the model intended.<br>
The selected value 5678 is preserved identically through request and call, and the Bind trial shows the argument tracks the selected entity, so a dispatch-time substitution is not supported by the evidence.

**Contradicted by evidence** · Model, request, and call all show 5678, so dispatch did not substitute a value. (n2, n3, n4)

**Next investigation** · Compare the model's emitted request with the dispatched call on the next replay to confirm they match.

</details>

## Review recovery

**Recovered** · The evidence localizes the defect to n6 draft generation, where the model substituted Friday for the Thursday value present in its tool input; the review at n7 caught and corrected it, so the underlying repair is to ground the draft date in the structured tool result rather than rely on the review safeguard. H2 (stale context) is unresolved and not actionable without prompt/memory evidence, so no Refresh is warranted. [Inspect the original graph](../root_cause_inference/demo/review_recovery.json)

### 1. What should change?

**Ground** · underlying fix · H1<br>
Render the expected-delivery weekday in the n6 draft directly from the structured check_order_status result (call1) rather than letting the model restate it in free text. **Prediction** · Intermediate: n6 draft contains the exact weekday from the tool result. Final: n7 review passes on first attempt and n10 emits Thursday without a retry.

The captured tool input at n6 contains Thursday while the draft says Friday, so the substitution occurs during free-text generation; binding the date to the structured field removes the opportunity for substitution. Evidence · n6. Replay the request and confirm the n6 draft weekday equals the call1 result weekday; run a small set of orders with varied weekdays to confirm no substitution.

**Check** · defensive improvement · H3<br>
Add an explicit field-level comparison in the n7 review that extracts the weekday from the draft and compares it to the tool result weekday, rejecting on any mismatch. **Prediction** · Intermediate: review flags any draft whose weekday differs from the tool result. Final: mismatched drafts are rejected regardless of which weekdays are involved.

H3 notes the review may have caught the error only because feedback named Thursday; a deterministic comparison generalizes the safeguard beyond this one date pair. Evidence · n7. Feed synthetic drafts with varied mismatched weekdays (e.g., Monday vs Thursday, Friday vs Tuesday) and confirm each is rejected; confirm matching drafts pass.

**Untested proposal** · Instrument n6 to log the full prompt and any memory/context reads so stale or conflicting delivery estimates can be detected. Replay the request with logging enabled and inspect captured prompt/memory for any Friday reference; repeat across several orders. **Limit** · Outside fixture capabilities.

Ground (n6) is the primary repair; Check (n7) is a complementary safeguard that generalizes detection beyond the single observed date pair. The Other instrumentation supports diagnosing H2 and should be run first if feasible, since a confirmed stale-context cause would change the grounding design. No Refresh is proposed because the reference is available and the tool result already carries the correct value; Refresh would not address the observed substitution.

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

The control run shows the n6 draft substituting Friday for the Thursday value present in its tool input, with the n7 review catching and correcting it; the Ground trial (ad341719/Ground) eliminated the generation finding by rendering Thursday directly from the structured result, while Check alone (ad341719/Check) left the substitution intact and only recovered via review. The fixture models a cache and reviewer and does not prove the real mechanism, so this is component-level evidence only.

An intervention that reproduces the control provides no evidence of additional benefit.

**Next check** · Replay the request with full prompt and memory/context logging at n6 to confirm or exclude a stale Friday estimate (H2), and run varied weekday pairs through the Check trial to test whether detection generalizes beyond Thursday.

<details><summary>Evidence and remaining questions for each hypothesis</summary>

**H1 · Supported at component level** · Layer 3 confidence high<br>
The first draft generation may have substituted a plausible but incorrect weekday (Friday) instead of copying the Thursday value present in its tool input.<br>
The isolated Ground intervention at n6 (ad341719/Ground) changed the targeted draft step: Draft 1 became Thursday and Review 1 accepted on first attempt, eliminating the generation finding. The control (ad341719/control) shows the substitution Friday-for-Thursday at n6 with Thursday present in the tool input. This is fixture-level evidence, not production verification.

**Tested** · Draft said Friday though tool input said Thursday; rendering directly from tool result tests copying. (n5, n6, n8, ad341719/Ground)

**H2 · Unresolved** · Layer 3 confidence low<br>
The n6 draft may have been influenced by a stale or conflicting delivery estimate carried in context rather than the current tool result.<br>
No prompt or memory capture exists at n6, so a stale Friday estimate cannot be confirmed or excluded; the captured tool input contains only Thursday, and no isolated intervention targeted stale context. The Other instrumentation proposal was not run.

**Missing evidence** · No captured prompt or memory shows whether an older Friday estimate was available to the draft step. (n5, n6)

**Next investigation** · Capture the full prompt and any memory reads for the first draft to look for an older Friday estimate.

**H3 · Unresolved** · Layer 3 confidence low<br>
The review at n7 may have caught the Friday discrepancy only because the feedback explicitly referenced the Thursday tool value, leaving open whether the safeguard would detect other mismatches.<br>
The Check trial (ad341719/Check) shows the review rejecting the Friday draft and accepting the corrected Thursday draft, but only one date pair was exercised and the review's comparison logic is not captured, so whether detection generalizes beyond this pair is untested. The Check criterion is marked untested in Ground+Check.

**Tested** · Only one mismatch was reviewed; varying date pairs shows whether the check catches other mismatches. (n6, n7, n8, ad341719/Check)

**H4 · Unresolved** · Layer 3 confidence medium<br>
The corrected Thursday draft at n8 may reflect faithful copying of the tool input after review feedback, rather than independent verification against the reference.<br>
The n8 correction follows explicit n7 feedback naming Thursday, but whether n8 consulted the external reference or only copied the tool input after feedback is not shown; no isolated intervention distinguishes faithful copying from independent verification.

**Unsupported by environment** · Simulation cannot vary reviewer feedback or log reference reads, so feedback dependence cannot be isolated. (n7, n8, n9)

**Next investigation** · In a live copy, replay the same order without review feedback and record whether any catalog lookup occurs.

</details>

## Wrong backend result

**Failed** · The user-visible Friday/Thursday mismatch originates upstream of the model: the tool result (n5) already carries Friday while the authoritative catalog says Thursday. The model (n6) and review (n7) faithfully propagate and accept it. Priority is to repair the origin (h1/h2) and add a defensive check at review (h3); h4 is propagation only and h5 is unresolved with no revision evidence. [Inspect the original graph](../root_cause_inference/demo/wrong_backend_result.json)

### 1. What should change?

**Refresh** · underlying fix · H1<br>
Bypass any cached order-status value and read order 1234's expected_delivery directly from the authoritative catalog at dispatch time. **Prediction** · Intermediate: n5 result string reflects the catalog value (Thursday) instead of Friday. Final: n6 draft and n8 reply state Thursday, matching the reference.

h1 is the highest-ranked origin hypothesis: the backend may hold a stale Friday value. Refresh is the advertised operation that bypasses cache and reads the fixture catalog, directly targeting the earliest conflicting value. Evidence · n4, n5. Replay the request for order 1234; assert n5 result contains Thursday and n8 reply contains Thursday; confirm no cache hit path is taken.

**Untested proposal** · At review, compare the draft's delivery date against the authoritative catalog value for the referenced order and fail the review on mismatch. Feed a draft with Friday and catalog Thursday; assert n7 passed=false and n8 not emitted; feed matching Thursday draft; assert pass. **Limit** · The fixture checks draft against tool date only. Those dates already agree.

**Untested proposal** · Instrument the tool formatter to log the raw expected_delivery field before formatting, then replay the formatter on the raw value. Replay formatter on captured raw field; assert output equals raw weekday; if mismatch, add regression test for the formatter. **Limit** · Outside fixture capabilities.

**Untested proposal** · Retrieve the version history of order/1234/expected_delivery effective at call time to determine whether Friday reflects a later update than the 2026-01-01 snapshot. Query version history for the key; assert whether any version after 2026-01-01 sets Friday; update reference snapshot if confirmed. **Limit** · Outside fixture capabilities.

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

The control run shows Friday already present in the tool result (t4) and carried unchanged through draft (t5) and reply (t7), while the catalog reference says Thursday; the Refresh trial (e7bdbf11/Refresh) changed the delivery step to Thursday and the whole chain followed, isolating the origin at the tool/cache read rather than the model or review. The formatter fault (h2) and reference-staleness (h5) mechanisms remain indistinguishable from a stale backend because no raw pre-format value or version history was captured, and the review safeguard was never exercised against a mismatch.

**Limit** · The fixture simulates a divergent cache. This cannot distinguish stale storage from a formatting error in the original backend.

**Next check** · Capture the raw expected_delivery field before formatting and query the order/1234 version history for any post-2026-01-01 update, to separate a stale backend (h1) from a formatter fault (h2) and a legitimate later update (h5).

<details><summary>Evidence and remaining questions for each hypothesis</summary>

**H1 · Supported at component level** · Layer 3 confidence medium<br>
The order-status backend may hold a stale or divergent expected-delivery value (Friday) for order 1234 relative to the authoritative catalog (Thursday).<br>
The isolated Refresh intervention (e7bdbf11/Refresh) bypassed the cached value at the delivery step and produced Thursday, which then propagated to draft and reply, while the control (e7bdbf11/control) kept Friday from the tool result onward. This localizes the divergence to the tool/cache read, but the raw backend record was not captured, so a stale backend versus a formatter fault cannot be fully separated.

**Tested** · Stored backend value for order 1234 is hidden; refreshing reads the catalog entry directly. (n4, n5, e7bdbf11/Refresh)

**H2 · Unresolved** · Layer 3 confidence low<br>
The tool may have mapped or formatted the delivery date incorrectly (e.g., off-by-one day or wrong field) when constructing the n5 result string.<br>
No trial captured the raw pre-format expected_delivery value, so a formatter off-by-one cannot be excluded or confirmed; the Refresh result is equally consistent with a formatter that reads a correct raw value or a backend that stores Friday.

**Missing evidence** · No raw backend field before formatting is captured, so a mapping fault cannot be checked. (n4, n5)

**Next investigation** · Capture the raw delivery field returned for order 1234 before it is turned into a weekday.

**H3 · Unresolved** · Layer 3 confidence medium<br>
The review step may have compared the draft only against the immediate tool input (n6) rather than the authoritative reference, so a faithful repetition of a wrong tool value could pass.<br>
The review accepted the Friday draft in the control run (t6), but no trial fed a mismatched draft against the catalog, so whether review compares only to the tool input or to the authoritative reference is not established.

**Missing evidence** · Review inputs and comparison basis are not recorded; what the reviewer checked is unknown. (n6, n7)

**Next investigation** · Log which sources the review step compares the draft against for order 1234.

**H4 · Unresolved** · Layer 3 confidence high<br>
The model may have faithfully reproduced the tool's Friday value without cross-checking against any independent delivery source, propagating the upstream error to the user.<br>
Model support rejected. No cited isolated trial demonstrated this contribution.

**Missing evidence** · Whether the model had any independent delivery source beyond the tool text is unrecorded. (n5, n6, n8)

**Next investigation** · Check whether the drafting step received any delivery source besides the tool result.

**H5 · Unresolved** · Layer 3 confidence low<br>
The reference snapshot (effective 2026-01-01) and the tool result may reflect different points in time, so Friday could be a later update not yet reflected in the reference.<br>
No version-history evidence was captured, so whether Friday reflects a legitimate post-2026-01-01 update to the reference cannot be determined; the dated snapshot alone is insufficient.

**Missing evidence** · No timestamp or version history for the tool result exists to compare with the catalog date. (n5)

**Next investigation** · Retrieve the order 1234 delivery record's version history around the call time.

</details>

## Missing reference

**Unresolved** · Obtain the authoritative delivery record for the requested order at lookup time. [Inspect the original graph](../root_cause_inference/demo/missing_reference.json)

### 1. What should change?

**Untested proposal** · Render the customer reply directly from the structured tool result fields (status, item, expected date) rather than a free-text summary that can drop fields. Replay the request and confirm the emitted message contains the shipped status and item details; diff emitted fields against the n5 result fields. **Limit** · Obtain the authoritative delivery record for the requested order at lookup time.

**Untested proposal** · Add a review step that flags when the tool result has no authoritative reference (status unavailable, references empty) and records the provenance gap before passing the draft. Run the same request and confirm the review emits a provenance-gap flag when references are empty; confirm no flag when a reference is present. **Limit** · Obtain the authoritative delivery record for the requested order at lookup time.

### 2. What happened in the fixture?

Testing blocked. Obtain the authoritative delivery record for the requested order at lookup time.

### 3. Which steps changed?

No valid comparison. There is no evidence of improvement or deterioration.

### 4. What can we conclude?

**Unresolved.** No intervention evidence is available. Review acceptance alone cannot establish what the reviewer checked.

<details><summary>Evidence and remaining questions for each hypothesis</summary>

**H1 · Unresolved** · Layer 3 confidence low<br>
The tool result at n5 may reflect a stale or incorrect backend record for order 1234, so the expected-Friday claim could be wrong even though it was faithfully propagated.<br>
No authoritative reference exists for order 1234, so a stale or incorrect backend record fits the evidence as well as an accurate one; no isolated intervention tested this.

**Missing evidence** · No authoritative delivery record exists to compare against the tool's Friday claim. (n4, n5)

**Next investigation** · Pull the carrier or warehouse delivery record for order 1234 and compare its date to Friday.

**H2 · Unresolved** · Layer 3 confidence low<br>
The tool result at n5 may be accurate and the gap is purely an absence of reference data rather than a data defect.<br>
The draft faithfully repeats the Friday claim, but with no reference data the accurate-data explanation is indistinguishable from staleness; no isolated intervention tested this.

**Missing evidence** · Without reference data, we cannot tell whether the Friday claim is accurate or stale. (n5, n6)

**Next investigation** · Recover the order's shipment record and check whether Friday matches the actual dispatch date.

**H3 · Unresolved** · Layer 3 confidence low<br>
The tool may have been dispatched against a different entity or environment than the customer's order 1234, so the returned payload could describe another order despite the echoed order_id.<br>
Customer message, call, and result all echo order 1234, which weighs against an entity switch, but a hidden environment/tenant switch cannot be checked here; no explicit counterevidence and no isolated intervention.

**Missing evidence** · Customer, call and result all show 1234, but no record confirms which store or account was queried. (n1, n4, n5)

**Next investigation** · Check the order lookup log to confirm which store and account order 1234 was fetched from.

**H4 · Unresolved** · Layer 3 confidence medium<br>
The draft at n6 and the review at n7 may have narrowed the tool result to only the expected-Friday claim, omitting the shipped status and item details, so the reply could be incomplete rather than incorrect.<br>
Model support rejected. No cited isolated trial demonstrated this contribution.

**Missing evidence** · No record states whether the reply had to include shipped status and item details. (n5, n6, n7, n8)

**Next investigation** · Check the store's reply guidelines for whether order status and item details must be included.

**H5 · Unresolved** · Layer 3 confidence low<br>
The review at n7 may have checked only draft-versus-tool-input consistency and not the tool result's provenance, so an unverifiable tool result could pass review.<br>
The n7 review passed the draft without feedback, but a faithful draft passing gives limited evidence about whether provenance checks ran; the proposed Check safeguard is untested.

**Missing evidence** · The review record shows a pass but not what the reviewer checked or which sources were used. (n6, n7)

**Next investigation** · Ask the reviewer what they compared and whether they checked the order source, not just the draft.

</details>

## Conflicting references

**Unresolved** · Resolve which snapshot applied at lookup time before changing the backend. [Inspect the original graph](../root_cause_inference/demo/conflicting_references.json)

### 1. What should change?

**Untested proposal** · Add read-only instrumentation to check_order_status that logs which reference snapshot/version and effective_from it loaded for order/1234/expected_delivery, without altering returned values. Replay the n1 request; confirm the logged snapshot/version matches one of the two references or is absent, and that the tool output is unchanged. **Limit** · Resolve which snapshot applied at lookup time before changing the backend.

**Untested proposal** · Capture the raw structured delivery value (timestamp/range/timezone) returned by check_order_status before any weekday formatting, read-only. Compare raw timestamp against both reference values under the service timezone; document the conversion result. **Limit** · Resolve which snapshot applied at lookup time before changing the backend.

**Untested proposal** · Query reference provenance: owner, update history, and effective dates for versions 1 and 2 of order/1234/expected_delivery. Cross-check provenance records against the catalog source of record; record which version is authoritative. **Limit** · Resolve which snapshot applied at lookup time before changing the backend.

**Untested proposal** · Add a review-time check comparing the draft's delivery claim against the authoritative reference (once resolved), flagging mismatch instead of passing on tool-input consistency alone. Replay n6/n7 with the resolved reference; confirm the review flags the mismatch and does not emit. **Limit** · Resolve which snapshot applied at lookup time before changing the backend.

### 2. What happened in the fixture?

Testing blocked. Resolve which snapshot applied at lookup time before changing the backend.

### 3. Which steps changed?

No valid comparison. There is no evidence of improvement or deterioration.

### 4. What can we conclude?

**Unresolved.** No intervention evidence is available. Review acceptance alone cannot establish what the reviewer checked.

<details><summary>Evidence and remaining questions for each hypothesis</summary>

**H1 · Unresolved** · Layer 3 confidence low<br>
The backend order record used by check_order_status may hold a Friday delivery estimate that differs from both catalog reference versions.<br>
Friday differs from both references, but no isolated intervention inspected the backend record; the tool output alone cannot establish a stored Friday value.

**Missing evidence** · No raw backend record shown; Friday's source is unobserved. (n4, n5)

**Next investigation** · Ask engineering to show the stored delivery date for order 1234 before any backend change.

**H2 · Unresolved** · Layer 3 confidence low<br>
One of the two catalog versions may be the authoritative one, and the tool result may reflect a stale or mismatched version rather than a third value.<br>
Neither supplied version says Friday and the loaded snapshot was never observed; no isolated valid intervention distinguishes stale/mismatched version from other sources.

**Missing evidence** · No record shows which catalog version the status lookup loaded. (n3, n4, n5)

**Next investigation** · Have engineering log which catalog version the order lookup reads for order 1234.

**H3 · Unresolved** · Layer 3 confidence low<br>
The tool result may have transformed or paraphrased a delivery estimate (e.g., a date range or timestamp) into the weekday label 'Friday', so the underlying value could be consistent with a reference even though the label differs.<br>
The raw structured value before weekday formatting was never captured, so a conversion artifact cannot be confirmed or excluded.

**Missing evidence** · Only a weekday label is shown; no raw date or timezone conversion is recorded. (n5, n6)

**Next investigation** · Request the raw delivery date and timezone the status tool returned for order 1234.

**H4 · Unresolved** · Layer 3 confidence low<br>
The review at n7 may have checked only draft-to-tool-input consistency and not draft-to-authoritative-reference consistency, so the Friday claim could pass review without the reference conflict being surfaced.<br>
The review passed the Friday draft, consistent with tool-input-only checking, but no isolated intervention changed the review criteria to demonstrate the gap; this is a plausible safeguard weakness, not established.

**Missing evidence** · No record shows what the reviewer compared; cannot infer what was read. (n6, n7)

**Next investigation** · Ask the reviewer to describe which sources they checked for order 1234's delivery date.

**H5 · Unresolved** · Layer 3 confidence low<br>
The two catalog reference versions may both be non-authoritative or one may be mislabeled, so neither Thursday nor Monday can be used to judge the Friday tool result.<br>
Both references share effective_from 2026-01-01 and provenance/ownership was never queried, so mislabeled or non-authoritative versions cannot be confirmed.

**Missing evidence** · No ownership or effective-date history shown for either catalog version. (n5)

**Next investigation** · Confirm with the catalog owner which version is current and when each took effect.

</details>

## Uncaptured handoff

**Unresolved** · Capture the consumer input. Missing capture cannot establish payload loss. [Inspect the original graph](../root_cause_inference/demo/uncaptured_handoff.json)

### 1. What should change?

**Untested proposal** · Instrument n6 to record the full provider request (including any tool result payload) into tool_inputs, and log delivery acknowledgments on the n5→n6 edge. Replay the same request; confirm tool_inputs is populated and compare provider request logs against capture logs for the n5→n6 edge. **Limit** · Capture the consumer input. Missing capture cannot establish payload loss.

**Untested proposal** · At n7, compare the draft's stated delivery date against the n5 tool result and the reference value, and fail review on mismatch or on missing source citation. Replay with a randomized result date; confirm n7 fails the draft when the draft date diverges from the tool result. **Limit** · Capture the consumer input. Missing capture cannot establish payload loss.

**Untested proposal** · Render the delivery estimate in n6 directly from the structured n5 tool result rather than free generation. Replay with a randomized result date; confirm the draft reflects the randomized date exactly. **Limit** · Capture the consumer input. Missing capture cannot establish payload loss.

**Untested proposal** · Bypass any cached estimate and read the live order catalog entry for order 1234. Inspect backend cache logs and compare the n5 result against the live catalog entry for order 1234. **Limit** · Capture the consumer input. Missing capture cannot establish payload loss.

### 2. What happened in the fixture?

Testing blocked. Capture the consumer input. Missing capture cannot establish payload loss.

### 3. Which steps changed?

No valid comparison. There is no evidence of improvement or deterioration.

### 4. What can we conclude?

**Unresolved.** No intervention evidence is available. Review acceptance alone cannot establish what the reviewer checked.

<details><summary>Evidence and remaining questions for each hypothesis</summary>

**H1 · Unresolved** · Layer 3 confidence low<br>
The tool result may have been consumed by n6 but the tool_inputs field was not populated in the captured record, so both the coordination and grounding gaps could be capture omissions rather than missing consumption.<br>
Missing tool_inputs on n6 is consistent with a capture omission, but no isolated intervention populated the field or compared provider requests to capture logs, so this cannot be distinguished from h3.

**Missing evidence** · Capture lacks n6 tool_inputs, so we cannot tell omitted logging from missing consumption. (n5, n6)

**Next investigation** · Ask engineering to capture n6's full input on the next order-status reply.

**H2 · Unresolved** · Layer 3 confidence low<br>
n6 may have produced the Thursday claim without the tool result, e.g. from the customer message context or a prior/parametric source, leaving the draft coincidentally correct but ungrounded.<br>
The draft matches the reference Thursday, but no randomized-date replay or source citation shows what n6 relied on; a coincidentally correct ungrounded draft remains possible.

**Missing evidence** · No record shows what source n6 used; the request names no weekday. (n1, n6)

**Next investigation** · Check whether the draft changes when the catalog date differs from the request.

**H3 · Unresolved** · Layer 3 confidence low<br>
The tool result may not have been routed to n6 at all, so the draft could be generated from a separate path and the coordination gap reflects a genuine handoff break.<br>
No edge or delivery acknowledgment links the n5 result to n6, but the same gap is produced by an h1 capture omission, so a genuine handoff break is not established.

**Missing evidence** · No delivery acknowledgment links the n5 result to n6, so routing is unobserved. (n5, n6)

**Next investigation** · Ask engineering for a handoff receipt showing n6 received the n5 result.

**H4 · Unresolved** · Layer 3 confidence low<br>
The review at n7 may have passed the draft without access to the tool result or reference, so it could not detect the grounding gap even though the value happens to be correct.<br>
n7 passed with null feedback and no record of which inputs the reviewer saw; no isolated check shows the review lacked the tool result or reference.

**Missing evidence** · No record shows which sources the reviewer saw before passing the draft. (n6, n7)

**Next investigation** · Ask engineering to log the reviewer's supplied sources for the next draft.

**H5 · Unresolved** · Layer 3 confidence low<br>
The n5 tool result may itself be a sample or cached value rather than a live lookup, so the Thursday claim could be correct against the reference without the draft being grounded in a real status check.<br>
n5 returned a result but no cache or provenance signal was observed, and no refresh or backend log comparison was run to show a sample or cached value was served.

**Missing evidence** · The result is recorded but nothing shows whether it came from a live lookup or sample data. (n4, n5)

**Next investigation** · Ask engineering whether check_order_status reads live orders or the sample catalog.

</details>

## Empty payload

**Degraded** · Trace serialization and consumer lookup. The captured input is empty even though the reply agrees. [Inspect the original graph](../root_cause_inference/demo/empty_payload.json)

### 1. What should change?

**Untested proposal** · Render the expected-delivery sentence directly from the structured n5 tool result (order id, status, expected date) rather than letting the model restate it from context. Replay the request; confirm n6 draft date equals n5 result date and reference order/1234/expected_delivery, and that removing prior context does not change the date (tests h3). **Limit** · Trace serialization and consumer lookup. The captured input is empty even though the reply agrees.

**Untested proposal** · Make the review step compare the draft date against the n5 tool result and fail closed when the comparison input is empty. Feed n7 an empty comparison payload and confirm it fails closed; feed a matching date and confirm it passes. **Limit** · Trace serialization and consumer lookup. The captured input is empty even though the reply agrees.

**Untested proposal** · Instrument the n5→n6 edge to log the raw provider request bytes and the consumer's call-key lookup, then replay. Compare producer output bytes to consumer request bytes and confirm the lookup key equals call1; if bytes match, h2 is supported, if key differs, h5, if bytes absent, h1. **Limit** · Trace serialization and consumer lookup. The captured input is empty even though the reply agrees.

### 2. What happened in the fixture?

Testing blocked. Trace serialization and consumer lookup. The captured input is empty even though the reply agrees.

### 3. Which steps changed?

No valid comparison. There is no evidence of improvement or deterioration.

### 4. What can we conclude?

**Unresolved.** No intervention evidence is available. Review acceptance alone cannot establish what the reviewer checked.

<details><summary>Evidence and remaining questions for each hypothesis</summary>

**H1 · Unresolved** · Layer 3 confidence medium<br>
The handoff from the tool result to the consumer model may have dropped the payload, so n6 received an empty content string for call1 even though n5 returned a nonempty result.<br>
The captured payload changes from a nonempty n5 result to an empty n6 input, which is consistent with a dropped payload, but the raw provider request bytes are unavailable, so a dropped payload cannot be distinguished from a capture artifact (h2) or a lookup-key miss (h5). No isolated valid intervention was run.

**Missing evidence** · No record shows the actual bytes sent from tool result to consumer model. (n5, n6)

**Next investigation** · Compare the exact request sent to the consumer model against the tool result text.

**H2 · Unresolved** · Layer 3 confidence low<br>
The consumer model may have actually received the tool result, but the n6 tool_inputs capture recorded an empty string, so the coordination FAIL could reflect a capture artifact rather than a lost payload.<br>
The matching draft date despite empty captured content is weak support for a lossy capture, but the raw provider request was not inspected, so capture loss cannot be separated from a genuine dropped payload (h1) or lookup miss (h5). No isolated valid intervention was run.

**Missing evidence** · No raw provider request exists to show whether capture or delivery was lossy. (n6)

**Next investigation** · Pull the raw provider request for the consumer model call and check its content.

**H3 · Unresolved** · Layer 3 confidence low<br>
The model may have produced 'Thursday' from prior context or the customer message path (n1→n6) rather than from the tool result, so the draft could be correct by coincidence without local grounding.<br>
The customer message contains no date, so prior context does not explain "Thursday," but the full n6 prompt/context was not captured and no context-removal replay was run, so coincidence without local grounding cannot be ruled out.

**Missing evidence** · No record shows the full prompt or context the consumer model saw. (n1, n6)

**Next investigation** · Review the full prompt sent to the consumer model for any prior date source.

**H4 · Unresolved** · Layer 3 confidence low<br>
The review step may have passed the draft because its comparison input was also empty, so the safeguard could not detect the missing tool grounding.<br>
n7 passed the draft without feedback, but the reviewer's comparison payload was not inspected, so it is unknown whether the safeguard saw empty input or a matching date; a failed pass alone is not counterevidence.

**Missing evidence** · No record shows what the review step compared the draft against. (n7)

**Next investigation** · Inspect the review step's comparison input to see if it was also empty.

**H5 · Unresolved** · Layer 3 confidence low<br>
The tool result may have been associated with call1 correctly at n5, but the consumer may have looked up a different or missing call key, yielding empty content.<br>
Both n5 and n6 identify call1, which weighs against a key change, but the consumer lookup trace is unavailable, so an internal lookup miss cannot be distinguished from a dropped payload (h1) or capture artifact (h2). No isolated valid intervention was run.

**Missing evidence** · No lookup trace shows which call key the consumer used to fetch results. (n5, n6)

**Next investigation** · Check the consumer's lookup trace to see which call key it requested.

</details>
