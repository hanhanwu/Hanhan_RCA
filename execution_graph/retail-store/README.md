# retail-store

A Parlant support agent for an online store. It handles order status,
shipment tracking, disputes, and refunds. It also retrieves store policies,
remembers delivery-update preferences, and reviews draft replies.

## Run it

```sh
python -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
cp .env.example .env      # local overrides and sign-in settings
./run.sh                  # run.cmd on Windows
```

Then talk to it at http://localhost:8800/chat.

See the [Layer 1 README](../README.md) for DeepInfra configuration and the
authenticated order-status smoke test.

Development and test runs bind the built-in fakes, so it works before you
have anything else wired up. The sample orders belong to `demo-customer`, so
you see them once you sign in as that customer (see "Signing in" below):

| Order | Item               | Status       | Total   |
| ----- | ------------------ | ------------ | ------- |
| 1234  | ceramic table lamp | shipped      | $89.00  |
| 5678  | wool throw blanket | being packed | $54.50  |
| 9012  | espresso machine   | delivered    | $249.00 |

## Things to try

- *"Where is my order 1234?"* — a status lookup.
- *"Can I get the tracking number?"* — the shipment tool, and a canned
  response whose `{{ fields }}` the tool fills in.
- *"My espresso machine from order 9012 arrived cracked."* — the damage
  procedure. The agent asks for a photo, and the dispute is not filed until
  one is attached: `file_dispute` refuses without it.
- *"I want to dispute order 1234."* — refused for now, because disputes open
  only after delivery.

As a guest, each of these first asks you to sign in.

## Signing in

Orders are the customer's own, so the order and dispute tools check what the
customer allowed before acting, and ask a guest to sign in without it:
`orders:read` to look up orders, `orders:dispute` to handle a dispute, and
`preferences:delivery-updates` to save or recall a delivery-update channel. The
check is in the tool's code (`p.Session.current.authorization`), never left to
the agent.

When a tool asks, the widget shows a **Sign in** button. Your site signs the
customer in however it already does, and hands the widget a short-lived
customer token; the conversation carries on as that customer, in the same
session. Parlant never signs anyone in — it only verifies the token, a JWT
your backend signs with `PARLANT_CUSTOMER_JWT_SECRET`:

```python
jwt.encode(
    {"sub": customer_id, "name": name,
     "scope": "orders:read orders:dispute preferences:delivery-updates",
     "iat": now, "exp": now + 300},
    os.environ["PARLANT_CUSTOMER_JWT_SECRET"],
    algorithm="HS256",
)
```

Scopes are honored only from tokens that live an hour or less, and apply to
the message they were sent with. Set the three `PARLANT_*` values in `.env` to
turn sign-in on; leave the secret empty and the server runs open for
development, where nobody can sign in. On the widget side, pass
`auth={{ type: "guest", signIn }}` (see the widget's README).

## Layout

```
main.py                 the composition root: build the server, install domains
config.py               server settings, and what differs per environment
services.py             your services, and the one place they are bound
domains/orders/         order status and shipment tracking
domains/disputes/       disputes, refunds, and the damaged-item flow
tests/domains/<name>/   tests for that domain — no model calls
```

Each domain holds its own `domain.py`, `tools.py`, and `service.py`, so a
capability can be reviewed or deleted as one unit. `domain.py` is everything
the domain declares on the agent — policies, observations, canned responses,
glossary terms, context variables — in one `install(agent)`.

A domain that needs something another one knows depends on that domain's
*service*, never on its tools. Disputes uses `OrdersService` to find out
whether an order was delivered, and answers "can this be disputed?" with
`check_dispute_eligibility`, a tool of its own — so each domain still installs
exactly the tools it owns.

## What the example demonstrates

- **A policy document** — `domains/disputes/domain.py`, "Disputes and
  refunds": the rules of the domain in one coherent section.
- **A standard operating procedure** — "Filing a damage dispute": a flow with
  steps the agent tracks, including the required photo.
- **Steering guidelines** — short policies that shape how the agent talks,
  in force alongside whatever procedure is running.
- **An observation** — a condition that instructs the agent in no way. It
  scopes a steering guideline to the turns where the customer is upset, and
  raises those turns to `HIGH` effort over a `LOW` baseline, so ordinary
  status questions stay cheap.
- **Canned responses**, both rule-attached and agent-wide, with `{{ fields }}`
  filled from tool results and `note`s carrying the hard constraints.
- **Glossary terms**, so "dispute" and "delivery estimate" mean what the
  store means by them.
- **A context variable** — `open_orders`, loaded per customer by a tool and
  refreshed on a schedule, so the agent knows what is outstanding before the
  customer says a word.
- **Attachments** — the customer's photo. Parlant carries a reference to the
  file; the model is told an image is present but never sees its URL, and only
  the tool reads it.
- **Enforcement in the tool, not only in the prompt.** The procedure asks for
  a photo; `file_dispute` refuses to file a damage claim without one. Guidance
  can be talked around, so the requirement that protects the claim lives in
  code.

## View the execution graphs

Open the [standalone execution graph](../demo/index.html) in a browser to
inspect all 14 Step 4 fixture turns offline. Select a step to see its payload,
relationships, and raw trace reference. Select **Stale order in follow up ·
turn 3** to jump to the two earlier turns in that session.

## Save, query, and verify the evidence

From this directory, build a new evidence bundle from the Step 4 capture.
Omit `--console-trace` to use only the scripted scenarios. Each trace has a
raw span file under `traces/` and a NetworkX graph under `graphs/`. The
graph's `raw_ref.span_index` is the zero-based line index in its JSONL file.
`index.json` maps trace and session IDs to the saved evidence.
Use `../.venv/bin/python -m execution_evidence history BUNDLE --trace-id TRACE_ID`
to inspect earlier customer messages in the same session and prior memory writes
for the same customer and key across sessions. Each endpoint identifies a trace
and graph node. Earlier observations do not establish which information was used.
Only a unique matching recorded version produces a `same_memory_version` link.
New preference writes store a JSON string containing the channel and a unique
write ID in the same metadata key. Other readers of this key must decode that
format. Legacy plain channels remain readable with unknown provenance. The ID
identifies an application write and carries no ordering guarantee. A successful
set acknowledges that write. The earlier snapshot is a separate read, so it
can miss concurrent updates. A failed set leaves the commit outcome unknown.

Compare `storage` (metadata returned by the SDK), `retrieved` (snapshot selected),
and `value` (channel passed to the retriever) in `retail.memory_read`. Inspect
the linked model input to confirm delivery. A `same_memory_version` link refers
to the selected snapshot even if its channel was transformed afterward.

New bundles save `history.json`. Older
bundles compute it on demand and leave missing customer identities unresolved.
Keep each bundle within one customer ID namespace and protect it as customer data.

```sh
../.venv/bin/python -m execution_evidence build \
  parlant-data/rca-step4-reference-regression parlant-data/layer-1 \
  --console-trace parlant-data/live-traces.log 0xf508a9c11f8a445b86a98cd127b805c4
../.venv/bin/python -m execution_evidence query parlant-data/layer-1 \
  --trace-id 0xf508a9c11f8a445b86a98cd127b805c4
../.venv/bin/python -m tests.step8_verify parlant-data/layer-1
../.venv/bin/python -m execution_evidence report parlant-data/layer-1 \
  --fixture-only --output ../demo/index.html
```

Replace `--trace-id TRACE_ID` with `--session-id SESSION_ID` to list the turns
in a session in chronological order. The report command rebuilds the
standalone page from the saved fixture graphs. The console trace is
available for local lookup in the evidence bundle.

### Coverage and independent references

```sh
../.venv/bin/python -m execution_evidence build parlant-data/rca-step4-extended \
  parlant-data/with-references --references tests/retail_references.json
../.venv/bin/python -m execution_evidence coverage parlant-data/with-references --trace-id TRACE_ID
../.venv/bin/python -m execution_evidence reference parlant-data/with-references \
  --trace-id TRACE_ID --key order/1234/expected_delivery
```

Replace `TRACE_ID` with a turn ID from the capture. Coverage links to graph node IDs.
An absent field is missing. A handoff without a matching edge is unknown.
Only captured message content can establish an empty string. Older bundles
derive coverage from observed records and leave undeclared sources unknown.

The optional reference file is a JSON array stored separately from traces.
Use a scoped key (for example `state/customer-a/channel`), source, version,
snapshot, value and timezone-aware `effective_from`. Optional `effective_until`
is exclusive. Lookup uses turn start time and reports unavailable or conflicting
values without selecting a winner. The demo order and policy snapshots use a
synthetic January 1, 2026 start date. Supply independent state history for
customer-specific lookups.

### Five-case blinded benchmark

Build a fixture bundle with the demo references above, then choose a new output directory.

```sh
../.venv/bin/python -m tests.blinded_benchmark parlant-data/with-references parlant-data/benchmark-run
```

Give each evaluator only its input file. `answers/cases.json` includes the request,
reply and reference. `graphs/cases.json` adds order-related nodes and observed
edges. Case IDs change each run. Keep the source bundle and `private/` with
the scorer. Open `private/review.md` for results and evidence after evaluation.

The private scorer accepts one [prediction](tests/benchmark_evaluation.py) per case ID.
Use `correct` (true, false or null), `outcome` and `faults`. The answer-only
baseline uses null for `faults`. Graph predictions use a list of unique categories
per turn, including an empty list when no failures were detected.

- `intermediate_failures` counts affected turns with any reported failure (4 possible,
  including the recovered turn). `exact_categories` requires an exact category match.
- `false_positives` counts healthy turns with any reported failure (1 possible).
- Precision, recall and F1 count individual (turn, category) pairs across all turns.
  The five expected pairs include two on the incorrect draft that passed review.
  A zero denominator scores zero.
- Outcome and recovery are scored independently. Root cause localization is deferred
  to Layer 3. The answer-only score retains its original zero for localization.

## Tests

```sh
python -m pytest
```

Each domain has a placeholder test asserting that its API adapter is still
unimplemented. Replace it with real tests as you build the adapter: what it
sends and parses, and the domain rules your tools depend on. Nothing here
calls a model — to see how the agent behaves, run it and talk to it.

`OrdersAPI` and `DisputesAPI` raise `NotImplementedError` on purpose. Only you
know what your backends look like, so the scaffold declares the contract and
leaves the implementation to you; until then the fakes are what run.
