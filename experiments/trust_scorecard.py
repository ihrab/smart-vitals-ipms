"""Trust scorecard (Week 10, NIST AI RMF): is the model good for EVERY group, and when a sensor fails?

Accuracy is the first row of the scorecard, not the whole of it. On the same unseen test patients as the model's
results (notebook 02), recall for Critical is reported:
  * by group:      age under 65 / 65 and over, female / male          (fair: the same recall for each group)
  * by robustness: with SpO2, blood pressure or temperature missing    (safe: when a sensor drops out)
for the bedside model and for the community kits (watch, watch + BP bracelet).

    python experiments/trust_scorecard.py   -> docs/results/trust_scorecard.md and "trust" in models/test_results.json
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import joblib  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from experiments.watch_model import KITS, kit_score, split_patients, watch_score  # noqa: E402
from src.data_prep import FEATURES  # noqa: E402
from src.devices import WATCH_ALERT_SCORE  # noqa: E402
from src.news2 import score_table  # noqa: E402

SAFETY_NET_SCORE = 5      # NEWS2 "urgent response" level (RCP, 2017), on the vitals that are still there

DROP = {"SpO2 missing": ["spo2", "spo2_change", "spo2_avg_3"],
        "blood pressure missing": ["systolic_bp", "diastolic_bp", "sbp_change", "sbp_avg_3"],
        "temperature missing": ["temperature"]}


def recall(flagged, part):
    critical = (part.status == "Critical").to_numpy()
    return round(float(flagged[critical].mean()), 3) if critical.any() else None, int(critical.sum())


def main():
    data = pd.read_csv(ROOT / "data" / "processed" / "challenge_labelled.csv.gz")
    _, test_A = split_patients(data[data.hospital == "A"], 0.2, 42)
    B = data[data.hospital == "B"]
    model = joblib.load(ROOT / "models" / "smart_vitals_model.joblib")
    info = json.loads((ROOT / "models" / "smart_vitals_model.json").read_text())
    crit = list(model.classes_).index("Critical")
    bracelet_vitals, bracelet_at = KITS["watch + BP bracelet"]

    def bedside(p):
        return model.predict_proba(p[FEATURES])[:, crit] >= info["critical_threshold"]

    def with_safety_net(p):
        """The model, plus: when SpO2 or blood pressure is missing, NEWS2 points of what is left, flag at 5."""
        missing = p[["spo2", "systolic_bp"]].isna().any(axis=1).to_numpy()
        points = score_table(p[["heart_rate", "spo2", "systolic_bp", "temperature"]]).total.to_numpy()
        return bedside(p) | (missing & (points >= SAFETY_NET_SCORE))

    deciders = {
        "bedside model": bedside,
        "bedside model + safety net": with_safety_net,
        "watch (HR + SpO2)": lambda p: watch_score(p) >= WATCH_ALERT_SCORE,
        "watch + BP bracelet": lambda p: kit_score(p, bracelet_vitals) >= bracelet_at,
    }
    rows = []
    for set_name, part in {"Unseen patients (hospital A)": test_A, "Another hospital (hospital B)": B}.items():
        groups = {"everyone": part, "age under 65": part[part.age < 65], "age 65 and over": part[part.age >= 65],
                  "female": part[part.gender == 0], "male": part[part.gender == 1]}
        for name, decide in deciders.items():
            row = {"test set": set_name, "decision": name}
            for g, sub in groups.items():
                row[g], _ = recall(decide(sub), sub)
            for d, cols in DROP.items():
                broken = part.copy()
                broken[[c for c in cols if c in broken]] = np.nan
                row[d], _ = recall(decide(broken), part)
            row["hours flagged (all sensors)"] = round(float(decide(part).mean()), 4)
            rows.append(row)
    table = pd.DataFrame(rows)
    print(table.to_string(index=False))

    path = ROOT / "models" / "test_results.json"
    out = json.loads(path.read_text())
    out["trust"] = rows
    path.write_text(json.dumps(out, indent=2))
    critical_counts = {s: int((p.status == "Critical").sum()) for s, p in {"A": test_A, "B": B}.items()}
    (ROOT / "docs" / "results" / "trust_scorecard.md").write_text(
        "# Trust scorecard: recall for Critical by group and when a sensor drops out\n\n"
        "Produced by `experiments/trust_scorecard.py` on the same unseen test patients as the model's results "
        f"(Critical hours: hospital A {critical_counts['A']}, hospital B {critical_counts['B']}). Each cell is the "
        "share of Critical hours flagged. *SpO2 missing* etc. remove that sensor from every reading, like a "
        "dropout lasting the whole stay.\n\n" + table.to_markdown(index=False) + "\n\n"
        "**Reading it.** *Fair:* compare the group columns with *everyone*. *Safe:* compare the sensor columns with "
        "*everyone*: a big drop means that sensor carries the decision, so a dropout needs a safety net (the phone's "
        "own low-SpO2 rule, the 'No oxygen data' state on the board, and the clinician's own limits). Not tested: "
        "ethnicity and skin tone (the datasets do not record them), although optical SpO2 is known to overestimate "
        "oxygen in patients with darker skin (DHSC, 2024; Sjoding et al., 2020).\n")


if __name__ == "__main__":
    main()
