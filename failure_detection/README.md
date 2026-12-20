# Layer 2 contracts

[DetectionResult](schemas.py) describes a single turn. It groups expectations, findings
and a task assessment. Expectation extraction runs independently. Detection and task assessment are pending.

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

Each JSONL row contains the opaque case ID, configured model, elapsed seconds,
provider token counts and estimated cost when available, plus either validated
expectations or an evaluation_error. Check for errors before consuming rows.
Validate citations against the filtered input. Review whether each cited field
supports the claim separately. Only join the private key after evaluation.

For uncertainty checks, use separate copies of a blinded turn. Replace the
lookup with unavailable and an empty references list, then with conflicting
and two distinct snapshots for the same key with different values. Check
that neither run selects an authoritative value and both conflicting sources
are cited. Keep these checks separate from the five benchmark scores.
