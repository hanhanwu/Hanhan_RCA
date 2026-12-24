"""Published reports live with the code. Run records stay in the local bundle."""
from pathlib import Path

HERE = Path(__file__).resolve().parent
STORE = HERE.parent / "execution_graph/retail-store"
BUNDLE = STORE / "parlant-data/benchmark-02"
DATA = BUNDLE / "graphs"
RANKINGS = DATA / "layer3-step4-model.jsonl"
RUNS = BUNDLE / "layer4"
RULE_TRIALS = RUNS / "trials.json"
MODEL_TRIALS = RUNS / "model-trials.json"
RESPONSES = RUNS / "responses.jsonl"
