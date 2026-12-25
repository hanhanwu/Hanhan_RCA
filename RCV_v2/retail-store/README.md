# Homeware Support

Run the Parlant retail agent and collect traces for V2 from this directory. The agent uses simulated order and dispute services, local shipping and return policies, and customer delivery preferences. Production API clients are placeholders.

## Setup

Use Python 3.13. On a fresh checkout, create the local environment and install dependencies.

```sh
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

## Step 1 execution traces

Run the 11 scenarios through the local Parlant engine with controlled model responses.
Keep Python files under tests unchanged during capture because Parlant watches them for hot reload.

```sh
.venv/bin/python -m pytest -q
.venv/bin/python -m rca.run
```

Each run creates a new UTC timestamp folder under `../output/step1_execution_traces/`.
Open `manifest.json` and check that `complete` is true before comparing executions.
This flag describes collection only. The command exits with an error if fixture verification fails.

- `executions/` contains ordered turns. Session IDs distinguish follow-ups from new sessions. Each turn compares a reference answer with observed replies, terminal status and tool or memory observations. A ready session can still contain a wrong answer.
- `timeline` orders events by timestamp and model calls by start time. Observation indexes and raw span event indexes start at zero. Match a span ID in the linked raw trace to inspect full model inputs.
- `traces/` contains one JSON file per execution in schema version 2. Follow the manifest or turn’s `raw_trace` path and match the one-based `turn_id` in `turns`. Each entry preserves the session ID, trace ID and original `spans` array. Keep the run local because traces and server logs may include customer data.
- `ground_truth.json` maps neutral IDs to scenario names, injected causes and fixture checks. Exclude it and `server.log` from RCA inputs. A verified fixture can intentionally produce a wrong answer.

## Original fixture verification

```sh
.venv/bin/python -m pytest -q
.venv/bin/python -m tests.step4_rca --output parlant-data/run-001
```

Choose a new output directory for each run. The 11 original scenarios use the real Parlant engine with controlled model responses and test credentials. The runner checks that the intended behavior occurred, including deliberately wrong responses. Passing these checks means the scenarios reproduced successfully.

The output includes raw traces under `traces/`, a server log, and `scenarios.json`. Keep these files local. The scenario metadata includes expected causes and answers, so keep it separate from inputs to the RCA agent.

## Run a live conversation

Set `DEEPINFRA_API_KEY` (or `deepinfra_api_key`) and `LLM_MODEL` in the repository root `.env`. For a fresh checkout, use [.env.example](.env.example) to create a local `.env` here with development settings and three independent random authentication secrets. Leave model overrides unset to use the root settings.

```sh
RETAIL_TRACE=1 .venv/bin/python main.py
```

Open [the chat](http://localhost:8800/chat). Guests need a signed customer token to access orders. For an authenticated order lookup, run `.venv/bin/python -m tests.step2_smoke` in another terminal from this directory. Live requests use the configured model and may incur charges.
