"""Train forecasting models, run rolling backtesting, persist forecasts & industry turning points."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import app.database.models  # noqa: F401
from app.config.settings import get_settings
from app.database.session import session_scope
from ml.training.trainer import train_all_supported_models


def main() -> None:
    settings = get_settings()
    settings.ensure_directories()
    with session_scope() as db:
        summary = train_all_supported_models(
            db=db,
            artifacts_dir=settings.artifacts_dir,
            monthly_horizon=36,
            annual_horizon=5,
        )
    print("Training complete:")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
