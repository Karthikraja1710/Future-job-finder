"""Structured evidence bundle schema for RAG grounding and source attribution."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class EvidenceBundle:
    """Grounded database records, model outputs, citations, and optional chart payload."""

    intent: str
    facts: list[dict[str, Any]] = field(default_factory=list)
    citations: list[dict[str, Any]] = field(default_factory=list)
    chart_payload: dict[str, Any] | None = None
    uncertainty_note: str = (
        "Forecasts are statistical estimates grounded in historical observations and model "
        "backtesting — not guaranteed future outcomes."
    )
    has_synthetic_data: bool = False
    links: list[dict[str, str]] = field(default_factory=list)
