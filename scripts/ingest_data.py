"""Fetch real macroeconomic employment data from World Bank Open Data API v2."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config.settings import get_settings
from app.database.base import Base
from app.database.session import engine, session_scope
from data_pipeline.ingestion.api_loader import WorldBankAPILoader
from data_pipeline.pipeline import ingest_observation_bundle


def main() -> None:
    settings = get_settings()
    settings.ensure_directories()
    Base.metadata.create_all(bind=engine)

    loader = WorldBankAPILoader(start_year=2000, end_year=None, data_dir=settings.data_dir)
    bundle = loader.load()
    print(
        f"Fetched {len(bundle.dataframe)} real rows from World Bank API v2 "
        f"(requested through {loader.end_year}, latest available: {bundle.metadata.observation_end}) "
        f"-> {bundle.raw_file_path}"
    )

    with session_scope() as db:
        run = ingest_observation_bundle(
            db,
            bundle,
            trigger_type="cli_api",
            processed_dir=settings.data_dir / "processed",
        )
        print(
            f"IngestionRun #{run.id} [{run.status}]: "
            f"read={run.records_read}, inserted={run.records_inserted}, "
            f"updated={run.records_updated}, skipped={run.records_skipped}"
        )


if __name__ == "__main__":
    main()
