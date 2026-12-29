"""NLP skill extraction using regex phrase matching, taxonomy normalization, and TF-IDF."""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

from ml.nlp.skill_taxonomy import SKILL_TAXONOMY
from ml.nlp.text_processing import clean_job_text


class SkillExtractor:
    """Extracts and normalizes skills from unstructured job descriptions."""

    def __init__(self, taxonomy: list[dict[str, Any]] | None = None) -> None:
        self.taxonomy = taxonomy or SKILL_TAXONOMY
        self._patterns: list[tuple[str, str, re.Pattern[str]]] = []
        for item in self.taxonomy:
            canonical = item["name"]
            code = item["code"]
            terms = sorted(
                {canonical, *item.get("aliases", [])},
                key=len,
                reverse=True,
            )
            for term in terms:
                # Use non-word boundaries so C++, CI/CD, and Node.js match cleanly
                escaped = re.escape(term)
                pat = re.compile(rf"(?<![a-zA-Z0-9]){escaped}(?![a-zA-Z0-9])", re.IGNORECASE)
                self._patterns.append((code, canonical, pat))

    def extract(self, text: str) -> list[dict[str, Any]]:
        """Extract unique normalized skills from a single job description."""
        cleaned = clean_job_text(text)
        if not cleaned:
            return []

        found: dict[str, dict[str, Any]] = {}
        for code, canonical, pattern in self._patterns:
            if code in found:
                continue
            match = pattern.search(cleaned)
            if match:
                method = "exact" if match.group(0).lower() == canonical.lower() else "synonym"
                found[code] = {
                    "code": code,
                    "name": canonical,
                    "matched_text": match.group(0),
                    "method": method,
                    "confidence": 1.0 if method == "exact" else 0.92,
                }
        return list(found.values())

    def extract_batch_with_tfidf(self, texts: list[str]) -> tuple[list[list[dict[str, Any]]], list[tuple[str, float]]]:
        """Extract structured skills per posting plus top corpus TF-IDF n-grams."""
        per_doc = [self.extract(t) for t in texts]
        cleaned_docs = [clean_job_text(t) for t in texts if clean_job_text(t)]
        top_terms: list[tuple[str, float]] = []
        if len(cleaned_docs) >= 3:
            from sklearn.feature_extraction.text import TfidfVectorizer

            vec = TfidfVectorizer(ngram_range=(1, 2), max_features=60, stop_words="english")
            mat = vec.fit_transform(cleaned_docs)
            means = mat.mean(axis=0).A1
            vocab = vec.get_feature_names_out()
            ranked = sorted(zip(vocab, means, strict=False), key=lambda x: x[1], reverse=True)
            top_terms = [(term, round(float(score), 4)) for term, score in ranked[:25]]
        return per_doc, top_terms


def compute_skill_cooccurrence(
    posting_skills: list[list[str]],
    top_n: int = 12,
) -> dict[str, Any]:
    """Compute symmetric skill co-occurrence matrix for the top_n most frequent skills."""
    freq = Counter(skill for skills in posting_skills for skill in set(skills))
    selected = [skill for skill, _ in freq.most_common(top_n)]
    idx_map = {s: i for i, s in enumerate(selected)}
    size = len(selected)
    matrix = [[0] * size for _ in range(size)]

    for skills in posting_skills:
        present = [s for s in set(skills) if s in idx_map]
        for s1 in present:
            i = idx_map[s1]
            for s2 in present:
                j = idx_map[s2]
                matrix[i][j] += 1

    return {"skills": selected, "matrix": matrix}
