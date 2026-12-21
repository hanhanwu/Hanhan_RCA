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

## Step 2 — Competing explanations

Use the same blinded graph, Step 4 assessment and saved Step 1 trace. Configure
DeepInfra as described in the [Layer 2 README](../failure_detection/README.md#extract-expectations).
Choose fresh output prefixes. Each command writes JSONL and formatted JSON.

```sh
g=execution_graph/retail-store/parlant-data/benchmark-02/graphs
execution_graph/.venv/bin/python -m root_cause_inference.hypotheses \
  "$g/cases.json" "$g/step4-assessments.jsonl" "$g/layer3-step1.jsonl" "$g/layer3-step2"
execution_graph/.venv/bin/python -m root_cause_inference.hypotheses \
  "$g/step3-variant-cases.json" "$g/step4-variants.jsonl" "$g/layer3-step1-variants.jsonl" "$g/layer3-step2-variants"
```

The runner rebuilds each trace and checks that it matches the input. A successful
turn without symptoms returns `no_symptoms` locally. Each other valid turn makes
one model call, including recovered failures and unresolved evidence gaps.
The model sees no private key, case ID or scoring report.

Read each hypothesis together with its explanation, supporting and opposing
citations, missing information and links to the original findings. Order carries
no priority. An alternative can be contradicted by the available evidence. A
gap may admit benign explanations. Candidate mechanisms remain conjectures.

The validator requires two or more distinct claims per finding, resolves citations
against that turn's graph and catalog, and rejects duplicate IDs and normalized
claim text. Semantic overlap and evidentiary relevance still require review.
Invalid output is recorded as `evaluation_error` and the command exits nonzero.

## Step 3 — Suspected causal relationships

Open [the combined viewer](demo/index.html) in a browser. All assets are inline.
Each scenario also has a standalone HTML file, a PNG preview and a JSON graph in
`demo/`. Choose a case, click a node to inspect its evidence, toggle hypotheses,
drag the background to pan, and use the wheel or zoom buttons. Escape closes
the inspector. The full workflow stays visible, including retries. A missing
handoff edge remains disconnected even when the nodes are adjacent.

The separate NetworkX multigraph preserves all observed nodes and edges.
Blue blocks show the captured records. Solid arrows show observed dependencies.
Dashed arrows link unranked alternatives to the steps they may explain, or
an incorrect reply to its assessed symptom. Each hypothesis keeps its original
text and citations. Proposed links carry their own justification and evidence
IDs. A review hypothesis targeting a checkpoint that caught the discrepancy
is displayed as recovery. These labels do not establish causal effects.

The first command makes one paid call per affected or uncertain turn. Use
a fresh mapping path. The second command reuses saved mappings offline, joins
scenario names from the private key and writes HTML and JSON. PNG previews
are snapshots of the standalone pages taken in Chrome.

```sh
g=execution_graph/retail-store/parlant-data/benchmark-02/graphs
execution_graph/.venv/bin/python -m root_cause_inference.causal_graph \
  "$g" "$g/layer3-step3.jsonl"
execution_graph/.venv/bin/python -m root_cause_inference.causal_graph \
  "$g" "$g/layer3-step3.jsonl" --export root_cause_inference/demo
```
