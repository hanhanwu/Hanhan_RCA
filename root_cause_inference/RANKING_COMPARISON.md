# Hypothesis ranking comparison

The earlier local review is used only for comparison. Arrows show investigation order within a case. An empty order means no hypothesis received a numeric priority. The baseline had no hypotheses.

DeepSeek changed the priority or decision for 23 of 40 hypotheses. Confidence changed for 17. The model ranked 29, left 11 unresolved and rejected 0. These are differences in judgment. Agreement alone cannot establish accuracy.

| Case | Prior order | DeepSeek order | Changed priority or decision |
| --- | --- | --- | --- |
| [baseline](demo/baseline.html) | — | — | — |
| [wrong_order](demo/wrong_order.html) | H1 → H5 → H4 → H3 → H6 | H1 → H2 → H3 → H4 → H5 | H2, H3, H4, H5, H6 |
| [wrong_backend_result](demo/wrong_backend_result.html) | H1 → H4 → H3 → H2 | H1 → H2 → H3 → H4 | H2, H4 |
| [wrong_draft](demo/wrong_draft.html) | H1 → H2 → H3 | H1 → H2 → H3 | — |
| [review_recovery](demo/review_recovery.html) | H1 → H4 → H3 | H1 | H3, H4 |
| [missing_reference](demo/missing_reference.html) | H4 → H5 | H1 → H2 | H1, H2, H4, H5 |
| [conflicting_references](demo/conflicting_references.html) | H1 → H4 | H1 → H2 → H3 → H4 | H2, H3, H4 |
| [uncaptured_handoff](demo/uncaptured_handoff.html) | H1 | H1 → H3 → H2 → H4 → H5 | H3, H2, H4, H5 |
| [empty_payload](demo/empty_payload.html) | H1 → H2 | H1 → H2 → H5 → H3 → H4 | H5, H3, H4 |

## Reading the results

The earlier assessment and DeepSeek prioritize the same starting points for the three failed cases. The wrong-order case warrants review. DeepSeek placed H2 second with low confidence, even though the model request, tool request and dispatch all show 5678. Those observations do not show a substitution. For an uncaptured handoff, missing input evidence cannot establish either delivery or loss. The tables preserve the original model decisions, including these uncertainties.

## wrong_order

[Reasons and cited observations](demo/wrong_order-ranking.json)

| ID | Prior | DeepSeek | Confidence | Hypothesis |
| --- | --- | --- | --- | --- |
| H1 | 1 | 1 | medium → high | The model may have selected order_id 5678 from a different context or prior example rather than extracting 1234 from the customer message. |
| H2 | rejected | 2 | high → low | The dispatched tool call may have been populated with a stale or default order_id rather than the value the model intended. |
| H3 | 4 | 3 | medium → low | The backend may have resolved a different order than requested, or 5678 may be a valid order whose data was returned for the call. |
| H4 | 3 | 4 | high → medium | The draft may have omitted the order identifier and item details, making the wrong-entity result less detectable to downstream review. |
| H5 | 2 | 5 | medium → medium | The review step may have checked only faithfulness to the immediate tool input and not the original customer entity, allowing the wrong-order reply to pass. |
| H6 | 5 | unresolved | low → low | The correct expected delivery for order 1234 (Thursday) may not have been available to the pipeline, so the Friday value from order 5678 was the only delivery information present. |

## wrong_backend_result

[Reasons and cited observations](demo/wrong_backend_result-ranking.json)

| ID | Prior | DeepSeek | Confidence | Hypothesis |
| --- | --- | --- | --- | --- |
| H1 | 1 | 1 | medium → medium | The order-status backend may hold a stale or divergent expected-delivery value (Friday) for order 1234 relative to the authoritative catalog (Thursday). |
| H2 | 4 | 2 | low → low | The tool may have mapped or formatted the delivery date incorrectly (e.g., off-by-one day or wrong field) when constructing the n5 result string. |
| H3 | 3 | 3 | medium → low | The review step may have compared the draft only against the immediate tool input (n6) rather than the authoritative reference, so a faithful repetition of a wrong tool value could pass. |
| H4 | 2 | 4 | high → medium | The model may have faithfully reproduced the tool's Friday value without cross-checking against any independent delivery source, propagating the upstream error to the user. |
| H5 | unresolved | unresolved | low → low | The reference snapshot (effective 2026-01-01) and the tool result may reflect different points in time, so Friday could be a later update not yet reflected in the reference. |

## wrong_draft

[Reasons and cited observations](demo/wrong_draft-ranking.json)

| ID | Prior | DeepSeek | Confidence | Hypothesis |
| --- | --- | --- | --- | --- |
| H1 | 1 | 1 | medium → high | The model may have misread or ignored the tool input's 'Thursday' and instead generated 'Friday' from an unrelated source or hallucination. |
| H2 | 2 | 2 | medium → medium | The model may have incorrectly paraphrased or transformed the tool input, possibly due to a formatting or extraction error, turning 'Thursday' into 'Friday'. |
| H3 | 3 | 3 | medium → high | The review step may have failed to compare the draft against the tool input, possibly due to a missing or misconfigured check for date consistency. |
| H4 | unresolved | unresolved | low → low | The review may have relied on a different source of truth or a cached value that incorrectly indicated Friday, leading to a false pass. |
| H5 | unresolved | unresolved | low → low | A systemic issue may exist where the model and review both incorrectly treat 'Friday' as the expected delivery, possibly due to a shared misunderstanding or a miscommunication in the pipeline. |

## review_recovery

[Reasons and cited observations](demo/review_recovery-ranking.json)

| ID | Prior | DeepSeek | Confidence | Hypothesis |
| --- | --- | --- | --- | --- |
| H1 | 1 | 1 | high → high | The first draft generation may have substituted a plausible but incorrect weekday (Friday) instead of copying the Thursday value present in its tool input. |
| H2 | unresolved | unresolved | low → low | The n6 draft may have been influenced by a stale or conflicting delivery estimate carried in context rather than the current tool result. |
| H3 | 3 | unresolved | low → medium | The review at n7 may have caught the Friday discrepancy only because the feedback explicitly referenced the Thursday tool value, leaving open whether the safeguard would detect other mismatches. |
| H4 | 2 | unresolved | medium → medium | The corrected Thursday draft at n8 may reflect faithful copying of the tool input after review feedback, rather than independent verification against the reference. |

## missing_reference

[Reasons and cited observations](demo/missing_reference-ranking.json)

| ID | Prior | DeepSeek | Confidence | Hypothesis |
| --- | --- | --- | --- | --- |
| H1 | unresolved | 1 | low → medium | The tool result at n5 may reflect a stale or incorrect backend record for order 1234, so the expected-Friday claim could be wrong even though it was faithfully propagated. |
| H2 | unresolved | 2 | low → medium | The tool result at n5 may be accurate and the gap is purely an absence of reference data rather than a data defect. |
| H3 | unresolved | unresolved | low → low | The tool may have been dispatched against a different entity or environment than the customer's order 1234, so the returned payload could describe another order despite the echoed order_id. |
| H4 | 1 | unresolved | medium → low | The draft at n6 and the review at n7 may have narrowed the tool result to only the expected-Friday claim, omitting the shipped status and item details, so the reply could be incomplete rather than incorrect. |
| H5 | 2 | unresolved | low → low | The review at n7 may have checked only draft-versus-tool-input consistency and not the tool result's provenance, so an unverifiable tool result could pass review. |

## conflicting_references

[Reasons and cited observations](demo/conflicting_references-ranking.json)

| ID | Prior | DeepSeek | Confidence | Hypothesis |
| --- | --- | --- | --- | --- |
| H1 | 1 | 1 | low → medium | The backend order record used by check_order_status may hold a Friday delivery estimate that differs from both catalog reference versions. |
| H2 | unresolved | 2 | low → low | One of the two catalog versions may be the authoritative one, and the tool result may reflect a stale or mismatched version rather than a third value. |
| H3 | unresolved | 3 | low → low | The tool result may have transformed or paraphrased a delivery estimate (e.g., a date range or timestamp) into the weekday label 'Friday', so the underlying value could be consistent with a reference even though the label differs. |
| H4 | 2 | 4 | low → medium | The review at n7 may have checked only draft-to-tool-input consistency and not draft-to-authoritative-reference consistency, so the Friday claim could pass review without the reference conflict being surfaced. |
| H5 | unresolved | unresolved | low → low | The two catalog reference versions may both be non-authoritative or one may be mislabeled, so neither Thursday nor Monday can be used to judge the Friday tool result. |

## uncaptured_handoff

[Reasons and cited observations](demo/uncaptured_handoff-ranking.json)

| ID | Prior | DeepSeek | Confidence | Hypothesis |
| --- | --- | --- | --- | --- |
| H1 | 1 | 1 | low → medium | The tool result may have been consumed by n6 but the tool_inputs field was not populated in the captured record, so both the coordination and grounding gaps could be capture omissions rather than missing consumption. |
| H3 | unresolved | 2 | low → medium | The tool result may not have been routed to n6 at all, so the draft could be generated from a separate path and the coordination gap reflects a genuine handoff break. |
| H2 | unresolved | 3 | low → low | n6 may have produced the Thursday claim without the tool result, e.g. from the customer message context or a prior/parametric source, leaving the draft coincidentally correct but ungrounded. |
| H4 | unresolved | 4 | low → low | The review at n7 may have passed the draft without access to the tool result or reference, so it could not detect the grounding gap even though the value happens to be correct. |
| H5 | unresolved | 5 | low → low | The n5 tool result may itself be a sample or cached value rather than a live lookup, so the Thursday claim could be correct against the reference without the draft being grounded in a real status check. |

## empty_payload

[Reasons and cited observations](demo/empty_payload-ranking.json)

| ID | Prior | DeepSeek | Confidence | Hypothesis |
| --- | --- | --- | --- | --- |
| H1 | 1 | 1 | medium → medium | The handoff from the tool result to the consumer model may have dropped the payload, so n6 received an empty content string for call1 even though n5 returned a nonempty result. |
| H2 | 2 | 2 | low → medium | The consumer model may have actually received the tool result, but the n6 tool_inputs capture recorded an empty string, so the coordination FAIL could reflect a capture artifact rather than a lost payload. |
| H5 | unresolved | 3 | low → low | The tool result may have been associated with call1 correctly at n5, but the consumer may have looked up a different or missing call key, yielding empty content. |
| H3 | unresolved | 4 | low → low | The model may have produced 'Thursday' from prior context or the customer message path (n1→n6) rather than from the tool result, so the draft could be correct by coincidence without local grounding. |
| H4 | unresolved | 5 | low → low | The review step may have passed the draft because its comparison input was also empty, so the safeguard could not detect the missing tool grounding. |
