"""Abstract data ingestion interface and immutable snapshot utilities."""

from __future__ import annotations

import hashlib
import json
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import pandas as pd


@dataclass
class DatasetMetadata:
    """Standard metadata captured for every imported dataset."""

    source_code: str
    source_name: str
    dataset_name: str
    source_url: str | None = None
    license: str | None = None
    publication_date: date | None = None
    retrieval_date: datetime = field(default_factory=lambda: datetime.now(UTC))
    observation_start: date | None = None
    observation_end: date | None = None
    geographic_coverage: str | None = None
    granularity: str = "monthly"
    measurement_type: str = "job_posting_count"
    version_tag: str = "v1.0"
    is_synthetic: bool = False
    limitations: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class RawDatasetBundle:
    """Container returned by every ingestion loader."""

    dataframe: pd.DataFrame
    metadata: DatasetMetadata
    raw_file_path: Path | None = None
    checksum_sha256: str | None = None


def compute_sha256(path: Path) -> str:
    """Compute SHA-256 hex digest for a file."""
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def persist_raw_snapshot(
    df: pd.DataFrame,
    metadata: DatasetMetadata,
    data_dir: Path,
    filename_prefix: str | None = None,
) -> tuple[Path, str]:
    """Save raw immutable CSV snapshot and companion JSON metadata file."""
    raw_dir = data_dir / "raw"
    meta_dir = data_dir / "metadata"
    raw_dir.mkdir(parents=True, exist_ok=True)
    meta_dir.mkdir(parents=True, exist_ok=True)

    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    prefix = filename_prefix or f"{metadata.source_code}_{metadata.version_tag}"
    safe_prefix = "".join(c if c.isalnum() or c in "-_." else "_" for c in prefix)

    raw_path = raw_dir / f"{safe_prefix}_{stamp}.csv"
    df.to_csv(raw_path, index=False)
    checksum = compute_sha256(raw_path)

    meta_payload = {
        "source_code": metadata.source_code,
        "source_name": metadata.source_name,
        "dataset_name": metadata.dataset_name,
        "source_url": metadata.source_url,
        "license": metadata.license,
        "publication_date": metadata.publication_date.isoformat() if metadata.publication_date else None,
        "retrieval_date": metadata.retrieval_date.isoformat(),
        "observation_start": metadata.observation_start.isoformat() if metadata.observation_start else None,
        "observation_end": metadata.observation_end.isoformat() if metadata.observation_end else None,
        "geographic_coverage": metadata.geographic_coverage,
        "granularity": metadata.granularity,
        "measurement_type": metadata.measurement_type,
        "version_tag": metadata.version_tag,
        "is_synthetic": metadata.is_synthetic,
        "limitations": metadata.limitations,
        "record_count": int(len(df)),
        "raw_file_path": str(raw_path),
        "checksum_sha256": checksum,
        "extra": metadata.extra,
    }
    meta_path = meta_dir / f"{safe_prefix}_{stamp}.json"
    meta_path.write_text(json.dumps(meta_payload, indent=2), encoding="utf-8")
    return raw_path, checksum


class BaseLoader(ABC):
    """Base contract for all dataset ingestion loaders."""

    @abstractmethod
    def load(self) -> RawDatasetBundle:
        """Fetch or read raw data and return a RawDatasetBundle."""
