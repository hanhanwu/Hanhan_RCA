# Layer 1 — Execution graph

The [Layer 1 plan](../PLAN.md#layer-1--execution-graph) begins with a
repeatable Parlant run. `retail-store/` contains Parlant's retail support
scaffold and synthetic order data. Order `1234` is the baseline for tracing.

## Current agent workflow

### Turn preparation

The customer message starts the turn. The policy and preference retrievers
can run alongside context loading and rule matching. Purple marks the turn
flow, green marks retrieval and tool steps, and orange marks rule matching
and decisions.

```mermaid
---
config:
  flowchart:
    nodeSpacing: 12
    rankSpacing: 24
    padding: 8
---
flowchart TD
    message["Customer message"] --> prep["Begin turn preparation"]
    prep --> policy["Retriever:<br/>retrieve_store_policies<br/>Read matching local files"]
    prep --> memory["Retriever:<br/>recall_delivery_update_preference<br/>Read authorized customer metadata"]
    prep --> current{"Is open_orders<br/>current?"}
    current -->|Yes| openOrders["Use open_orders"]
    current -->|Missing or stale| orderTool["Tool:<br/><u>list_open_orders</u>"]
    orderTool -->|Refresh value| openOrders
    openOrders --> rules["Match rules<br/>and identify tools"]
    policy -->|Policy text, if matched| prepared["Prepared turn inputs"]
    memory -->|Preference, if available| prepared
    rules -->|Context, rules, and tools| prepared

    classDef default fill:#F3EBFF,stroke:#8056AF,color:#2F1847;
    classDef tool fill:#E5F5E8,stroke:#4D805A,color:#183C23;
    classDef decision fill:#FFEDD7,stroke:#AC6B36,color:#4C2A10;
    class policy,memory,orderTool tool;
    class current,rules decision;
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
    padding: 8
---
flowchart TD
    prepared["Prepared turn inputs"] --> compass{"Does Compass<br/>need a tool?"}
    compass -->|Yes| batch
    subgraph batch["Example: two calls in one step"]
        direction TB
        dispatch["Start both calls concurrently"] --> orderTool["Tool:<br/><u>check_order_status</u><br/>Get order status"]
        dispatch --> shipmentTool["Tool:<br/><u>track_shipment</u><br/>Get tracking details"]
        orderTool --> collect["Wait for both results"]
        shipmentTool --> collect
    end
    batch -->|Add results to turn| compass
    compass -->|No| draft["Draft reply"]
    draft --> review{"Review<br/>draft"}
    review -->|Revise| compass
    review -->|Pass| reply["Send reply"]

    classDef default fill:#F3EBFF,stroke:#8056AF,color:#2F1847;
    classDef tool fill:#E5F5E8,stroke:#4D805A,color:#183C23;
    classDef decision fill:#FFEDD7,stroke:#AC6B36,color:#4C2A10;
    class orderTool,shipmentTool tool;
    class compass,review decision;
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
    selectTool --> filingTool["Tool:<br/><u>file_dispute</u><br/>File a confirmed dispute"]
    selectTool --> disputeStatusTool["Tool:<br/><u>check_dispute_status</u><br/>Look up an existing dispute"]
    selectTool --> preferenceTool["Tool:<br/><u>save_delivery_update_preference</u><br/>Save email or SMS"]

    classDef tool fill:#E5F5E8,stroke:#4D805A,color:#183C23;
    classDef decision fill:#FFEDD7,stroke:#AC6B36,color:#4C2A10;
    class eligibilityTool,filingTool,disputeStatusTool,preferenceTool tool;
    class selectTool decision;
    linkStyle default stroke:#534265,stroke-width:2px;
```

For a damage dispute, Compass checks eligibility, requests a photo, and gets
the customer's confirmation before calling `file_dispute`.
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

## Scaffold and dependencies

The example was generated with `parlant init retail-store --scaffold retail-store
--package-manager pip --no-git`. The scaffold is distributed under the
[Apache 2.0 license](retail-store/LICENSE). The requirements pin OpenTelemetry
to a release that retains the logging API Parlant 4.0.9 imports.
