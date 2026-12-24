# Layer 1 — Execution graph

[Open the standalone execution graph](demo/index.html) to inspect the 14
scripted Step 4 turns, including the Friday comparison, automated review,
and full trace playback with links between turns in the same session.

The [Layer 1 plan](../CONTEXT/PLAN_V1.md#layer-1--execution-evidence-graph) begins with a
repeatable Parlant run. `retail-store/` contains Parlant's retail support
scaffold and synthetic order data. Order `1234` is the baseline for tracing.

## Current agent workflow

### Turn preparation

The customer message starts the turn. The policy and preference retrievers
can run alongside context loading and initial rule matching. The diagram
shows the default `MEDIUM` effort. Purple marks the turn flow, green marks
retrieval and tool steps, and orange marks rule matching and decisions.
Gray parallelograms are data sources. Dashed arrows show which step reads them.

```mermaid
---
config:
  flowchart:
    nodeSpacing: 12
    rankSpacing: 24
    padding: 4
---
flowchart TD
    message["Customer message"] --> prep["Begin turn preparation"]
    prep --> policy["Retriever:<br/><u>retrieve_store_policies</u>"]
    prep --> memory["Retriever:<br/><u>recall_delivery_update_preference</u>"]
    policyFiles[/"Data: Local shipping<br/>and returns policies"/] -.-> policy
    customerMetadata[/"Data: Customer metadata<br/>delivery_update_channel"/] -.-> memory
    prep --> current{"Orders current?"}
    current -->|Yes| openOrders["Use open_orders"]
    current -->|Missing or stale| orderTool["Tool:<br/><u>list_open_orders</u>"]
    orderTool -->|Refresh value| openOrders
    openOrders --> rules["Match initial rules<br/>and select tools"]
    agentConfig[/"Data: Configured rules<br/>and tools"/] -.-> rules
    policy --> results["Collect available<br/>retriever results"]
    memory --> results
    rules --> results
    results --> refresh{"Results found?"}
    refresh -->|Yes| update["Stage results and refresh<br/>applicable rules and tools"]
    refresh -->|No| prepared["Prepared turn inputs"]
    update --> prepared

    classDef default fill:#F3EBFF,stroke:#8056AF,color:#2F1847;
    classDef tool fill:#E5F5E8,stroke:#4D805A,color:#183C23;
    classDef decision fill:#FFEDD7,stroke:#AC6B36,color:#4C2A10;
    classDef source fill:#F4F5F7,stroke:#6B7280,color:#252B36;
    class policy,memory,orderTool tool;
    class current,rules,refresh,update decision;
    class policyFiles,customerMetadata,agentConfig source;
    linkStyle default stroke:#534265,stroke-width:2px;
```

`retrieve_store_policies` matches keywords in the message against topics for
[`knowledge/shipping.md`](retail-store/knowledge/shipping.md) and
[`knowledge/returns.md`](retail-store/knowledge/returns.md).
`recall_delivery_update_preference` reads `delivery_update_channel` from the
authenticated customer's metadata when the session has the
`preferences:delivery-updates` scope.

### Response loop

This example shows two tool calls requested in the same Compass step. They
run concurrently, and Compass receives both results before choosing its next
action. A turn can also use one tool or skip tools entirely. When a later call
depends on an earlier result, Compass requests it in a subsequent step.

```mermaid
---
config:
  flowchart:
    nodeSpacing: 12
    rankSpacing: 24
    padding: 4
---
flowchart TD
    prepared["Prepared turn inputs"] --> compass{"Need a tool?"}
    compass -->|Yes| dispatch
    subgraph batch["Example: two calls in one step"]
        direction TB
        dispatch["Start both calls concurrently"] --> orderTool["Tool:<br/><u>check_order_status</u><br/>Get order status"]
        dispatch --> shipmentTool["Tool:<br/><u>track_shipment</u><br/>Get tracking details"]
        orderTool --> collect["Wait for both results"]
        shipmentTool --> collect
    end
    collect -->|Add results to turn| compass
    compass -->|No| draft["Draft reply"]
    draft --> review{"Review draft"}
    review -->|Revise| retry{"Retries left?"}
    retry -->|Yes| compass
    retry -->|No| fallback["Send fallback reply"]
    review -->|Pass| reply["Send reply"]

    classDef default fill:#F3EBFF,stroke:#8056AF,color:#2F1847;
    classDef tool fill:#E5F5E8,stroke:#4D805A,color:#183C23;
    classDef decision fill:#FFEDD7,stroke:#AC6B36,color:#4C2A10;
    class orderTool,shipmentTool tool;
    class compass,review,retry decision;
    style batch fill:#F6FCF7,stroke:#4D805A,color:#183C23;
    linkStyle default stroke:#534265,stroke-width:2px;
```

After a tool runs, Compass uses the result to choose its next action. At the
demo's default `MEDIUM` effort, Parlant also rechecks rules whose applicability
can depend on the result. At `LOW` effort, Compass still receives the result
and keeps the rules it already matched.

#### Available tools

In addition to the order and shipment tools shown above, Compass can choose
the tools below when the request calls for them and their prerequisites are met.

```mermaid
---
config:
  flowchart:
    nodeSpacing: 12
    rankSpacing: 24
    padding: 8
---
flowchart TD
    selectTool["Choose as needed"] --> eligibilityTool["Tool:<br/><u>check_dispute_eligibility</u><br/>Check if a dispute is allowed"]
    selectTool --> filingTool["Tool:<br/><u>file_dispute</u><br/>File a dispute"]
    selectTool --> disputeStatusTool["Tool:<br/><u>check_dispute_status</u><br/>Look up an existing dispute"]
    selectTool --> preferenceTool["Tool:<br/><u>save_delivery_update_preference</u><br/>Save email or SMS"]

    classDef tool fill:#E5F5E8,stroke:#4D805A,color:#183C23;
    classDef decision fill:#FFEDD7,stroke:#AC6B36,color:#4C2A10;
    class eligibilityTool,filingTool,disputeStatusTool,preferenceTool tool;
    class selectTool decision;
    linkStyle default stroke:#534265,stroke-width:2px;
```

For a damage dispute, the agent policy tells Compass to check eligibility,
request a photo, and get explicit customer confirmation before calling
`file_dispute`. The tool rejects damage claims without an attached photo.
`save_delivery_update_preference` writes to the customer metadata read by the
preference retriever during preparation.

## Run locally

From this directory, create a Python 3.13 environment and install the pinned
Parlant version and its dependencies.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r retail-store/requirements.txt
cd retail-store
```

The demo reads `deepinfra_api_key` (or `DEEPINFRA_API_KEY`) and `LLM_MODEL` from
the repository root `.env`. `LLM_MODEL` must be a DeepInfra chat model ID,
such as `deepseek-ai/DeepSeek-V4.1-Flash-1017`. Set
`EMBEDDING_MODEL=Qwen/Qwen3-Embedding-8B` to try Qwen in place of the default
`BAAI/bge-base-en-v1.5`. Shell variables and the demo's `.env` can also supply
these settings.

Parlant sends chat requests to DeepInfra through LiteLLM. The embedding route
uses DeepInfra's OpenAI-compatible endpoint with the same DeepInfra key.

On first setup, create `retail-store/.env` with local authentication secrets.

```sh
../.venv/bin/python - <<'PY'
from pathlib import Path
from secrets import token_hex

with Path(".env").open("x") as env:
    env.write("PARLANT_ENV=development\n")
    for name in (
        "PARLANT_CUSTOMER_JWT_SECRET",
        "PARLANT_ADMIN_API_KEY",
        "PARLANT_GUEST_TOKEN_SECRET",
    ):
        env.write(f"{name}={token_hex(32)}\n")
PY
```

Start the server from `retail-store/`.

```sh
../.venv/bin/python main.py
```

The API uses port `8800` and the tool service uses `8818`. Keep this terminal
open for the smoke test.

## Verify the order-status run

In a second terminal, from `retail-store/`, send one turn as `demo-customer`.
The script uses the customer token to send the message and the local admin
key to inspect the tool result.

```sh
../.venv/bin/python - <<'PY'
import os
import time

import httpx
import jwt
from dotenv import load_dotenv

load_dotenv(".env")
now = int(time.time())
token = jwt.encode(
    {"sub": "demo-customer", "scope": "orders:read", "iat": now, "exp": now + 300},
    os.environ["PARLANT_CUSTOMER_JWT_SECRET"],
    algorithm="HS256",
)
customer = {"Authorization": f"Bearer {token}"}
admin = {"Authorization": "Bearer " + os.environ["PARLANT_ADMIN_API_KEY"]}

with httpx.Client(base_url="http://localhost:8800", timeout=125) as client:
    session = client.post("/sessions", headers=customer, json={"agent_id": "support"})
    session_id = session.raise_for_status().json()["id"]
    events = f"/sessions/{session_id}/events"
    message = client.post(events, headers=customer, json={
        "kind": "message", "source": "customer", "message": "Where is my order 1234?",
    })
    next_offset = message.raise_for_status().json()["offset"] + 1
    deadline = time.monotonic() + 120
    status = None
    while status not in {"ready", "error", "cancelled"}:
        remaining = int(deadline - time.monotonic())
        if remaining < 1:
            raise TimeoutError("The agent did not finish the turn within two minutes.")
        statuses = client.get(events, headers=admin, params={
            "kinds": "status", "min_offset": next_offset, "wait_for_data": remaining,
        }).raise_for_status().json()
        if statuses:
            status = statuses[-1]["data"]["status"]
            next_offset = statuses[-1]["offset"] + 1
    if status != "ready":
        raise RuntimeError(f"The agent turn ended with status {status}.")
    replies = client.get(events, headers=admin, params={
        "kinds": "message", "source": "ai_agent", "wait_for_data": 0,
    }).raise_for_status().json()
    tool_events = client.get(events, headers=admin, params={
        "kinds": "tool", "wait_for_data": 0,
    }).raise_for_status().json()

print("Session ID", session_id)
for event in tool_events:
    for call in event["data"]["tool_calls"]:
        print(call["tool_id"], call["arguments"], call["result"]["data"])
for reply in replies:
    print(reply["data"]["message"])
PY
```

Look for `check_order_status` with order ID `1234` and confirm the reply says
that the ceramic table lamp has shipped and is expected Thursday. Keep the
session ID to identify the run in Parlant.

## Verify the customer-service agent

From `retail-store/`, run the Step 2 checks against the running server.

```sh
../.venv/bin/python -m tests.step2_smoke
```

- **Document retrieval.** The agent answers a shipping-cost question from
  [shipping.md](retail-store/knowledge/shipping.md). Match its session ID to
  the `Retrieved store policies` line in `parlant-data/logs/parlant.log`.
- **Cross-session memory.** The script asks to save `email` as the demo
  customer's delivery-update preference. It then opens a new session for the
  same customer and checks that the agent recalls it. Parlant stores the
  preference in customer metadata. The token must carry
  `preferences:delivery-updates` to read or write it.
- **Tool calling.** The script checks that `check_order_status` ran for order
  `1234` and that the delivered answer agrees with the tool result.
- **Draft review.** Each scenario must record a `Reviewing message` status.

To test rejection and regeneration, stop the normal server and start the
test server from `retail-store/`.

```sh
../.venv/bin/python -m tests.step2_smoke --review-fixture-server
```

Run the checks in a second terminal from `retail-store/`.

```sh
../.venv/bin/python -m tests.step2_smoke --expect-review-retry
```

The test server injects a draft that falsely claims order `1234` was canceled
and refunded. The check requires a second review and a delivered reply that
agrees with the order lookup. Start a fresh test server for another run so the
fixture can inject the draft again.

Run the scaffold's offline tests from `retail-store/` with
`../.venv/bin/python -m pytest`.

## Trace a customer turn

From `retail-store/`, start the development server with tracing enabled.

```sh
RETAIL_TRACE=1 ../.venv/bin/python main.py
```

Every turn processed by Compass uses the same tracing path, whether it runs no
response tools, one tool, or several tools together or in sequence. The
OpenTelemetry console output contains span IDs, parent IDs, trace IDs, and
start and end timestamps. Find the `compass.engine.process` span by its
`session_id` and use its trace ID to find the rest of that turn. The spans
include chat model inputs and outputs, token counts when reported, tool
arguments and results, retrieved policy text, preference reads and writes,
messages, and review outcomes. Parlant's events also mark retries, failures,
and interruptions. Trace output contains conversation and tool payloads, so
use the tracing option with synthetic data in the local demo.

### Live trace example

This DeepInfra turn looked up order `1234` using two parallel tool calls.
The local capture is in `retail-store/parlant-data/live-traces.log` under
trace ID `0xf508a9c11f8a445b86a98cd127b805c4`.

> **Customer** — Look up the current status and the carrier tracking number for order 1234. Both lookups have the same order ID and can run in parallel in the same step before you reply.

```mermaid
---
config:
  flowchart:
    nodeSpacing: 12
    rankSpacing: 24
    padding: 4
---
flowchart TD
    request["Customer asks for<br/>order status and tracking"] --> prepare["Prepare turn<br/>Load context and match rules"]
    prepare --> first["Compass step 1<br/>Request both tool calls"]
    first --> order["<u>check_order_status</u><br/>Shipped, expected Thursday"]
    first --> tracking["<u>track_shipment</u><br/>UPS tracking details"]
    order --> second["Compass step 2<br/>Draft reply from both results"]
    tracking --> second
    second --> review["Review draft<br/>Passed on first attempt"]
    review --> reply["Send reply"]

    classDef default fill:#F3EBFF,stroke:#8056AF,color:#2F1847;
    classDef tool fill:#E5F5E8,stroke:#4D805A,color:#183C23;
    classDef decision fill:#FFEDD7,stroke:#AC6B36,color:#4C2A10;
    class order,tracking tool;
    class review decision;
    linkStyle default stroke:#534265,stroke-width:2px;
```

> **Agent** — Your ceramic table lamp is on its way with UPS, tracking 1Z999AA10123456784. It's expected Thursday.

The two tool operations share a parent (span 26) and overlap for 9.6 ms.
The diagram shows the path to the reply. The full list also includes HTTP
handling and work after the reply.

[Inspect all 46 spans and their raw JSON](live-trace.md).

### Verify tracing locally

To verify tracing with a deterministic provider fixture, start the test
server from `retail-store/`.

```sh
PARLANT_ENV=test RETAIL_TRACE=1 LITELLM_LOCAL_MODEL_COST_MAP=True \
  PARLANT_HOME="$(mktemp -d)" ../.venv/bin/python -m tests.step3_smoke \
  --fixture-server > /tmp/retail-trace-smoke.log 2>&1
```

In a second terminal from `retail-store/`, run the assertions against the
server and its console output.

```sh
../.venv/bin/python -m tests.step3_smoke --trace-log /tmp/retail-trace-smoke.log
```

The fixture uses the same server setup as the demo, with local model and
embedding responses. The checks cover zero and one response tool calls, two
calls in parallel or in sequence, policy retrieval, cross-session preference
memory, a rejected draft followed by regeneration, and a provider failure.

## Scaffold and dependencies

The example was generated with `parlant init retail-store --scaffold retail-store
--package-manager pip --no-git`. The scaffold is distributed under the
[Apache 2.0 license](retail-store/LICENSE). The requirements pin OpenTelemetry
to a release that retains the logging API Parlant 4.0.9 imports.
