"""Main RAG orchestration: sanitize -> classify -> retrieve -> generate -> attribute."""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy.orm import Session

from app.config.settings import Settings
from chatbot.intent_classifier import classify_intent, sanitize_user_question
from chatbot.providers.base import BaseLLMProvider
from chatbot.providers.external_llm import ExternalLLMProvider
from chatbot.providers.fallback import DeterministicFallbackProvider
from chatbot.providers.ollama import OllamaProvider
from chatbot.retrieval import retrieve_evidence

logger = logging.getLogger(__name__)


def _select_provider(settings: Settings) -> BaseLLMProvider:
    if settings.llm_provider == "ollama":
        return OllamaProvider(
            base_url=settings.ollama_base_url,
            model=settings.ollama_model,
            timeout=settings.llm_timeout_seconds,
        )
    if settings.llm_provider == "external" and settings.external_llm_api_key:
        return ExternalLLMProvider(
            base_url=settings.external_llm_base_url,
            api_key=settings.external_llm_api_key,
            model=settings.external_llm_model,
            timeout=settings.llm_timeout_seconds,
        )
    return DeterministicFallbackProvider()


def answer_question(db: Session, question: str, settings: Settings) -> dict[str, Any]:
    """Run grounded retrieval-augmented QA with automatic safe fallback."""
    cleaned, injection_flagged = sanitize_user_question(question)
    if injection_flagged:
        return {
            "content": (
                "I detected instruction-override or unsafe query syntax in your message and "
                "refused it for security. Please ask a regular question about employment trends, "
                "industries, skills, forecasts, or data sources."
            ),
            "intent": "blocked_unsafe",
            "provider": "guardrail",
            "evidence": [],
            "citations": [],
            "chart_payload": None,
            "links": [],
            "uncertainty_note": "Prompt-injection guardrail triggered.",
        }

    intent = classify_intent(cleaned)
    bundle = retrieve_evidence(db, intent, cleaned)

    provider = _select_provider(settings)
    used_provider = provider.provider_name
    try:
        content = provider.generate(cleaned, bundle)
    except Exception as exc:
        logger.warning("LLM provider '%s' unavailable (%s); falling back to deterministic responder.", used_provider, exc)
        fallback = DeterministicFallbackProvider()
        content = fallback.generate(cleaned, bundle)
        used_provider = "fallback"

    return {
        "content": content,
        "intent": intent,
        "provider": used_provider,
        "evidence": bundle.facts,
        "citations": bundle.citations,
        "chart_payload": bundle.chart_payload,
        "links": bundle.links,
        "uncertainty_note": bundle.uncertainty_note,
    }
