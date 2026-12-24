# Layer 4 retail experiments

[Open the nine visual reports](reports/index.html) · [Example preview](reports/wrong_draft.png)

Each report compares the original execution with the fixture, then separates observations from suggested causes. Each report closes with the recommended solution, remaining uncertainty and next experiment. The graph explains each correction in plain language. A blue outline marks the step where the change was applied. Hypotheses that share an experiment identify the same test. Untested hypotheses include a brief reason. The [full report](MODEL_RESULTS.md) keeps the reasons, evidence IDs and follow-up checks. Hover over a hypothesis to read the original wording.

[LLM investigations](MODEL_RESULTS.md) · [Compare methods](COMPARISON.md) · [Rule baseline](RESULTS.md)

## Local run data

Both the rules and the model use [validated Layer 3 rankings](../root_cause_inference/README.md#generate-rankings-and-rebuild-reports) from `graphs/layer3-step4-model.jsonl`. Missing, stale or manually assessed rankings stop the run before inference.

The Git-ignored directory `execution_graph/retail-store/parlant-data/benchmark-02/layer4/` holds the rule ledger (`trials.json`), model ledger (`model-trials.json`) and raw response cache (`responses.jsonl`). The reporting stage stores its own raw replies in `report-responses.jsonl` and maps each evidence digest to an accepted response in `report-index.json`. Keep these with the matching benchmark graphs and private key file. Published HTML, PNG and Markdown reports remain readable without them.

Run `execution_graph/.venv/bin/python -m pytest -q corrective_action` to test with the small synthetic fixture under `corrective_action/tests/`. Integration checks also run when their local files are present.

The LLM prioritizes operations, links hypotheses to observed nodes and proposes tests. For cases with hypotheses, a separate design review accounts for every hypothesis before the fixture runs. The attribution call then interprets the recorded trial outcomes. Python controls execution, scores the advertised operation and validates citations. Unsupported contributions revert to unresolved. The model can recommend operations outside the fixture. These remain untested. The comparison is descriptive and does not select a winner automatically.

From the repository root with the execution graph environment and local benchmark-02 bundle available, run

```sh
execution_graph/.venv/bin/python -m corrective_action.report
execution_graph/.venv/bin/python -m corrective_action.model
execution_graph/.venv/bin/python -m pytest -q corrective_action
```

The report command refreshes the JSON and Markdown. Timing varies. The saved outputs are readable without the local bundle. The model command defaults to offline replay of the local response cache. The file includes two superseded interpretations. A hash identifies the prompt, schema and evidence. The trial ledger links the responses in use.

Adding `--live` to the model command sends missing requests to DeepInfra using the shared .env configuration. This incurs inference charges and shares blinded workflows, references, findings, rankings, proposed changes and trial observations with the provider. Private labels are joined locally after evaluation. Preserve the existing response file separately before starting a fresh run. A missing cache entry during offline replay or an invalid citation stops generation without substituting a rule decision.

## Experiment records and comparison rules

### Design targeted corrections

**Inputs.** Join blinded records by case ID. Reuse [Layer 3 traces, hypotheses, mappings and rankings](../root_cause_inference/README.md) and [Layer 2 assessments](../failure_detection/README.md#assess-the-task). Keep the original evidence immutable. Keep scenario labels, injected faults, private targets, and labeled demo exports out of correction selection.

The rule baseline matches finding categories and ranked causal roles to versioned operations. The LLM independently selects from the same operations and can propose additional tests. Record the predicted change and success criteria before running each trial.

### Test corrections and compare execution steps

**Execution.** Start with a targeted correction in an isolated fixture or representative environment. Full replay is outside Iteration 1. Record the comparison basis, changed and uncontrolled conditions, and any differences from the incident. Allow downstream components to respond naturally. Never substitute an expected intermediate value or final answer as a fix.

The [retail fixture](../execution_graph/retail-store/experiments/fixture.py) models one customer and one lookup. It uses the original observations to initialize order selection, a simulated cache, a draft date and review behavior. The reviewer can request one retry. Only the evaluator uses the scoring reference to check the order and reply.

**Trial record.** Save a trial ID, case ID, correction IDs and versions, comparison references, predicted effects, observed graph and assessment references, and actual intermediate and final outcomes. Keep trial counts, cost, latency, errors, and limitations. Distinguish a failed task from an invalid experiment or unavailable evidence. Repeat variable trials when needed and report mixed outcomes.

**Step comparison.** Align operations by role, tool or component, dependencies, and attempt. Local node IDs and timestamps alone cannot establish correspondence across runs. Cite nodes from both graphs where available. Mark unchanged, changed, added, removed, and ambiguous steps. Distinguish missing capture from confirmed absence. Identify the earliest meaningful change on each affected path, downstream effects, and eliminated, remaining, or new findings.

The current fixture compares order identifiers, delivery estimates and review decisions. The control must reproduce those values. Missing evidence blocks testing. A dash in a complete comparison means the operation did not run.

### Determine causal contributions

**Attribution.** Link each conclusion to specific trials and step differences. Classify hypotheses as supported, contradicted, or unresolved under the tested conditions. A failed correction alone cannot disprove a hypothesis. A successful correction can support several explanations without distinguishing them. Preserve competing explanations when the evidence cannot separate them.

Compare isolated changes first. For successful combinations, inspect the result after removing each change. Keep the original evidence for any hypothesis rejected in Layer 3.

**Unresolved cases.** Record attempted corrections, residual failures, suspected gaps, the earlier layer that might supply each missing observation, and the next useful check. Leave the reason unknown when appropriate. Stop here for Iteration 1 without automatically reopening earlier layers.

## Limits

The fixture assumes a faithful formatter when the original values agree and models the recorded rejection as a date check. Other mechanisms could produce the same observations. The benchmark snapshot and local catalog share the same underlying retail data. A refreshed read shows the effect of bypassing a divergent value without identifying the original storage defect. This is a projected single-path comparison. Parallel tools, arbitrary branching, live model variability and full replay remain outside these results. [Layer 5](../resolution_verification/README.md) checks cross-case regressions in the fixture.


## Rebuild the visual reports

The LLM writes the headline, hypothesis labels, checks, observations, causal explanation, recommended solution, remaining uncertainty and next experiment for each incident. Python renders the recorded paths, checks original node IDs, trial outcomes, tested operations and hypothesis statuses, and escapes generated text. These checks cannot prove every sentence is accurate.

Run the command below from the repository root for offline regeneration. Add `--live` to generate missing reports with DeepInfra. Each new case sends the original workflow, references, trial results and validated hypotheses to the configured provider. One validation retry is allowed. These calls incur charges. The report index reuses accepted responses when the evidence, prompt and response schema are unchanged.

The renderer expects a matching Layer 3 workflow export for each ledger entry and the existing retail workflow structure. The PNG exporter requires Node.js and Chrome. Set `CHROME` to the executable path outside the default macOS installation.

```sh
execution_graph/.venv/bin/python -m resolution_verification
execution_graph/.venv/bin/python -m corrective_action.visual --previews
```

## Investigation decisions

Each hypothesis has one decision. The decision describes investigation coverage. The separate causal verdict describes the evidence for the explanation.

| Decision | Meaning |
| --- | --- |
| Tested | A valid individual trial ran for a linked correction. Several hypotheses can share one trial and remain unresolved. |
| Testable but deferred | An available correction matches the finding and causal role, but the model explains why it was deferred. |
| Missing evidence | The model identifies a missing observation needed to distinguish explanations. |
| Unsupported by environment | The simulation cannot perform the necessary test. |
| Contradicted by evidence | The earlier ranking already rejected the hypothesis based on counterevidence. |

The model supplies the rationale, original workflow node IDs and a follow-up check. Python validates coverage and links the actual trial IDs. A missing or invalid individual trial blocks publication of a planned test as tested. The baseline has no hypotheses and skips this review.
