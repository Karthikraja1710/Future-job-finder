# Verified Data Sources & Licenses

| Source | Access | Auth | License | Granularity | Status |
|---|---|---|---|---|---|
| **World Bank Open Data API v2** | REST JSON (`api.worldbank.org/v2`) | None | CC BY 4.0 | Country, annual (2000–2025) | **Verified live (HTTP 200)** |
| **ILOSTAT** | Bulk CSV / SDMX API | None | CC BY 4.0 | Country/occupation (ISCO), annual | Verified via documentation; file upload supported |
| **U.S. BLS** | API v2 / Projections CSV | Optional free key | U.S. Public Domain | U.S. national/SOC/NAICS | Verified via documentation; file upload supported |
| **India PLFS / MoSPI** | CSV/Excel (`mospi.gov.in`, `data.gov.in`) | Portal registration for microdata | GODL-India | India national & state, annual/quarterly | Verified via documentation; file upload supported |
| **O\*NET Database** | CSV/Excel/JSON/SQL download | None | CC BY 4.0 (attribution req.) | Occupation–skill taxonomy | Verified via documentation |
| **ESCO (European Commission)** | CSV package via portal email | Email required | EC Open Reuse | EU/ISCO occupation–skill taxonomy | Verified via documentation |
| **Synthetic Demo Fixture** | `scripts/seed_demo_data.py` | None | MIT (academic fixture) | 12 occupations, 8 industries, India states + USA, 864 postings | Explicitly flagged `is_synthetic=True` |

## Measurement Separation Policy

The platform **never** combines incompatible metrics:
- `unemployment_rate` (% of labour force)
- `youth_unemployment_rate` (% ages 15–24)
- `employment_to_population_ratio` (% population 15+)
- `employment_share_agriculture/industry/services` (% total employment)
- `job_posting_count` (count of postings per period)
- `skill_demand_share` (fraction of postings mentioning skill in a period)
