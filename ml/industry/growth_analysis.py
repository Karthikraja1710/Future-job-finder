"""Industry growth analytics: YoY, MoM, CAGR, rolling growth, acceleration, volatility, classification."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd


def analyze_industry_growth(
    dates: list | pd.DatetimeIndex,
    values: list[float] | np.ndarray,
    forecast_values: list[float] | np.ndarray | None = None,
    forecast_dates: list | None = None,
    granularity: str = "monthly",
) -> dict[str, Any]:
    """Compute statistically supported growth metrics and classify an industry trend regime."""
    if len(values) < 4:
        return {
            "classification": "insufficient_evidence",
            "yoy_growth_pct": None,
            "mom_growth_pct": None,
            "cagr_pct": None,
            "rolling_growth_pct": None,
            "acceleration": None,
            "volatility": None,
            "forecast_cagr_pct": None,
            "uncertainty_level": "high",
            "summary": f"Only {len(values)} observations available; insufficient evidence to classify growth regime.",
            "details": {},
        }

    dt_idx = pd.to_datetime(dates)
    s = pd.Series(np.asarray(values, dtype=float), index=dt_idx).sort_index()
    y = s.values

    years_span = max((s.index[-1] - s.index[0]).days / 365.25, 0.25)
    cagr = None
    if y[0] > 1e-6 and y[-1] > 0:
        cagr = float(((y[-1] / y[0]) ** (1.0 / years_span) - 1.0) * 100.0)

    mom = None
    yoy = None
    if granularity == "monthly":
        if len(y) >= 2 and abs(y[-2]) > 1e-6:
            mom = float((y[-1] - y[-2]) / y[-2] * 100.0)
        if len(y) >= 13 and abs(y[-13]) > 1e-6:
            yoy = float((y[-1] - y[-13]) / y[-13] * 100.0)
        elif len(y) >= 12 and abs(y[0]) > 1e-6:
            yoy = float((y[-1] - y[0]) / y[0] * 100.0)
    else:
        if len(y) >= 2 and abs(y[-2]) > 1e-6:
            yoy = float((y[-1] - y[-2]) / y[-2] * 100.0)

    # Rolling smoothed growth rate & acceleration (compare recent vs earlier half of changes)
    pct_changes = pd.Series(y).pct_change().replace([np.inf, -np.inf], np.nan).dropna()
    volatility = float(pct_changes.std() * 100.0) if len(pct_changes) >= 2 else 0.0

    rolling_growth = None
    acceleration = None
    if granularity == "monthly" and len(y) >= 24:
        prev_12 = float(np.mean(y[-24:-12]))
        last_12 = float(np.mean(y[-12:]))
        rolling_growth = ((last_12 - prev_12) / prev_12 * 100.0) if prev_12 > 1e-6 else None
        if len(y) >= 36:
            early_12 = float(np.mean(y[-36:-24]))
            g_prev = ((prev_12 - early_12) / early_12 * 100.0) if early_12 > 1e-6 else 0.0
            g_curr = rolling_growth or 0.0
            acceleration = round(float(g_curr - g_prev), 3)
    elif len(pct_changes) >= 4:
        half = len(pct_changes) // 2
        g_early = float(pct_changes.iloc[:half].mean() * 100.0)
        g_late = float(pct_changes.iloc[half:].mean() * 100.0)
        rolling_growth = round(g_late, 3)
        acceleration = round(g_late - g_early, 3)

    fc_cagr = None
    if forecast_values is not None and len(forecast_values) >= 2 and y[-1] > 1e-6:
        fv = np.asarray(forecast_values, dtype=float)
        if forecast_dates is not None and len(forecast_dates) == len(fv):
            f_span = max((pd.to_datetime(forecast_dates[-1]) - s.index[-1]).days / 365.25, 0.25)
        else:
            f_span = len(fv) / (12.0 if granularity == "monthly" else 1.0)
        if fv[-1] > 0:
            fc_cagr = float(((fv[-1] / y[-1]) ** (1.0 / max(f_span, 0.25)) - 1.0) * 100.0)

    # Regime classification grounded in growth rate + acceleration
    primary_rate = rolling_growth if rolling_growth is not None else (yoy if yoy is not None else (cagr or 0.0))
    accel = acceleration or 0.0
    if primary_rate >= 10.0 and accel >= -2.0:
        classification = "emerging"
    elif primary_rate >= 3.0 and accel < -3.5:
        classification = "slowing"
    elif primary_rate >= 2.5:
        classification = "growing"
    elif -2.0 <= primary_rate < 2.5:
        classification = "slowing" if accel < -2.0 else "stable"
    else:
        classification = "declining"

    uncertainty = "low" if volatility < 5.0 else ("moderate" if volatility < 12.0 else "high")
    summary = (
        f"Classified as '{classification}' based on recent growth of {primary_rate:.1f}% "
        f"(CAGR {cagr:.1f}%" if cagr is not None else f"Classified as '{classification}'"
    )
    if cagr is not None:
        summary += f", acceleration {accel:+.1f} pp, volatility {volatility:.1f}%)."
    else:
        summary += f", volatility {volatility:.1f}%)."

    return {
        "classification": classification,
        "yoy_growth_pct": round(yoy, 2) if yoy is not None else None,
        "mom_growth_pct": round(mom, 2) if mom is not None else None,
        "cagr_pct": round(cagr, 2) if cagr is not None else None,
        "rolling_growth_pct": round(rolling_growth, 2) if rolling_growth is not None else None,
        "acceleration": round(acceleration, 2) if acceleration is not None else None,
        "volatility": round(volatility, 2),
        "forecast_cagr_pct": round(fc_cagr, 2) if fc_cagr is not None else None,
        "uncertainty_level": uncertainty,
        "summary": summary,
        "details": {"n_observations": len(y), "years_span": round(years_span, 2), "primary_rate_pct": round(primary_rate, 2)},
    }
