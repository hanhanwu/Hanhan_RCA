# Layer 3 — Root cause inference

## Step 1 — Backward tracing

Run from the repository root with the existing environment and fresh output prefixes.
The first command uses the five benchmark cases. The second requires four
additional evidence variants. Steps 3 and 4 load both sets together.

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
  "$g" "$g/layer3-step3.jsonl" --export "$g/unranked-demo"
```

## Step 4 — Ranked hypotheses and evidence

Open the [ranked graph](demo/index.html), select a scenario and follow **Ranking JSON**.
Turn off **Rankings** to see the Step 3 overlay. Select a hypothesis for reasons,
source nodes, information gaps and a proposed test. The ranking JSON includes observations in workflow order.

The published rankings come from DeepSeek via DeepInfra. The blinded model ledger
lives in `parlant-data/benchmark-02/graphs/layer3-step4-model.jsonl` under the retail store.
The [earlier local review](layer3-step4.jsonl) is retained exclusively for the
[comparison](RANKING_COMPARISON.md). Production of the ranked exports and Layer 4
requires matching model results for every case. Neither path falls back to the earlier review.

- Each hypothesis appears once with all linked finding IDs. The model
  assigns consecutive priorities across the whole scenario. Validation
  rejects duplicate or missing ranks and unknown workflow evidence.
- Diagnostic priority sets the investigation order using causal relevance, timing,
  coverage, counterevidence and uncertainty. Explain why one hypothesis merits
  investigation before another.
- Unresolved alternatives remain open. Direct contradictions lead to rejection.
  Both remain visible without a numeric rank. Confidence is qualitative.
- The baseline has no findings and skips inference.

### Generate rankings and rebuild reports

From the repository root, run the following command to rank new or unfinished cases.
It sends blinded workflows, references, traces and hypotheses to the configured DeepInfra
model. Invalid output may trigger two additional paid attempts per case. Each completed
row records its input digest, elapsed time and usage for each attempt. Resume checks
the evidence, model and prompt before reusing a row. Archive the existing local ledger
first if you need a completely fresh run.

```sh
g=execution_graph/retail-store/parlant-data/benchmark-02/graphs
execution_graph/.venv/bin/python -m root_cause_inference.ranking "$g" "$g/layer3-step4-model.jsonl" --resume
```

Rebuild HTML, JSON, the [plan summary](../CONTEXT/PLAN_V1.md), comparison tables and PNG previews offline. The comparison command alone uses
the historical assessments. The PNG command requires Node.js and Chrome.

```sh
g=execution_graph/retail-store/parlant-data/benchmark-02/graphs
execution_graph/.venv/bin/python -m root_cause_inference.causal_graph \
  "$g" "$g/layer3-step3.jsonl" --rankings "$g/layer3-step4-model.jsonl" \
  --export root_cause_inference/demo
execution_graph/.venv/bin/python -m root_cause_inference.ranking_report
execution_graph/.venv/bin/python -m root_cause_inference.compare_rankings
node corrective_action/previews.mjs --rankings
```

Then [rebuild Layer 4](../corrective_action/README.md). Changed ranking evidence changes
the cache keys for downstream decisions. Use `--live` for missing model responses.
