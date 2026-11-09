"""Accuracy of the deployed model on the three test sets, saved for the dashboard's Accuracy page.

Test sets (none of these patients was used for training):
  * A: unseen patients   - 20% of hospital A patients, the same split as notebook 02 (seed 42)
  * B: other hospital    - every hospital B patient (Challenge 2019)
  * eICU                 - ICU stays from a different database (eICU demo)

    python experiments/accuracy_report.py      -> models/test_results.json
"""
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import joblib  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.metrics import accuracy_score, confusion_matrix, precision_score, recall_score  # noqa: E402
from sklearn.model_selection import GroupShuffleSplit  # noqa: E402

from experiments.external_eicu import eicu_hourly  # noqa: E402
from src.data_prep import FEATURES  # noqa: E402

ORDER = ["Normal", "Warning", "Critical"]


def results(model, threshold, part):
    crit = list(model.classes_).index("Critical")
    proba = model.predict_proba(part[FEATURES])
    pred = np.where(proba[:, crit] >= threshold, "Critical", np.array(model.classes_)[proba.argmax(1)])
    y = part.status.to_numpy()
    normal = y == "Normal"
    return {"patients": int(part.patient_id.nunique()), "readings": int(len(part)),
            "accuracy": round(accuracy_score(y, pred), 3),
            "recall_critical": round(recall_score(y, pred, labels=["Critical"], average="macro"), 3),
            "precision_critical": round(precision_score(y, pred, labels=["Critical"], average="macro"), 3),
            "recall_warning": round(recall_score(y, pred, labels=["Warning"], average="macro"), 3),
            "false_critical_per_100_normal": round(100 * ((pred == "Critical") & normal).sum() / normal.sum(), 3),
            "confusion": confusion_matrix(y, pred, labels=ORDER).tolist()}


def main():
    model = joblib.load(ROOT / "models" / "smart_vitals_model.joblib")
    threshold = json.loads((ROOT / "models" / "smart_vitals_model.json").read_text())["critical_threshold"]
    data = pd.read_csv(ROOT / "data" / "processed" / "challenge_labelled.csv.gz")
    A, B = data[data.hospital == "A"], data[data.hospital == "B"]
    _, keep = next(GroupShuffleSplit(1, test_size=0.2, random_state=42).split(A, groups=A.patient_id))
    out = {"made": date.today().isoformat(), "labels": ORDER, "critical_threshold": threshold, "tests": {
        "Unseen patients (hospital A)": results(model, threshold, A.iloc[keep]),
        "Another hospital (hospital B)": results(model, threshold, B),
        "Another database (eICU)": results(model, threshold, eicu_hourly())}}
    (ROOT / "models" / "test_results.json").write_text(json.dumps(out, indent=2))
    for name, r in out["tests"].items():
        print(f"{name:<32} recall Critical {r['recall_critical']:.3f}  precision {r['precision_critical']:.3f}  "
              f"accuracy {r['accuracy']:.3f}  ({r['patients']:,} patients)")


if __name__ == "__main__":
    main()
