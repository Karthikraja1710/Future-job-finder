"""Entity, geography, and measurement normalization helpers."""

from __future__ import annotations

import pandas as pd

from data_pipeline.preprocessing.taxonomies import (
    OCCUPATION_TAXONOMY,
    normalize_location_code,
)

_TITLE_ALIAS_MAP: dict[str, str] = {}
for occ in OCCUPATION_TAXONOMY:
    _TITLE_ALIAS_MAP[occ["title"].lower()] = occ["code"]
    _TITLE_ALIAS_MAP[occ["code"].lower()] = occ["code"]
    for alias in occ.get("aliases", []):
        _TITLE_ALIAS_MAP[alias.lower()] = occ["code"]


def normalize_occupation_title(raw_title: str | None) -> str | None:
    """Map raw job titles or aliases to canonical occupation codes when matched."""
    if not raw_title:
        return None
    key = raw_title.strip().lower()
    if key in _TITLE_ALIAS_MAP:
        return _TITLE_ALIAS_MAP[key]
    for alias, code in _TITLE_ALIAS_MAP.items():
        if alias in key:
            return code
    return None


def normalize_observations_frame(df: pd.DataFrame) -> pd.DataFrame:
    """Apply consistent normalization to cleaned observation rows."""
    if df.empty:
        return df.copy()
    out = df.copy()
    if "location_code" in out.columns:
        out["location_code"] = out["location_code"].astype(str).map(normalize_location_code)
    if "granularity" not in out.columns:
        out["granularity"] = "annual"
    else:
        out["granularity"] = out["granularity"].fillna("annual").astype(str).str.lower()
    if "measurement_type" not in out.columns:
        out["measurement_type"] = "employment_count"
    else:
        out["measurement_type"] = out["measurement_type"].fillna("employment_count").astype(str).str.strip().str.lower()
    if "measurement_unit" not in out.columns:
        out["measurement_unit"] = "units"
    if "is_synthetic" not in out.columns:
        out["is_synthetic"] = False
    return out
