"""Joblib model artifact persistence and lazy in-memory cache."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import joblib

_CACHE: dict[str, Any] = {}


def save_model_artifact(
    model: Any,
    metadata: dict[str, Any],
    artifacts_dir: Path,
    artifact_key: str,
) -> Path:
    """Persist trained model object and JSON metadata manifest."""
    model_dir = artifacts_dir / "models"
    meta_dir = artifacts_dir / "metrics"
    model_dir.mkdir(parents=True, exist_ok=True)
    meta_dir.mkdir(parents=True, exist_ok=True)

    safe_key = "".join(c if c.isalnum() or c in "-_." else "_" for c in artifact_key)
    model_path = model_dir / f"{safe_key}.joblib"
    joblib.dump(model, model_path)

    meta_path = meta_dir / f"{safe_key}.json"
    meta_path.write_text(json.dumps(metadata, indent=2, default=str), encoding="utf-8")
    _CACHE[str(model_path)] = model
    return model_path


def load_model_artifact(model_path: str | Path) -> Any:
    """Lazy-load a persisted model artifact with in-memory caching."""
    key = str(model_path)
    if key not in _CACHE:
        _CACHE[key] = joblib.load(key)
    return _CACHE[key]
