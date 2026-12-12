# Agentic system root cause analysis

## Layer 1 — Execution graph

**Input** — One agent run, including the user request, system instructions, available execution events, and final output.

**Output** — A directed graph of the run. Nodes represent individual events and preserve their inputs, outputs, and available metadata. Edges capture observed dependencies, handoffs, timing, retries, and feedback. These relationships alone do not establish causality.

### Implementation steps

1. **Set up Parlant** — Install Parlant and run an example locally.
2. **Configure a customer service agent** — Enable RAG, memory, tool calling, and response verification.
3. **Implement runtime tracing** — Use OpenTelemetry and Parlant hooks to capture the following data during each run.
   - LLM inputs and outputs
   - Tool calls, arguments, and responses
   - Retrieved documents
   - Memory reads and writes
   - Agent interactions
   - Verification results and retries
   - Execution timestamps, latency, token usage, and errors
   - Trace IDs, span IDs, and parent-child relationships
4. **Standardize collected data** — Define schemas for executions, nodes, and edges.
5. **Build execution graphs** — Convert runtime traces into graphs of observed dependencies using NetworkX.
6. **Store collected data** — Save raw traces as JSONL and execution graphs as JSON.
7. **Visualize execution graphs** — Enable interactive inspection of nodes, edges, and their metadata.
8. **Run sample scenarios** — Collect traces of successful runs, failed runs, and runs where the agent recovers from an error.

## Layer 2 — Semantic failure understanding

**Input** — The Layer 1 graph and any available criteria for judging the run, such as user constraints, tool specifications, or an expected answer.

**Output** — Findings linked to the relevant graph nodes. Each finding describes the expected and observed behavior, the evidence, and whether it supports or rules out a suspected failure or leaves it unresolved.

| Category | Example symptom |
| --- | --- |
| Planning | A required subtask is missing from the plan. |
| Instruction | An action violates a user constraint. |
| Retrieval | A retrieved document is irrelevant or outdated. |
| Memory | An agent uses stale context. |
| Reasoning | A conclusion contradicts the available evidence. |
| Tool selection | The selected tool cannot perform the requested operation. |
| Tool argument | A parameter conflicts with the task requirements. |
| Tool execution | A tool returns an incorrect result despite HTTP 200. |
| Coordination | A handoff drops required information. |
| State management | An update overwrites information needed later. |
| Verification | A check accepts an incorrect intermediate result. |
| Generation | The final answer introduces an unsupported claim. |
| Termination | Execution stops with required work unfinished. |

## Layer 3 — Probabilistic root cause inference

**Input** — The Layer 1 graph, Layer 2 findings, and any available historical data on how often candidate causes and symptoms occur together.

**Output** — A ranked list of possible root causes for the observed outcome. Each candidate includes an estimated probability, the implicated execution steps, and evidence for and against it. The result highlights missing evidence that makes competing explanations hard to distinguish.
