# Layer 3 · Step 1 — Backward tracing

Run from the repository root with the existing environment and fresh output prefixes.

```sh
g=execution_graph/retail-store/parlant-data/benchmark-02/graphs
execution_graph/.venv/bin/python -m root_cause_inference.tracing \
  "$g/cases.json" "$g/step4-assessments.jsonl" "$g/layer3-step1"
execution_graph/.venv/bin/python -m root_cause_inference.tracing \
  "$g/step3-variant-cases.json" "$g/step4-variants.jsonl" "$g/layer3-step1-variants"
execution_graph/.venv/bin/python -m pytest -q root_cause_inference
```

The tracer uses saved Layer 2 judgments and captured edges. It makes no model calls
and reads no private key. Both JSONL and formatted JSON contain the same records.
A turn with invalid evidence has an evaluation error. A clean turn has no traces.

- Each failure, evidence gap and incorrect or unverified reply is a separate
  trace. A corrected draft remains a symptom even after successful recovery.
- `upstream_nodes` lists the endpoint and its ancestors in reverse topological
  order. Parallel branches need not be consecutive. `backward_paths` gives one
  shortest route per earliest divergence. The edge list preserves other observed
  routes and edge kinds in the original execution direction.
- `first_divergences` contains finding IDs. Look them up in `divergences` for the
  original check, expected and observed values, citations and earliest observation.
  Multiple independent branches can each have a first discrepancy. For tool
  arguments, walk earlier request edges only while the call ID, tool and entire
  argument object match uniquely. Missing or ambiguous links stop the walk.
- `checkpoints` records downstream review decisions. A passed local check
  does not imply that a reviewer could verify an upstream fact. The routing edge
  identifies a related call and input. Compare their payloads separately.
- A gap cannot establish a divergence. Consult the original blinded turn for
  references and any evidence outside the selected subgraph. Missing edges are
  never inferred from timestamps. Current coverage follows the retail export
  and its Layer 2 check IDs. Cyclic graphs are rejected.

Step 1 localizes observed deviations. Competing explanations, suspected causal
edges and hypothesis ranking belong to Steps 2–4.
