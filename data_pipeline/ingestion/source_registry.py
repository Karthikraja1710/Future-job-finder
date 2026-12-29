"""Registry of verified and documented public labour data sources."""

from __future__ import annotations

from typing import Any

VERIFIED_SOURCES: list[dict[str, Any]] = [
    {
        "code": "world_bank_v2",
        "name": "World Bank Open Data API v2 (ILO Modeled Estimates)",
        "source_type": "api",
        "source_url": "https://api.worldbank.org/v2",
        "license": "CC BY 4.0 (Creative Commons Attribution 4.0 International)",
        "auth_required": False,
        "geographic_coverage": "Global (incl. India, USA, G20)",
        "granularity": "annual",
        "description": (
            "Official World Bank REST API v2 serving modeled ILO labour force indicators "
            "including unemployment rate (SL.UEM.TOTL.ZS), youth unemployment (SL.UEM.1524.ZS), "
            "employment-to-population ratio (SL.EMP.TOTL.SP.ZS), and broad sector employment shares "
            "(agriculture, industry, services)."
        ),
        "limitations": (
            "Country-level annual macroeconomic series only. Does not provide occupation-level "
            "job postings, sub-national Indian state breakdowns, or skill frequencies. "
            "Modeled ILO estimates may differ from national survey releases."
        ),
        "is_synthetic": False,
    },
    {
        "code": "ilostat",
        "name": "ILOSTAT Labour Statistics",
        "source_type": "csv",
        "source_url": "https://ilostat.ilo.org/data/",
        "license": "CC BY 4.0",
        "auth_required": False,
        "geographic_coverage": "Global",
        "granularity": "annual",
        "description": (
            "International Labour Organization central database offering bulk CSV downloads "
            "and SDMX web services for employment by occupation (ISCO) and economic activity (ISIC)."
        ),
        "limitations": (
            "Reporting lag varies by country; breaks in survey methodology can affect multi-year "
            "comparisons. Live SDMX automated sync requires indicator-specific key mapping."
        ),
        "is_synthetic": False,
    },
    {
        "code": "us_bls",
        "name": "U.S. Bureau of Labor Statistics (BLS)",
        "source_type": "api",
        "source_url": "https://www.bls.gov/developers/",
        "license": "U.S. Public Domain (cite BLS; do not use logos)",
        "auth_required": False,
        "geographic_coverage": "United States",
        "granularity": "annual",
        "description": (
            "Employment Projections and labour series using SOC occupations and NAICS industries. "
            "Optional free API registration key increases daily query quota."
        ),
        "limitations": (
            "Covers United States only; SOC taxonomy requires crosswalk mapping to compare with "
            "India NCO or international ISCO-08 classifications."
        ),
        "is_synthetic": False,
    },
    {
        "code": "india_plfs",
        "name": "India Periodic Labour Force Survey (PLFS / MoSPI)",
        "source_type": "csv",
        "source_url": "https://www.mospi.gov.in/",
        "license": "GODL-India (Government Open Data License - India)",
        "auth_required": False,
        "geographic_coverage": "India (National & State)",
        "granularity": "quarterly",
        "description": (
            "Official NSSO/MoSPI survey tracking LFPR, WPR, and unemployment rate in rural "
            "and urban India. Import supported via CSV/Excel exports from MoSPI/eSankhyiki/data.gov.in."
        ),
        "limitations": (
            "Unit-level microdata requires portal registration. Survey cadence changed recently "
            "between annual and higher-frequency CWS bulletins; preserve definitions when comparing."
        ),
        "is_synthetic": False,
    },
    {
        "code": "onet_taxonomy",
        "name": "O*NET Database (Occupation-Skill Taxonomy)",
        "source_type": "csv",
        "source_url": "https://www.onetcenter.org/database.html",
        "license": "CC BY 4.0 (attribution required)",
        "auth_required": False,
        "geographic_coverage": "United States (cross-walkable taxonomy)",
        "granularity": "annual",
        "description": (
            "U.S. Department of Labor taxonomy mapping occupations to skills, knowledge, abilities, "
            "and technology requirements."
        ),
        "limitations": "Taxonomy snapshot — not a time-series demand count dataset.",
        "is_synthetic": False,
    },
    {
        "code": "esco_taxonomy",
        "name": "ESCO (European Skills, Competences, Qualifications & Occupations)",
        "source_type": "csv",
        "source_url": "https://esco.ec.europa.eu/",
        "license": "European Commission Open Reuse / Legal Notice",
        "auth_required": True,
        "geographic_coverage": "European Union (ISCO-linked)",
        "granularity": "annual",
        "description": (
            "Multilingual CSV classification of occupations, essential/optional skills, and ISCO groups. "
            "Portal requires submitting an email address to receive the download link."
        ),
        "limitations": "Taxonomy only; manual portal export required due to email delivery gate.",
        "is_synthetic": False,
    },
    {
        "code": "macro_forecast_2026",
        "name": "Estimated 2026 Labour Indicators (Model Forecast from World Bank 2000-2025)",
        "source_type": "synthetic",
        "source_url": "https://api.worldbank.org/v2",
        "license": "Derivative Forecast Estimate (MIT; based on CC BY 4.0 World Bank data)",
        "auth_required": False,
        "geographic_coverage": "IND, USA, GBR, CAN, DEU, AUS, JPN, BRA, SGP, FRA",
        "granularity": "annual",
        "description": (
            "Separate 2026 macro labour indicator dataset generated by chronological time-series "
            "forecasting (Naive, Drift, Moving Average, Linear Ridge, ETS/ARIMA selected by lowest "
            "validation RMSE) trained strictly on actual World Bank 2000-2025 observations."
        ),
        "limitations": (
            "FORECAST / ESTIMATED — NOT OFFICIAL WORLD BANK 2026 DATA. Tagged is_synthetic=True "
            "so it is never conflated with actual historical observations. Automatically replaced "
            "row-by-row when official 2026 World Bank data is ingested."
        ),
        "is_synthetic": True,
    },
    {
        "code": "synthetic_demo",
        "name": "Synthetic Demonstration Dataset (Explicitly Labeled)",
        "source_type": "synthetic",
        "source_url": None,
        "license": "Internal Academic Demo Fixture (MIT)",
        "auth_required": False,
        "geographic_coverage": "India (National & 6 States) + USA Benchmark",
        "granularity": "monthly",
        "description": (
            "Deterministically generated (seed=42) multi-year monthly employment, job-posting, "
            "industry, and job-description skill dataset created ONLY to demonstrate end-to-end "
            "forecasting, turning-point detection, NLP extraction, career recommendations, and "
            "dashboard visualizations when licensed granular job-posting feeds are unavailable."
        ),
        "limitations": (
            "SYNTHETIC DATA — NOT REAL-WORLD LABOUR STATISTICS. Values reflect scripted trends, "
            "seasonality, and noise for academic software validation and must never be cited as "
            "empirical labour-market evidence."
        ),
        "is_synthetic": True,
    },
]
