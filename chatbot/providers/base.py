"""Abstract LLM provider contract."""

from __future__ import annotations

from abc import ABC, abstractmethod

from chatbot.evidence import EvidenceBundle


class BaseLLMProvider(ABC):
    provider_name: str = "base"

    @abstractmethod
    def generate(self, question: str, bundle: EvidenceBundle) -> str:
        """Produce an evidence-grounded response without inventing metrics."""
