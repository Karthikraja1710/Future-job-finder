"""Optional local Ollama LLM provider with strict evidence-grounding system prompt."""

from __future__ import annotations

import json

import httpx

from chatbot.evidence import EvidenceBundle
from chatbot.providers.base import BaseLLMProvider


class OllamaProvider(BaseLLMProvider):
    provider_name = "ollama"

    def __init__(self, base_url: str, model: str, timeout: int = 25) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout

    def generate(self, question: str, bundle: EvidenceBundle) -> str:
        system_prompt = (
            "You are an evidence-grounded employment analytics assistant. "
            "Use ONLY the JSON evidence provided below. Never invent numbers, dates, or sources. "
            "Distinguish historical facts from model forecasts, state uncertainty, and explicitly "
            "warn when is_synthetic=true."
        )
        user_payload = (
            f"Question: {question}\n\n"
            f"Retrieved Evidence:\n{json.dumps(bundle.facts, indent=2, default=str)}\n\n"
            f"Citations:\n{json.dumps(bundle.citations, default=str)}"
        )
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(
                f"{self.base_url}/api/chat",
                json={
                    "model": self.model,
                    "stream": False,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_payload},
                    ],
                },
            )
            resp.raise_for_status()
            data = resp.json()
            return str(data["message"]["content"])
