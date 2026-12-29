"""Deterministic non-LLM structured response generator grounded strictly in retrieved evidence."""

from __future__ import annotations

from chatbot.evidence import EvidenceBundle
from chatbot.providers.base import BaseLLMProvider


class DeterministicFallbackProvider(BaseLLMProvider):
    provider_name = "fallback"

    def generate(self, question: str, bundle: EvidenceBundle) -> str:
        if not bundle.facts:
            return (
                "I could not find stored observations or model outputs matching that question yet. "
                "Try importing a dataset or seeding the demonstration dataset, then ask again. "
                "I do not invent missing employment statistics or unsupported predictions."
            )

        lines: list[str] = []
        if bundle.has_synthetic_data:
            lines.append("**Data Disclosure:** Some or all figures below come from the **labeled synthetic demonstration dataset** (`is_synthetic=True`), not real-world statistics.\n")

        if bundle.intent in ("occupation_forecast", "occupation_compare", "general_overview"):
            lines.append("**Stored Occupation Demand Forecasts (Model Estimates):**")
            for f in bundle.facts:
                g = f"{f['growth_pct']:+.1f}%" if f.get("growth_pct") is not None else "N/A"
                lines.append(
                    f"- **{f['occupation']}** (`{f['measurement_type']}`): last observed "
                    f"**{f['last_observed_value']}** ({f['last_observed_date']}) → projected "
                    f"**{f['forecast_value']}** ({f['forecast_end_date']}, **{g}**), "
                    f"{int(f['interval_coverage']*100)}% PI `[{f['lower_bound']}, {f['upper_bound']}]` "
                    f"via `{f['model_name']}` (val RMSE={f['val_rmse']})."
                )
        elif bundle.intent == "industry_outlook":
            lines.append("**Industry Growth Analysis & Regime Classifications:**")
            for f in bundle.facts:
                yoy = f"{f['yoy_growth_pct']:+.1f}%" if f.get("yoy_growth_pct") is not None else "N/A"
                cagr = f"{f['cagr_pct']:+.1f}%" if f.get("cagr_pct") is not None else "N/A"
                fc_cagr = f"{f['forecast_cagr_pct']:+.1f}%" if f.get("forecast_cagr_pct") is not None else "N/A"
                lines.append(
                    f"- **{f['industry']}** — *{f['classification']}* | YoY: {yoy}, Hist. CAGR: {cagr}, "
                    f"Forecast CAGR: {fc_cagr} | Uncertainty: {f['uncertainty_level']} ({f['period']})."
                )
        elif bundle.intent == "industry_turning_points":
            lines.append("**Statistically Supported Industry Turning Points & Slowdowns:**")
            for f in bundle.facts:
                kind = "Observed Historical" if f["point_type"] == "observed_historical" else "Forecast Window"
                lines.append(
                    f"- **{f['industry']}** ({kind} — *{f['direction']}* around **{f['estimated_date']}**, "
                    f"window `{f['window']}`, confidence {f['confidence']}): {f['evidence']}"
                )
        elif bundle.intent == "skill_demand":
            lines.append("**Skill Demand & Requirements (Normalized Demand Shares):**")
            for f in bundle.facts[:8]:
                if "occupation_core_skills" in f:
                    lines.append(f"- Core skills for **{f['occupation_core_skills']}**: {', '.join(f['skills'])}.")
                else:
                    lines.append(
                        f"- **{f['skill']}** ({f['category']}): **{f['latest_demand_share_pct']}%** share "
                        f"as of {f['latest_period']} ({f['change_pp']:+.2f} pp vs start)."
                    )
        elif bundle.intent == "location_compare":
            lines.append("**Cross-Country Macroeconomic Comparison (World Bank / ILO Estimates):**")
            for f in bundle.facts:
                lines.append(
                    f"- **{f['location']}**: {f['value']}% ({f['measurement_type']}, {f['period']})."
                )
            lines.append("\n*Comparability note:* Country estimates use harmonized modeled ILO definitions; check observation periods before drawing direct conclusions.")
        elif bundle.intent == "model_metrics":
            lines.append("**Selected Model Evaluation Summary:**")
            for f in bundle.facts:
                cov = f"{f['interval_coverage']*100:.0f}%" if f.get("interval_coverage") is not None else "N/A"
                lines.append(
                    f"- **{f['target']}** — `{f['model_name']}` ({f['family']}): val RMSE={f['val_rmse']}, "
                    f"test RMSE={f['test_rmse']}, sMAPE={f['smape']}%, PI coverage={cov} "
                    f"(trained {f['train_period']})."
                )
        elif bundle.intent == "data_sources":
            lines.append("**Registered Data Sources & Licenses:**")
            for f in bundle.facts:
                tag = "[SYNTHETIC]" if f["is_synthetic"] else "[REAL]"
                lines.append(f"- {tag} **{f['name']}** — License: {f['license']} | Coverage: {f['coverage']}.")

        lines.append(f"\n> {bundle.uncertainty_note}")
        return "\n".join(lines)
