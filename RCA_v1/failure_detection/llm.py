"""One DeepInfra request per semantic stage."""
import os
from pathlib import Path

import httpx
from dotenv import dotenv_values


class DeepInfra:
    def __init__(self, *, reviewer=False):
        root = Path(__file__).resolve().parents[1]
        settings = {**dotenv_values(root / ".env"),
                    **dotenv_values(root / "execution_graph/retail-store/.env"), **os.environ}
        self.key = (os.getenv("DEEPINFRA_API_KEY") or os.getenv("deepinfra_api_key")
                    or settings.get("DEEPINFRA_API_KEY") or settings.get("deepinfra_api_key"))
        self.model = (settings.get("LLM_MODEL") or "").removeprefix("deepinfra/")
        if reviewer and settings.get("REVIEWER_MODEL"):
            self.model = settings["REVIEWER_MODEL"].removeprefix("deepinfra/")
        if not self.key or not self.model:
            raise ValueError("Set DEEPINFRA_API_KEY and LLM_MODEL")

    def complete(self, system, evidence):
        response = httpx.post(
            "https://api.deepinfra.com/v1/openai/chat/completions",
            headers={"Authorization": f"Bearer {self.key}"},
            json={"model": self.model, "temperature": 0,
                  "response_format": {"type": "json_object"},
                  "messages": [{"role": "system", "content": system},
                               {"role": "user", "content": evidence}]},
            timeout=90,
        )
        response.raise_for_status()
        return response.json()
