"""Text cleaning and tokenization utilities for job descriptions."""

from __future__ import annotations

import re

_HTML_TAG_RE = re.compile(r"<[^>]+>")
_MULTI_SPACE_RE = re.compile(r"\s+")
_TOKEN_RE = re.compile(r"[a-zA-Z0-9\+\#\.\/\-]+")


def clean_job_text(text: str | None) -> str:
    """Strip HTML tags, normalize whitespace, and lower-case text for skill extraction."""
    if not text:
        return ""
    cleaned = _HTML_TAG_RE.sub(" ", text)
    cleaned = _MULTI_SPACE_RE.sub(" ", cleaned).strip()
    return cleaned


def tokenize_text(text: str) -> list[str]:
    """Tokenize text while preserving tech tokens like C++, CI/CD, Node.js, and React.js."""
    return [tok.lower().strip(".,;:") for tok in _TOKEN_RE.findall(text) if tok.strip(".,;:")]
