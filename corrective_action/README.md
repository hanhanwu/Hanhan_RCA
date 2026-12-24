# Layer 4 retail experiments

[Open the nine visual reports](reports/index.html) · [Example preview](reports/wrong_draft.png)

Each report compares the original execution with the fixture, then separates observations from suggested causes. Each report closes with the recommended solution, remaining uncertainty and next experiment. The graph explains each correction in plain language. A blue outline marks the step where the change was applied. Hypotheses that share an experiment identify the same test. Untested hypotheses include a brief reason. The [full report](MODEL_RESULTS.md) keeps the reasons, evidence IDs and follow-up checks. Hover over a hypothesis to read the original wording.

[LLM investigations](MODEL_RESULTS.md) · [Compare methods](COMPARISON.md) · [Rule baseline](RESULTS.md)

## Local run data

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

## What the trials establish

1. **Propose.** Join Layer 2 findings and assessments with the validated Layer 3 traces, mappings and local rankings by case ID. The offline rule baseline matches finding categories and ranked causal roles to versioned operations. The LLM independently chooses from the same executable operations. Labels enter only after experimentation.
2. **Execute.** The [fixture](../execution_graph/retail-store/experiments/fixture.py) models one customer and one lookup. It seeds selection, a simulated cache, a free-text date candidate and review behavior from observations. The structured formatter follows the lookup. A reviewer can request one grounded retry. Corrections change component behavior without access to the scoring reference. The independent assessment compares the order and reply to the user request and reference snapshot.
3. **Compare.** Match ordered operations by role and attempt after checking tool identity and observed dependencies. Compare only order identifiers, delivery estimates and review decisions. The control must reproduce those values. Missing evidence blocks testing. A dash in a complete comparison means that the operation did not run. Trial node IDs are local to each trial.
4. **Attribute.** Compare isolated changes first. The ledger links each trial to its case, proposal keys and version, original and observed nodes, finding changes, criteria, timing and cost. For successful combinations, inspect the result without each change. A shared prediction leaves alternative mechanisms unresolved. Layer 3 rejections retain their original basis.

## Limits

The fixture assumes a faithful formatter when the original values agree and models the recorded rejection as a date check. Other mechanisms could produce the same observations. The benchmark snapshot and local catalog share the same underlying retail data. A refreshed read shows the effect of bypassing a divergent value without identifying the original storage defect. This is a projected single-path comparison. Parallel tools, arbitrary branching, live model variability, full replay, and Layer 5 cross-case regression verification remain outside these results.


## Rebuild the visual reports

The LLM writes the headline, hypothesis labels, checks, observations, causal explanation, recommended solution, remaining uncertainty and next experiment for each incident. Python renders the recorded paths, checks original node IDs, trial outcomes, tested operations and hypothesis statuses, and escapes generated text. These checks cannot prove every sentence is accurate.

Run the command below from the repository root for offline regeneration. Add `--live` to generate missing reports with DeepInfra. Each new case sends the original workflow, references, trial results and validated hypotheses to the configured provider. One validation retry is allowed. These calls incur charges. The report index reuses accepted responses when the evidence, prompt and response schema are unchanged.

The renderer expects a matching Layer 3 workflow export for each ledger entry and the existing retail workflow structure. The PNG exporter requires Node.js and Chrome. Set `CHROME` to the executable path outside the default macOS installation.

```sh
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
