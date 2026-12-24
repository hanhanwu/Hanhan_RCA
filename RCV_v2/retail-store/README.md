# Homeware Support

Run the Parlant retail agent and collect traces for V2 from this directory. The agent uses simulated order and dispute services, local shipping and return policies, and customer delivery preferences. Production API clients are placeholders.

## Setup

Use Python 3.13. On a fresh checkout, create the local environment and install dependencies.

```sh
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

## Verify the agent and collect traces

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
