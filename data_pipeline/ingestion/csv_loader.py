"""CSV, JSON, and Excel file ingestion loader with strict metadata capture."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from data_pipeline.ingestion.base import (
    BaseLoader,
    DatasetMetadata,
    RawDatasetBundle,
    compute_sha256,
)

SUPPORTED_EXTENSIONS = {".csv", ".json", ".xlsx", ".xls"}


class FileLoader(BaseLoader):
    """Loads structured employment or job-posting datasets from local files."""

    def __init__(self, file_path: Path, metadata: DatasetMetadata) -> None:
        self.file_path = Path(file_path)
        self.metadata = metadata

    def load(self) -> RawDatasetBundle:
        if not self.file_path.exists():
            raise FileNotFoundError(f"Dataset file not found: {self.file_path}")

        suffix = self.file_path.suffix.lower()
        if suffix not in SUPPORTED_EXTENSIONS:
            raise ValueError(
                f"Unsupported file type '{suffix}'. Allowed: {sorted(SUPPORTED_EXTENSIONS)}"
            )

        if suffix == ".csv":
            df = pd.read_csv(self.file_path)
        elif suffix == ".json":
            df = pd.read_json(self.file_path)
        else:
            df = pd.read_excel(self.file_path, engine="openpyxl")

        if df.empty:
            raise ValueError(f"Uploaded dataset '{self.file_path.name}' contains zero rows.")

        checksum = compute_sha256(self.file_path)
        return RawDatasetBundle(
            dataframe=df,
            metadata=self.metadata,
            raw_file_path=self.file_path,
            checksum_sha256=checksum,
        )
