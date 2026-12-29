"""Model comparison and selection based on validation performance against baselines."""

from __future__ import annotations

from typing import Any


def select_best_model(candidates: list[dict[str, Any]]) -> tuple[dict[str, Any] | None, str]:
    """Select the model with lowest validation RMSE (tie-break by sMAPE, then simplicity)."""
    valid = [
        c for c in candidates
        if c.get("val_metrics") and c["val_metrics"].get("rmse") is not None
    ]
    if not valid:
        return None, "No candidate model produced valid validation metrics."

    family_rank = {"baseline": 0, "statistical": 1, "ml": 2}
    ranked = sorted(
        valid,
        key=lambda c: (
            float(c["val_metrics"]["rmse"]),
            float(c["val_metrics"].get("smape") or 1e9),
            family_rank.get(c.get("model_family", "ml"), 3),
        ),
    )
    winner = ranked[0]
    baselines = [c for c in valid if c.get("model_family") == "baseline"]
    best_baseline = (
        min(baselines, key=lambda c: float(c["val_metrics"]["rmse"])) if baselines else None
    )

    if best_baseline and winner["model_name"] == best_baseline["model_name"]:
        reason = (
            f"Selected baseline '{winner['model_name']}' (validation RMSE="
            f"{winner['val_metrics']['rmse']:.3f}) because it outperformed or matched more "
            "complex statistical/ML candidates on this series."
        )
    elif best_baseline:
        base_rmse = float(best_baseline["val_metrics"]["rmse"])
        win_rmse = float(winner["val_metrics"]["rmse"])
        pct = ((base_rmse - win_rmse) / base_rmse * 100.0) if base_rmse > 1e-9 else 0.0
        reason = (
            f"Selected '{winner['model_name']}' ({winner['model_family']}) with validation "
            f"RMSE={win_rmse:.3f}, improving {pct:.1f}% over best baseline "
            f"'{best_baseline['model_name']}' (RMSE={base_rmse:.3f})."
        )
    else:
        reason = (
            f"Selected '{winner['model_name']}' with lowest validation RMSE="
            f"{winner['val_metrics']['rmse']:.3f}."
        )
    return winner, reason
