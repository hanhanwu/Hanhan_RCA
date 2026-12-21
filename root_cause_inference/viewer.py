"""Embed the graph data for offline use without third-party scripts."""
import json
from pathlib import Path


def render(documents):
    payload = json.dumps(documents, ensure_ascii=False).replace("<", r"\u003c")
    return Path(__file__).with_name("viewer.html").read_text().replace("__GRAPH_DATA__", payload)
