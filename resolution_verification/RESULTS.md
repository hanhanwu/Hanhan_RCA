# Fixture verification

Only the three failed cases enter the fix score.

| Case | Origin supported | Verified fix | Separate mitigation |
| --- | --- | --- | --- |
| [wrong_draft](../corrective_action/reports/wrong_draft.html#verification) | Yes | Yes | Yes |
| [wrong_order](../corrective_action/reports/wrong_order.html#verification) | Yes | Yes | No |
| [wrong_backend_result](../corrective_action/reports/wrong_backend_result.html#verification) | Yes | Yes | No |

## Layer 4 next experiments

| Case | Requested environment | Result |
| --- | --- | --- |
| [baseline](../corrective_action/reports/baseline.html#verification) | agent | Pending |
| [wrong_draft](../corrective_action/reports/wrong_draft.html#verification) | agent | Pending |
| [wrong_order](../corrective_action/reports/wrong_order.html#verification) | agent | Pending |
| [review_recovery](../corrective_action/reports/review_recovery.html#verification) | agent | Pending |
| [wrong_backend_result](../corrective_action/reports/wrong_backend_result.html#verification) | agent | Pending |
| [missing_reference](../corrective_action/reports/missing_reference.html#verification) | agent | Pending |
| [conflicting_references](../corrective_action/reports/conflicting_references.html#verification) | versioned lookup | Pending |
| [uncaptured_handoff](../corrective_action/reports/uncaptured_handoff.html#verification) | agent | Pending |
| [empty_payload](../corrective_action/reports/empty_payload.html#verification) | agent | Pending |

## Additional simulations

Each test introduces a mismatch on two other orders and compares both paths.

| Case | Correction | Passed | Failed | Inconclusive |
| --- | --- | ---: | ---: | ---: |
| wrong_draft | Compare the draft date with the tool date and request regeneration on mismatch. | 2 | 0 | 0 |
| wrong_draft | Render the estimate directly from the structured tool result. | 2 | 0 | 0 |
| wrong_order | Extract the order number from the current request before dispatch. | 2 | 0 | 0 |
| review_recovery | Render the estimate directly from the structured tool result. | 2 | 0 | 0 |
| wrong_backend_result | Bypass the cached estimate and read the customer’s fixture catalog entry. | 2 | 0 | 0 |

## Regression matrix

Each row includes the incident trials reused from Layer 4. A pass means no new error.

| Case | Passed | Failed | Skipped | Inconclusive | Existing errors left |
| --- | ---: | ---: | ---: | ---: | ---: |
| [baseline](../corrective_action/reports/baseline.html#verification) | 5 | 0 | 0 | 0 | 0 |
| [wrong_draft](../corrective_action/reports/wrong_draft.html#verification) | 5 | 0 | 0 | 0 | 2 |
| [wrong_order](../corrective_action/reports/wrong_order.html#verification) | 5 | 0 | 0 | 0 | 4 |
| [review_recovery](../corrective_action/reports/review_recovery.html#verification) | 5 | 0 | 0 | 0 | 0 |
| [wrong_backend_result](../corrective_action/reports/wrong_backend_result.html#verification) | 5 | 0 | 0 | 0 | 4 |
| [missing_reference](../corrective_action/reports/missing_reference.html#verification) | 0 | 0 | 5 | 0 | 0 |
| [conflicting_references](../corrective_action/reports/conflicting_references.html#verification) | 0 | 0 | 5 | 0 | 0 |
| [uncaptured_handoff](../corrective_action/reports/uncaptured_handoff.html#verification) | 0 | 0 | 5 | 0 | 0 |
| [empty_payload](../corrective_action/reports/empty_payload.html#verification) | 0 | 0 | 5 | 0 | 0 |
| Order 5678 | 5 | 0 | 0 | 0 | 0 |
| Order 9012 | 5 | 0 | 0 | 0 | 0 |
