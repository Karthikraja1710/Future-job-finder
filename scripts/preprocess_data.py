"""Run standalone preprocessing and quality report on a local CSV/JSON/Excel file."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd

from data_pipeline.preprocessing.cleaning import clean_observation_dataframe
from data_pipeline.preprocessing.normalization import normalize_observations_frame
from data_pipeline.preprocessing.validation import compute_quality_report


def main() -> None:
    parser = argparse.ArgumentParser(description="Preprocess and validate an employment dataset.")
    parser.add_argument("input_file", type=Path)
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()

    suffix = args.input_file.suffix.lower()
    if suffix == ".csv":
        df = pd.read_csv(args.input_file)
    elif suffix == ".json":
        df = pd.read_json(args.input_file)
    else:
        df = pd.read_excel(args.input_file)

    cleaned, stats = clean_observation_dataframe(df)
    cleaned = normalize_observations_frame(cleaned)
    report = compute_quality_report(cleaned, stats)

    out_path = args.output or Path("./data/processed") / f"{args.input_file.stem}_cleaned.csv"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cleaned.to_csv(out_path, index=False)
    print(f"Saved cleaned file to {out_path}")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
