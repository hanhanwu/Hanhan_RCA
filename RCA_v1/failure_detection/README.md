# Layer 2 contracts

[DetectionResult](schemas.py) describes a single turn. It groups expectations, judgments, findings
and a task assessment. Expectation extraction runs independently. Detection consumes its validated output. Task assessment adds two independently explained verdicts.

Use one entry from the [blinded graph input](../execution_graph/retail-store/README.md#five-case-blinded-benchmark)
as `case`. Keep the private answer key and source traces outside the evaluator.

```python
from failure_detection.schemas import DetectionResult

result = DetectionResult.model_validate_json(payload)
result.validate_evidence(case)
prediction = result.prediction(case)
```

Parsing checks IDs, category names and consistency between records. Citation validation
needs the case itself and runs again when producing a prediction. It verifies that a
record exists. Whether the record supports the claim is a detector responsibility.
The benchmark exporter checks private labels in text. The schemas reject extra fields
and check nested JSON for private metadata keys.

## Evidence and uncertainty

- Cite a node by local ID and optionally a path such as `tool_inputs[0].content`.
  An empty string is observable. Omit a citation to a missing field and describe the
  gap in `missing_information`.
- Cite an edge by `from_id`, `to_id` and `kind`. External references use the scoped
  key, version and snapshot from the turn's reference lookup.
- Use `unavailable` or `conflicting` when an expectation cannot be established. Leave
  its expected value unset. Preserve any available observations and contradictory
  evidence in an `unresolved` finding.
- A recovered task retains the detected failure and cites the correction. A correct
  reply alone cannot establish recovery. Answer correctness may be null.
- Benchmark predictions contain `correct`, `outcome` and a sorted list of unique
  detected categories in `faults`. Unresolved findings stay in the full result.

## Tests

Run from the repository root with the existing Python environment.

```sh
execution_graph/.venv/bin/python -m pytest -q failure_detection
```

For a separate environment install [requirements.txt](requirements.txt) and pytest.

## Extract expectations

Set `DEEPINFRA_API_KEY` and `LLM_MODEL` in the environment or the repository or
retail-store `.env`. Run from the repository root with a fresh output path.

```sh
benchmark=execution_graph/retail-store/parlant-data/benchmark-02
execution_graph/.venv/bin/python -m failure_detection.expectations \
  "$benchmark/graphs/cases.json" "$benchmark/graphs/expectations.jsonl"
```

Use the blinded export only. The exporter screens private labels in text. Each
turn makes one paid request with selected request and rule nodes and the
time-scoped reference lookup. The current retail export supplies a customer
message and a lookup. It has no explicit tool contracts or state rules.
The model receives no case ID, reply, tool observations, drafts or reviews.

Both stages save JSONL and a matching formatted JSON array. Each JSONL row contains the opaque case ID, configured model, elapsed seconds,
provider token counts and estimated cost when available, plus either validated
expectations or an evaluation_error. Check for errors before consuming rows.
Validate citations against the filtered input. Review whether each cited field
supports the claim separately. Only join the private key after evaluation.

For uncertainty checks, use separate copies of a blinded turn. Replace the
lookup with unavailable and an empty references list, then with conflicting
and two distinct snapshots for the same key with different values. Check
that neither run selects an authoritative value and both conflicting sources
are cited. Keep these checks separate from the five benchmark scores.

## Detect failures

Run from the repository root. Supply the blinded graph export and the matching
Step 2 JSONL from the same export. Use a fresh output prefix for each run.

```sh
graphs=execution_graph/retail-store/parlant-data/benchmark-02/graphs
execution_graph/.venv/bin/python -m failure_detection.detection \
  "$graphs/cases.json" "$graphs/expectations.jsonl" "$graphs/step3-judgments"
```

The command produces JSONL and an indented `.pretty.json` array. Case IDs must
match exactly once. Each valid input gets one paid request. Check `evaluation_error`
before consuming a row. Older rows remain readable with ExpectationSet and
FindingSet. Rerun Step 2 before detection if the old rows lack explanations.

### Inspect judgments

Step 2 requires a justification and confidence for each expectation. Review
`evidence_refs`, `contradictory_evidence` and `missing_information` alongside
the explanation. Confidence describes the model's assessment, with no calibration.

Step 3 indexes observed calls, results, draft inputs, drafts and reviews by
node ID. Missing or empty draft inputs also require accuracy and grounding
checks. The inventory checks coverage of these captured boundaries. The model
can add judgments for other obligations. Every judgment carries a comparison
basis, local target, observation, decision, justification, confidence and citations.
A local target may differ from the task expectation when an upstream fact is wrong.

| Decision | Meaning | Saved finding |
| --- | --- | --- |
| PASS | Evidence supports compliance | None |
| SKIP | Comparison does not apply | None |
| FAIL | Evidence establishes a discrepancy | detected |
| GAP | Evidence is insufficient or conflicting | unresolved |

The model chooses the decision. Python projects findings from FAIL and GAP
and verifies their links by `judgment_id`. A finding retains the linked task
expectation's value. Inspect its judgment for the local comparison values.
The full result keeps PASS and SKIP records even when findings are empty.
Neither stage determines overall task success.

For separate uncertainty trials, copy a turn with an incorrect tool result and
use the two Step 2 reference variants with their matching expectations. For
handoff trials, copy a clean turn and reuse its Step 2 expectations. In one copy
remove the downstream tool_inputs field and tool_output_to_model edge. In another
set the captured tool input content to an empty string. Give each copy a unique
opaque ID in both files and run the same command with the variant paths.
Keep the private answer key outside this process. Compare detected category sets
per turn only after evaluation. Inspect field support separately from citation
resolution. These checks do not measure task outcomes or establish causation.

## Assess the task

Use the same blinded export and the complete Step 3 JSONL. Choose a new prefix
for each run. The first command reads the detection output above. The second requires a
separate variant export and its matching judgments. Skip it when running only
the five benchmark cases. Each stage reserves both output files before making
requests. Choose a fresh prefix if either file already exists.

```sh
graphs=execution_graph/retail-store/parlant-data/benchmark-02/graphs
execution_graph/.venv/bin/python -m failure_detection.assessment \
  "$graphs/cases.json" "$graphs/step3-judgments.jsonl" "$graphs/step4-assessments"
execution_graph/.venv/bin/python -m failure_detection.assessment \
  "$graphs/step3-variant-cases.json" "$graphs/step3-judgments-variants.jsonl" "$graphs/step4-variants"
```

One DeepInfra request per valid turn returns only an assessment. Python joins
it to the original expectations, judgments and findings. The JSONL and formatted
JSON array include model, usage and elapsed seconds. An `evaluation_error` row
has no verdict. Keep it separate from a valid unresolved assessment.

Read `assessment.answer_correct` alongside `assessment.answer` for the independent
comparison of the emitted reply with user intent and authoritative facts. Null
means correctness could not be established. Read `assessment.outcome` alongside
`assessment.execution` for execution quality. Each explanation records its basis,
confidence, supporting and opposing citations, relevant IDs and gaps.

| Outcome | Interpretation |
| --- | --- |
| successful | Requirements satisfied without detected failures or material uncertainty |
| recovered | An observed error was corrected before a correct reply |
| degraded | A useful result with a confirmed defect still present |
| failed | A material requirement was violated |
| unresolved | Missing or conflicting evidence prevents a verdict |

Inspect `recovery_evidence` for the error, intervention, corrected attempt and
final reply. Validation checks record existence and links. Review semantic
support independently. The private key is only used after inference.

## Evaluate the frozen pipeline

Read the [scoring protocol](EVALUATION.md) before starting. The first command
below makes up to 180 paid calls with six concurrent turns. Choose a fresh output
directory. Set `REVIEWER_MODEL` to a DeepInfra model ID to use a different model
for explanation review. It defaults to `LLM_MODEL`. The second command runs offline
and is safe to repeat on a completed export.

```sh
benchmark=execution_graph/retail-store/parlant-data/benchmark-02
output="$benchmark/step5"
execution_graph/.venv/bin/python -m failure_detection.evaluation "$benchmark/graphs" "$output"
PYTHONPATH=execution_graph/retail-store execution_graph/.venv/bin/python \
  -m tests.blinded_benchmark --score-trials "$benchmark" "$output"
```

The blinded runner writes `manifest.json` and `runs.jsonl`. Scoring verifies
the graph file hashes, revalidates stored judgments, citations and verdicts,
checks upstream records for changes and joins the private targets. It writes
`run-1.pretty.json` through `run-5.pretty.json`, plus `private/report.md` and
`private/report.json`. Keep the private reports and key out of future model inputs.
The rubric uses local IDs for this fixture. Revisit those IDs and the evidence
conditions before evaluating a different export. Review calls are separate from
assessment calls and cannot change the agent verdicts.
