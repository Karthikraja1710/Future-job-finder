"""Documented public REST API loaders (World Bank Open Data API v2)."""

from __future__ import annotations

from datetime import UTC, date, datetime
from pathlib import Path

import httpx
import pandas as pd

from data_pipeline.ingestion.base import (
    BaseLoader,
    DatasetMetadata,
    RawDatasetBundle,
    persist_raw_snapshot,
)

# Verified World Bank API v2 labour indicators (modeled ILO estimates, CC BY 4.0)
WORLD_BANK_INDICATORS: dict[str, tuple[str, str, str]] = {
    "SL.UEM.TOTL.ZS": ("unemployment_rate", "percent_of_labor_force", "Unemployment Rate (Total)"),
    "SL.UEM.1524.ZS": (
        "youth_unemployment_rate",
        "percent_of_youth_labor_force",
        "Youth Unemployment Rate (15-24)",
    ),
    "SL.EMP.TOTL.SP.ZS": (
        "employment_to_population_ratio",
        "percent_of_population_15_plus",
        "Employment-to-Population Ratio (15+)",
    ),
    "SL.AGR.EMPL.ZS": (
        "employment_share_agriculture",
        "percent_of_total_employment",
        "Employment Share - Agriculture",
    ),
    "SL.IND.EMPL.ZS": (
        "employment_share_industry",
        "percent_of_total_employment",
        "Employment Share - Industry",
    ),
    "SL.SRV.EMPL.ZS": (
        "employment_share_services",
        "percent_of_total_employment",
        "Employment Share - Services",
    ),
}

DEFAULT_COUNTRIES = ["IND", "USA", "GBR", "CAN", "DEU", "AUS", "JPN", "BRA", "SGP", "FRA"]


def current_utc_year() -> int:
    """Return the current calendar year in UTC."""
    return datetime.now(UTC).year


class WorldBankAPILoader(BaseLoader):
    """Fetches real macroeconomic employment indicators from World Bank API v2."""

    BASE_URL = "https://api.worldbank.org/v2"

    def __init__(
        self,
        countries: list[str] | None = None,
        indicators: list[str] | None = None,
        start_year: int = 2000,
        end_year: int | None = None,
        timeout_seconds: float = 35.0,
        data_dir: Path | None = None,
    ) -> None:
        self.countries = countries or DEFAULT_COUNTRIES
        self.indicators = indicators or list(WORLD_BANK_INDICATORS.keys())
        self.start_year = start_year
        self.end_year = end_year if end_year is not None else current_utc_year()
        if self.end_year < self.start_year:
            raise ValueError(f"end_year ({self.end_year}) cannot be earlier than start_year ({self.start_year}).")
        self.timeout_seconds = timeout_seconds
        self.data_dir = data_dir or Path("./data")

    def load(self) -> RawDatasetBundle:
        rows: list[dict] = []
        country_str = ";".join(c.lower() for c in self.countries)
        last_updated: str | None = None

        with httpx.Client(timeout=self.timeout_seconds, follow_redirects=True) as client:
            for ind_code in self.indicators:
                meta_tuple = WORLD_BANK_INDICATORS.get(ind_code)
                if not meta_tuple:
                    continue
                meas_type, unit, label = meta_tuple
                url = (
                    f"{self.BASE_URL}/country/{country_str}/indicator/{ind_code}"
                    f"?format=json&date={self.start_year}:{self.end_year}&per_page=1000"
                )
                resp = None
                for attempt in range(2):
                    try:
                        resp = client.get(url)
                        resp.raise_for_status()
                        break
                    except httpx.TimeoutException:
                        if attempt == 1:
                            raise
                assert resp is not None
                payload = resp.json()

                if not isinstance(payload, list) or len(payload) < 2 or not payload[1]:
                    continue

                if isinstance(payload[0], dict) and payload[0].get("lastupdated"):
                    last_updated = payload[0]["lastupdated"]

                for item in payload[1]:
                    val = item.get("value")
                    yr = item.get("date")
                    if val is None or not yr:
                        continue
                    country_info = item.get("country") or {}
                    iso3 = item.get("countryiso3code") or ""
                    if not iso3:
                        continue
                    rows.append(
                        {
                            "location_code": iso3.upper(),
                            "location_name": country_info.get("value", iso3),
                            "country_code": iso3.upper(),
                            "country_name": country_info.get("value", iso3),
                            "observation_period": f"{yr}-01-01",
                            "granularity": "annual",
                            "measurement_type": meas_type,
                            "measurement_value": float(val),
                            "measurement_unit": unit,
                            "indicator_code": ind_code,
                            "indicator_label": label,
                            "is_synthetic": False,
                        }
                    )

        if not rows:
            raise RuntimeError("World Bank API returned zero valid labour indicator observations.")

        df = pd.DataFrame(rows)
        min_period = date.fromisoformat(str(df["observation_period"].min()))
        max_period = date.fromisoformat(str(df["observation_period"].max()))
        pub_date = None
        if last_updated:
            try:
                pub_date = date.fromisoformat(last_updated)
            except ValueError:
                pub_date = None

        metadata = DatasetMetadata(
            source_code="world_bank_v2",
            source_name="World Bank Open Data API v2 (ILO Modeled Estimates)",
            dataset_name=f"World Bank Labour Indicators ({min_period.year}-{max_period.year})",
            source_url=self.BASE_URL,
            license="CC BY 4.0",
            publication_date=pub_date,
            retrieval_date=datetime.now(UTC),
            observation_start=min_period,
            observation_end=max_period,
            geographic_coverage=", ".join(self.countries),
            granularity="annual",
            measurement_type="macro_labor_indicators",
            version_tag=f"wb-{min_period.year}-{max_period.year}",
            is_synthetic=False,
            limitations=(
                "Country-level modeled ILO annual estimates. Do not compare directly with "
                "job-posting counts or treat as occupation-level demand. "
                f"Latest available year returned by API: {max_period.year} (requested through {self.end_year})."
            ),
            extra={
                "indicators": self.indicators,
                "last_updated": last_updated,
                "requested_start_year": self.start_year,
                "requested_end_year": self.end_year,
                "latest_available_year": max_period.year,
            },
        )
        raw_path, checksum = persist_raw_snapshot(df, metadata, self.data_dir, "world_bank_labor")
        return RawDatasetBundle(
            dataframe=df,
            metadata=metadata,
            raw_file_path=raw_path,
            checksum_sha256=checksum,
        )
