"""Build the labelled training data from the open Challenge 2019 files.

Run from the project folder (after scripts/download_data.py):
    python scripts/build_dataset.py

Writes (both ignored by git, rebuilt from the raw data in a minute):
  data/processed/challenge_labelled.csv.gz  every column, both hospital systems (notebook 02)
  data/processed/training_A.csv             hospital A, model columns only (notebook 01)
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402

from src.data_prep import FEATURES, prepare  # noqa: E402

RAW = ROOT / "data" / "raw" / "challenge2019"
OUT = ROOT / "data" / "processed"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    both = pd.concat([prepare(RAW / "training_setA", "A"), prepare(RAW / "training_setB", "B")],
                     ignore_index=True)
    both.to_csv(OUT / "challenge_labelled.csv.gz", index=False)

    a = both[both.hospital == "A"]
    a[["patient_id"] + FEATURES + ["status"]].to_csv(OUT / "training_A.csv", index=False)

    for name, part in both.groupby("hospital"):
        share = part.status.value_counts(normalize=True).reindex(["Normal", "Warning", "Critical"])
        print(f"Hospital {name}: {len(part):,} readings from {part.patient_id.nunique():,} patients | "
              + " | ".join(f"{k} {v:.1%}" for k, v in share.items()))
    print("Written to", OUT)


if __name__ == "__main__":
    main()
