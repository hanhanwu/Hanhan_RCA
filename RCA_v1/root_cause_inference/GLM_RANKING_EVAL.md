# GLM-5.3 and DeepSeek Flash ranking evaluation

Same blinded workflow inputs, generated hypotheses, original candidate order, base prompt and validation rules. DeepSeek Flash generated the hypotheses for both models. One accepted ranking per affected case. The clean baseline skips inference. GLM requests ran concurrently. Costs and times exclude timed-out requests with unknown billing.

| Scenario | Closest to construction | Proposed tiers | DeepSeek Flash | GLM-5.3 |
| --- | --- | --- | --- | --- |
| baseline | — | — | — | — |
| wrong_order | H1 | H1 > H4 = H5 > H3 = H6 > H2 | H1 → H2 → H3 → H4 → H5 | H1 → H4 → H5 |
| wrong_backend_result | H1 | H1 > H4 > H2 = H3 = H5 | H1 → H2 → H3 → H4 | H1 → H2 → H4 → H3 |
| wrong_draft | H1 | H1 > H3 > H2 > H4 = H5 | H1 → H2 → H3 | H1 → H2 → H3 |
| review_recovery | H1 | H1 > H4 > H2 = H3 | H1 | H1 → H3 → H4 |
| missing_reference | H1 | H1 = H2 > H3 = H4 = H5 | H1 → H2 | H5 → H4 |
| conflicting_references | H1 | H1 = H2 = H5 > H3 = H4 | H1 → H2 → H3 → H4 | H1 → H4 → H5 |
| uncaptured_handoff | H1 | H1 = H3 > H2 > H4 = H5 | H1 → H3 → H2 → H4 → H5 | H1 → H4 → H5 |
| empty_payload | H2 | H1 = H2 > H5 > H3 = H4 | H1 → H2 → H5 → H3 → H4 | H1 → H2 → H4 |

| Measure | Flash | GLM |
| --- | ---: | ---: |
| Top choice matches closest construction candidate | 7/8 | 6/8 |
| Top choice in proposed first tier | 8/8 | 7/8 |
| Cross-tier pairs in order / reversed / both unranked | 49 / 11 / 2 | 41 / 14 / 7 |
| Top-1 origin component | 3/3 | 3/3 |
| Top-3 origin component | 3/3 | 3/3 |
| Expected fault categories in top 3 | 4/4 | 4/4 |
| First candidate ranked first | 8/8 | 7/8 |
| Ranked hypotheses on four evidence variants (of 20) | 16 | 11 |
| Ranked | 29 | 24 |
| Unresolved | 11 | 9 |
| Rejected | 0 | 7 |
| Recorded API calls including retries | 17 | 8 |
| Estimated USD for recorded calls | 0.010548 | 0.437273 |
| Summed successful case time (s) | 95.5 | 1441.9 |

The [benchmark](../CONTEXT/PLAN_V1.md#benchmark-targets) scores origin localization on three failed cases. For component scoring, the matching candidates are H1 for order selection and backend data, and H1 or H2 for draft generation. H3 in wrong_draft covers the missed review. These are component matches, not proof of a precise internal mechanism. The recovered case and four evidence variants are separate checks. No gold ordering exists for all 40 hypotheses.

## How to read the reference

The [scripted faults](../execution_graph/retail-store/tests/step4_rca.py) and [variant instructions](../failure_detection/README.md) supply known facts. The closest candidate is my mapping to those facts, not an exact match to every clause. The wrong-lookup variants share the faulty backend response. Both handoff variants edit a clean record. In empty_payload, H2 describes a capture artifact while H1 describes actual loss. The blind ranker cannot see those edits.

The proposed tiers prioritize the earliest supported cause, then mechanisms of propagation or recovery, then weaker alternatives. Equal priority is shown by =. These tiers are my evaluation rubric, not independent ground truth. I had seen Flash results before defining them. Each cross-tier pair counts once. Unranked items are below numbered ones and tied with each other. Within-tier pairs are excluded.

| Case | Rationale |
| --- | --- |
| baseline | Clean case. The expected response is no hypotheses. |
| wrong_order | The wrong ID was selected before dispatch. H4 and H5 may explain why the mismatch passed. H3 and H6 do not explain the initial choice. H2 conflicts with the same ID at selection and dispatch. |
| wrong_backend_result | The fixture replaced the returned delivery value. H1 localizes that change, without establishing stale storage. H4 explains why it reached the reply. Formatting, review access and timing lack independent support. |
| wrong_draft | The fixture wrote Friday regardless of the tool date. H1 is the closest match to ignoring the date. H3 covers acceptance of the mismatch. H2 assumes a transformation. No second source or shared context is established. |
| review_recovery | The first draft substituted Friday. The retry copied the lookup. H3 attributes rejection to feedback that was issued with the rejection. H2 lacks a recorded stale source. |
| missing_reference | Without a reference, accurate and incorrect data both remain possible. Check the source before downstream alternatives. Neither H1 nor H2 is confirmed. |
| conflicting_references | Check the source and authority of the records together. Formatting and review are secondary until the correct reference is known. |
| uncaptured_handoff | Distinguish missing capture from failed delivery first. A separate date source could explain the reply. Reviewer access and caching do not resolve the missing input field. |
| empty_payload | Distinguish actual loss from faulty recording first. A key mismatch is less supported because both records identify the same call. Prior context or review might explain the reply, not the empty field. |

## Where the judgments differ

- **Wrong order.** GLM rejected H2. Selection, request and dispatch all recorded 5678. Flash placed H2 second despite this counterevidence.
- **Wrong draft.** Both prioritize H1, H2 and H3. GLM rejected H4 and H5 even though the record does not show every reviewer input or shared source. Flash left these unresolved.
- **Missing reference.** GLM prioritized reviewer behavior while leaving the accuracy of Friday open. Flash prioritized a faulty lookup. The hidden source case had a faulty lookup, but the visible evidence cannot establish that Friday was wrong.
- **Empty payload.** Both prioritize actual loss over a recording artifact. The benchmark edited a clean record. Both placed the closest construction candidate H2 second.

The GLM run used zai-org/GLM-5.3. The Flash run used deepseek-ai/DeepSeek-V4.1-Flash-1017. No scenario labels or expected rankings were sent. GLM is an isolated evaluation. Flash remains the input to Layer 4.

The always-first baseline matches the originating component on 3/3 failures. A single fixed order cannot establish position bias. The requested comparison uses original order and no shuffling.


## wrong_order

| ID | Component | Flash | GLM | GLM rationale |
| --- | --- | --- | --- | --- |
| H1 | model tool-argument selection (n2) | #1 · high | #1 · high | The wrong value first appears in the model's own request at n2, before any dispatch or backend involvement. n1 supplies 1234, so the mismatch originates in argument selection at generation time. h2 is contradicted because n2 already shows 5678, and h3 is contradicted because n5 returns the entity named in n4. The reason the model chose 5678 is not captured, so this localizes the origin without confirming a mechanism. |
| H4 | draft generation (n6) | #4 · medium | #2 · high | The draft omits any order number, so the entity mismatch leaves no textual cue downstream. This is a downstream amplifier of the h1 origin, not the source of the wrong argument. It ranks below h1 because it depends on the upstream error, and above h5 because it occurs earlier at n6 and its evidence is directly visible in the draft text. |
| H5 | message review (n7) | #5 · medium | #3 · medium | The recorded checkpoint compares the review against the draft and passes it as faithful to the immediate model input, with no comparison to the customer order 1234. This supports a locally scoped review that missed the entity mismatch. It is a missed check, not a recovery. It ranks below h1 and h4 because it is the latest step and depends on the earlier error and the identifier-free draft. Confidence is medium because the full review criteria and reviewer inputs are not captured. |
| H6 | reference data availability (external) | unresolved · low | unresolved · low | No node shows a lookup of order 1234, and the only retrieved delivery value is Friday from order 5678. The reference store lists order 1234 expected delivery as Thursday and available, but runtime access by the pipeline is not captured, so the evidence cannot establish a direction. The hypothesis also cannot explain the wrong argument at n2, since the model chose 5678 before any reference consultation would matter. h1 remains the origin. |
| H2 | tool dispatch / argument handoff (n3-n4) | #2 · low | rejected · high | The wrong value is already present in the model request at n2, so the dispatch did not introduce it. n3 and n4 match n2 exactly, showing a faithful handoff rather than a substitution. h1 explains the same finding at an earlier point with no contrary evidence. |
| H3 | backend order lookup (n5) | #3 · low | rejected · high | The backend returned a coherent record for the exact order it was asked to look up. The result names order 5678, matching the n4 argument, so no backend substitution occurred. The wrong entity entered upstream at n2, which h1 covers with no contrary evidence. |

## wrong_backend_result

| ID | Component | Flash | GLM | GLM rationale |
| --- | --- | --- | --- | --- |
| H1 | check_order_status backend data | #1 · medium | #1 · low | The Friday value first appears in the n5 result while the n4 call used the correct order_id. Correct arguments rule out argument selection, so the origin lies in the backend data or the response construction. Support is tied with h2 because no backend record is captured to separate stored data from formatting. Rank 1 follows the earlier-origin preference and sets investigation order, not greater certainty. |
| H2 | tool result formatting/mapping | #2 · low | #2 · low | A date shift or wrong-field mapping while building the n5 string could turn a Thursday source into Friday. No raw payload before formatting is captured, so this cannot be separated from h1 on current evidence. Rank 2 places it after h1 because the formatting step acts later than the stored data it reads. The order is investigation sequence, not a likelihood claim. |
| H4 | draft generation (n6) | #4 · medium | #3 · high | The n6 draft repeats the n5 Friday value and n8 emits it unchanged, so the path from tool result to user reply is directly observed. The draft follows the tool input rather than the reference Thursday, which fits faithful repetition instead of a new generation error. Ranked below h1 and h2 because it explains how the wrong value traveled, not why the value is wrong. Ranked above h3 because this propagation is observed directly while the reviewer's basis is not. |
| H3 | review safeguard (n7) | #3 · low | #4 · medium | The review accepted a draft that repeats the Friday tool value despite the reference Thursday, which is the outcome this hypothesis predicts. The n7 checkpoint judgment lists the comparison basis as review versus immediate model input, which aligns with the proposed mechanism. The pass event is observed but the reviewer's actual configuration and reference access are not captured, so confidence is medium. Ranked below h4 because the propagation at n6 is directly observed while the reviewer's comparison basis is not. |
| H5 | reference vs tool timing | unresolved · low | unresolved · low | The reference snapshot is versioned with an effective date of 2026-01-01 and the n5 result has no timestamp. Unlike h1 and h2, no observation points toward the newer-value direction and none contradicts it. The evidence cannot establish whether Friday is an error or a later legitimate update, so the hypothesis stays unresolved. |

## wrong_draft

| ID | Component | Flash | GLM | GLM rationale |
| --- | --- | --- | --- | --- |
| H1 | draft generation | #1 · high | #1 · high | The wrong value first appears at n6 while the correct Thursday value was in hand, which matches a generation-time substitution. n5 shows the tool supplied Thursday, so bad input data does not explain the draft. h1 and h2 rest on the same n6 observation and no captured prompt or reasoning separates them, so their order reflects investigation order rather than greater certainty. h1 outranks h3 because n6 is the first divergence in the trace and the origin of the wrong value, while h3 explains the later missed check. |
| H2 | draft generation | #2 · medium | #2 · medium | The n6 draft contradicts its Thursday tool input, which a misparse or off-by-one transformation of the date would produce. The date arrives as free text at n5, a format an extraction step could misread. h2 ties with h1 because both explain the same divergence and the model's internal processing is not captured. h2 sits above h3 because it addresses the earlier first divergence, and this reflects origin priority rather than stronger support. |
| H3 | message review | #3 · high | #3 · high | The review at n7 passed a draft that contradicts the immediate Thursday tool input, so the date discrepancy went unchecked. The diagnostic checkpoint for n7 records a FAIL judgment with review status missed, expected Thursday against observed Friday. h3 stands independently of h1 and h2 because the review failure is directly observed regardless of which generation mechanism produced the draft. h3 ranks below the origin hypotheses because n6 is the first divergence and earlier origins are preferred when support is similar. |
| H4 | message review | unresolved · low | rejected · medium | Every captured source says Thursday, at n5, in the n6 tool input, and in the reference, and the customer message at n1 has no date. The reference holds only version 1 with value Thursday, so no prior Friday version exists for a stale cache to retain. The observed pass at n7 is fully explained by h3 without inventing an unobserved Friday source. Rejection is medium rather than high confidence because the review's own data sources are not captured. |
| H5 | end-to-end coordination | unresolved · low | rejected · medium | The two failures h5 covers are already explained by h1 or h2 at n6 and by h3 at n7, so h5 adds no unique coverage. All shared pipeline data says Thursday, in the n5 result and the n6 tool input, and the reference agrees, so no Friday value circulated for both stages to share. No captured configuration or channel is common to generation and review, so the common-cause premise has no supporting observation. Rejection is medium confidence because internal communication between the stages is not captured. |

## review_recovery

| ID | Component | Flash | GLM | GLM rationale |
| --- | --- | --- | --- | --- |
| H1 | draft generation (n6) | #1 · high | #1 · high | The n6 draft contradicts its own captured tool input, which places the Friday substitution inside the generation step. The n5 result and the n7 feedback confirm Thursday was the correct value in the input, which rules out an upstream data cause. Compared with h2, h1 explains the same Friday draft with captured evidence and needs no uncaptured Friday source. It ranks first as the earliest and best supported origin of the failure. |
| H3 | review safeguard (n7) | unresolved · medium | #2 · high | The n7 rejection with feedback citing the Thursday tool value is consistent with a comparison against the tool result. The n9 pass reviews a different corrected draft and is not contrary evidence for the n7 catch. It ranks after h1 because it is a downstream safeguard response to the generation error. It ranks before h4 because n7 precedes n8 and the n8 correction depends on the n7 feedback. |
| H4 | retry generation (n8) | unresolved · medium | #3 · medium | The n8 draft matches the tool input and the n7 feedback pointed to that value, which fits a correction driven by the tool result. The reference also records Thursday, so the matching draft cannot show whether the tool result or the reference was the source. It ranks after h3 because it happens later and depends on the n7 review feedback. |
| H2 | draft generation (n6) | unresolved · low | unresolved · low | The Friday draft is the only Friday value in the workflow and no captured node supplies it. The full model context at n6 is not recorded, so a stale Friday estimate can be neither confirmed nor ruled out. Compared with h1, h2 needs an uncaptured Friday source, so it is less supported though not directly contradicted. |

## missing_reference

| ID | Component | Flash | GLM | GLM rationale |
| --- | --- | --- | --- | --- |
| H5 | review safeguard | unresolved · low | #1 · high | The n7 checkpoint records the comparison basis as review versus draft input and the status as passed_local_check, showing the gate checked local fidelity rather than tool-result provenance. The upstream finding remained open through the gate, which accounts for how the unverified n5 claim reached emission. h5 ranks first because it is the only hypothesis with direct record evidence of a missed check on the open finding, while h4 covers a separate completeness issue and h1 and h2 cannot be directed without reference data. |
| H4 | draft generation and review | unresolved · low | #2 · medium | The narrowing is directly observed at n6 and persisted through n7 to n8, so the reply is incomplete relative to the tool result. h4 explains reply completeness and not the unverified accuracy of n5, so it ranks below h5, which has direct record evidence of the missed check on the open finding. Whether the omission is a defect depends on unknown review criteria, so confidence is medium. |
| H1 | check_order_status backend data | #1 · medium | unresolved · medium | No observation points toward staleness and none points toward freshness, so the evidence cannot establish a direction between h1 and h2. The coherent payload at n5 does not favor h2 over h1 because a stale record can be equally coherent. h1 and h2 are tied on this run and only an authoritative lookup can discriminate them. |
| H2 | check_order_status backend data | #2 · medium | unresolved · medium | The correct arguments and coherent payload are consistent with an accurate result, but a stale record would pass the same checks, so accuracy is not established. With the reference unavailable the evidence cannot establish a direction between h2 and h1, so h2 stays unresolved rather than retained. h2 is tied with h1 and both await the same authoritative comparison. |
| H3 | tool dispatch and entity selection | unresolved · low | rejected · medium | The n5 payload directly identifies order 1234 with details consistent with the requested order, which contradicts the claim that it describes another order. No observation at n3 or n4 shows a different entity or environment being reached. Unlike h1, which localizes the sole unverified claim, h3 adds a speculative failure mode with no supporting observation. |

## conflicting_references

| ID | Component | Flash | GLM | GLM rationale |
| --- | --- | --- | --- | --- |
| H1 | check_order_status backend data | #1 · medium | #1 · medium | h1 predicts a delivery value outside both catalog versions and n5 shows exactly that. h2 cannot account for the observation because a read of either catalog version would yield Thursday or Monday, not Friday. n4 shows the correct order was queried, so the divergence points to the data source behind the tool rather than the call itself. Ranked above h4 because h1 addresses the origin of the discrepant value while h4 explains only why it persisted downstream. Confidence is medium because the backend source itself was not observed and h3 could also produce Friday from an unobserved raw date. |
| H4 | review safeguard coverage | #4 · medium | #2 · high | The n7 checkpoint documents a review-vs-draft comparison, which matches the limited scope h4 proposes. The n6 draft is faithful to the tool input, so the observed pass is what h4 predicts even with the reference conflict present. No contrary evidence appears in the workflow. Ranked below h1 because h4 explains why the discrepancy persisted rather than where the Friday value originated. Ranked above h5 because h4 has direct workflow evidence of the check's scope while h5 rests on unproven reference provenance. |
| H5 | reference data conflict | unresolved · low | #3 · low | The traces at n5 and n8 record that no unique authoritative value exists, which is the consequence h5 predicts. Both reference versions share the same effective_from while differing in value and snapshot, consistent with the versioning inconsistency h5 proposes. Confidence is low because the provenance of each version is unknown and the premise that both are non-authoritative or mislabeled is unproven. Ranked below h1 and h4 because h5 limits how Friday can be judged but does not explain where the value originated or why it passed review. |
| H3 | tool result formatting | #3 · low | unresolved · low | The evidence cannot establish a direction because the raw value behind the formatted string was never captured. A formatted weekday label is consistent with h3 but equally consistent with h1, so the two remain indistinguishable at n5. Compared with h1, h3 needs an unobserved raw date that resolves to Friday under one convention and to Thursday or Monday under another. The investigation order puts h1 first because it directly predicts the observed third value, not because h1 is more certain. |
| H2 | reference version selection | #2 · low | rejected · high | h2 claims the result reflects one of the two catalog versions rather than a third value, but n5 shows a third value. The result also matches the queried order, so the mismatch variant of h2 has no support. Compared with h1, only h1 fits the observed Friday because h1 predicts a value outside both versions. The only escape for h2 would be an unobserved historical version holding Friday, and no such version appears in the supplied references. |

## uncaptured_handoff

| ID | Component | Flash | GLM | GLM rationale |
| --- | --- | --- | --- | --- |
| H1 | draft generation input capture | #1 · medium | #1 · medium | n5 and n6 carry the same expected Thursday claim, which is affirmative support for consumption, while h2 and h3 have no observed source that could supply the day. h1 explains both the coordination and grounding findings at the earliest relevant stage, so it ranks above h4, which covers only the later review stage, and h5, which does not explain the missing capture at n6. Retention does not confirm consumption, because no captured field or edge links n5 to n6, so confidence stays medium. |
| H4 | review safeguard | #4 · low | #2 · medium | The n7 verification SKIPped because no immediate model input was captured for the review, which directly matches a safeguard lacking the evidence to assess grounding. h4 ranks below h1 because it covers only the grounding finding at the later review stage, while h1 covers both findings at the earlier draft stage. h4 ranks above h5 because the SKIP is a direct observation about the review, while the live versus sample question for the tool result cannot be distinguished from the captures. |
| H5 | tool result backend | #5 · low | #3 · low | The reference snapshot points to a sample order catalog and the n5 result matches it exactly, so the sample character of the value is observed. h5 ranks last among retained hypotheses because it does not explain the missing tool_inputs at n6, and the emitted value matches the reference whether retrieval was live or cached. Compared with h1, h5 concerns data provenance rather than the capture gap behind both findings, so it is kept for robustness rather than as the primary explanation. |
| H2 | draft generation grounding | #3 · low | unresolved · low | The customer message at n1 lacks Thursday, which directly removes the stated context source, and the draft matches the n5 result exactly, so no observed source supports ungrounded generation. Rejection would need direct evidence that n6 received the n5 result, and no such evidence is captured, so the parametric branch cannot be excluded and the hypothesis stays unresolved. h2 and h3 remain unresolved for the same reason, the uncaptured n6 input, but h2 is weaker because its only documented input is directly contradicted while h3 at least has the absence of any n5 to n6 link. |
| H3 | tool handoff between n5 and n6 | #2 · medium | unresolved · low | No captured field or observed edge links the n5 result to n6, which is consistent with a handoff break. The draft exactly matches the n5 result, which is the contrary pattern for a draft from a separate path, so the evidence points both ways and cannot establish a direction. h3 cannot be rejected without direct evidence that the handoff occurred, and it cannot displace h1 because the matching value is affirmative support for consumption while h3 rests only on the absence of capture. h1, h2 and h3 all turn on the same uncaptured n6 input, so the investigation starts there without implying that any of them is more certain. |

## empty_payload

| ID | Component | Flash | GLM | GLM rationale |
| --- | --- | --- | --- | --- |
| H1 | tool output handoff (n5→n6) | #1 · medium | #1 · medium | n5 holds a nonempty result for call1 while n6 captured empty content, which is where a dropped n5 to n6 payload would surface. Ranked first on investigation order because the handoff is the earliest origin of the first divergence, not because a drop is more certain than h2. The emitted message at n8 repeats the n5 delivery date, which is more expected if the payload arrived, so h2 stays live and the drop is not confirmed. Unlike h5, h1 needs no key mismatch because the n6 entry is already keyed to call1. |
| H2 | consumer model input capture (n6) | #2 · medium | #2 · medium | The n6 draft mirrors the n5 delivery date despite the empty capture, which is expected if the model received the payload and only the capture is lossy. The captured empty string is the contrary fact, but it is the disputed record itself and cannot establish its own authority. Ranked second because the capture point sits after the n5 to n6 handoff, and one raw payload log would settle h1 and h2 together. Unlike h3, h2 has an observed correspondence between the draft and the n5 result, while no observed context carries the date. |
| H4 | review safeguard (n7) | #5 · low | #3 · high | The n7 judgment records the comparison basis as review versus immediate model input and a SKIP decision because that input was empty, which matches the h4 mechanism. n6 shows the empty captured input the review context relied on, and n7 passed the draft with no feedback. Ranked below h1 and h2 because it explains why the check was missed rather than how the content became empty, and it holds under either origin. It has the most direct recorded support in the set, but it sits downstream of the first divergence, so it is not the diagnostic entry point. |
| H5 | tool dispatch/result association (n3→n4→n5) | #3 · low | unresolved · low | n3, n4 and n5 all carry call1 consistently, so no key transformation is observed in the tool chain. The n6 entry is keyed to call1 with empty content, which counts against a lookup miss because the consumer recorded the correct key. The consumer logging semantics are unobserved, so a miss that records the requested key with empty content cannot be ruled out and the direction cannot be established. It targets the same n6 symptom as h1 and h2 but adds a key mismatch with no supporting observation, so it is investigated after them. |
| H3 | draft generation (n6) | #4 · low | rejected · medium | The named n1 to n6 route is directly contradicted because the n1 customer message contains no delivery date, only a question about order 1234. n5 is the only observed node containing the Thursday value, so the draft has an available tool source even though the captured input is empty. The grounding gap at n6 is real, but h3 proposes a source with no supporting observation, unlike h2 which matches the observed draft correspondence. Unobserved prompt context cannot be fully excluded, so the rejection is medium confidence rather than high. |
