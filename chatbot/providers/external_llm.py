"""Optional external OpenAI-compatible LLM provider."""

from __future__ import annotations

import json

import httpx

from chatbot.evidence import EvidenceBundle
from chatbot.providers.base import BaseLLMProvider


class ExternalLLMProvider(BaseLLMProvider):
    provider_name = "external"

    def __init__(self, base_url: str, api_key: str, model: str, timeout: int = 25) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout = timeout

    def generate(self, question: str, bundle: EvidenceBundle) -> str:
        if not self.api_key:
            raise ValueError("EXTERNAL_LLM_API_KEY is not configured.")
        system_prompt = (
            "You are an evidence-grounded employment analytics assistant. "
            "Answer strictly using the retrieved JSON evidence. Never fabricate numbers or "
            "claim forecasts are guarantees. Note if is_synthetic is true."
        )
        user_payload = f"Question: {question}\nEvidence: {json.dumps(bundle.facts, default=str)}"
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(
                f"{self.base_url}/chat/completions",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json={
                    "model": self.model,
                    "temperature": 0.2,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_payload},
                    ],
                },
            )
            resp.raise_for_status()
            data = resp.json()
            return str(data["choices"][0]["message"]["content"])
