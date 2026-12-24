# Layer 5

[Open the reports](../corrective_action/reports/index.html) · [Benchmark results](RESULTS.md)

Run from the repository root with the local benchmark bundle and Layer 4 model trials.

```sh
execution_graph/.venv/bin/python -m resolution_verification
execution_graph/.venv/bin/python -m corrective_action.visual --previews
```

For new explanations add `--live` to the first command. This sends blinded trial outcomes, operations, evidence gaps and check summaries to DeepInfra using LLM_MODEL. Paid responses are cached under benchmark-02/layer5 alongside verification.json. Python restricts the model to eligible operations and evaluates the observed paths. Review the wording separately. The model cannot change the score.

## Next experiment

The first command also compiles the accepted Layer 4 next experiment and recommended solution through DeepSeek. New specifications require `--live` and incur charges. The local layer4/next-experiments.json contains the source, requested environment, operations, inputs, minimum run count, variation and pass conditions. The renderer rejects a stale handoff.

The CLI registers only the catalog simulation. It does not run generated code. A trusted integration can supply additional environment runners through `run(runners=...)`. Each yields run IDs, inputs, applied operations and observed versus expected values for every check. Unsupported environments stay pending. The eight actual-agent requests and one versioned lookup request still need those integrations. No simulation satisfies them.

## Verify resolution

Compare each saved version 1 trial against its control and the source graph. Check the order reference, dependency path, intermediate changes, findings and final reply. A verified repair changes the target, removes its finding and succeeds. A reviewer catching a bad draft earns mitigation credit. A combined repair earns credit only for exercised changes. A passing control with identical behavior earns no new credit. Missing evidence blocks verification. The ledger retains partial improvements, unsupported proposals and trial references.

## Iterative follow-ups

For each successful single change, DeepSeek can select a new test that repeats the discrepancy on other orders. Each decision receives the original paths, requested test status, previous decisions and measured results. Python runs both paths with identical candidate inputs. A change must affect the target, remove its finding and deliver the correct reply. A reviewer must trigger a retry. Tests stop when the options run out, a selection repeats or the budget is reached. Set `--limit` to 0–10 follow-ups per case (default 3).

The summary favors a repair over a mitigation, then fewer changes. A measured regression or failed follow-up removes a candidate from consideration. The original incident score remains separate. The model condenses the Layer 4 causal assessment and uncertainty. Its wording does not establish internal causes. Expand **View all experiments and results** to inspect every comparison.

## Check regressions

Test each distinct configuration once on each eligible case. Reuse matching trials. Two additional clean orders use the fixture catalog, including relative dates. Compare lookup, draft, review, retry and reply. Passing means no new failure. The per-correction reports exclude the incident itself. Cases without corrections show incoming checks. The matrix includes both directions once per cell.

The private key is opened after inference. Component support requires a linked, supported hypothesis and an isolated intervention removing the expected origin. Fix credit requires the expected origin to be corrected and the task to succeed. The failed reviewer is scored separately as a safeguard. The benchmark shares data with the fixture and cannot establish production reliability.
