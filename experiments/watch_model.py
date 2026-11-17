"""What can a smartwatch alone tell us? Choosing the decision for community patients.

Most MedLink patients are not in hospital: they are at home, at work or out, wearing only a
smartwatch or fitness band - heart rate and SpO2, no blood pressure, core temperature or glucose.
The labels still come from the patient's full condition (all vital signs in the ICU record), so
this measures how much of a real deterioration a watch can see.

Three ways to decide from watch values, on the same patient split as notebook 02:
  1. the full model (notebook 02), given watch values only (blood pressure etc. missing)
  2. a watch model: gradient boosting trained on watch values only, threshold chosen on validation
  3. the watch score: NEWS2 points of heart rate + SpO2, flag at 4 or more (no training needed)
For comparison: the full model with every vital sign (a hospital bedside monitor).

    python experiments/watch_model.py   -> docs/results/watch_model.md and the "smartwatch" section
                                           of models/test_results.json (shown on the Accuracy page)
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import joblib  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.ensemble import HistGradientBoostingClassifier  # noqa: E402
from sklearn.metrics import confusion_matrix  # noqa: E402
from sklearn.model_selection import GroupShuffleSplit  # noqa: E402

from experiments.external_eicu import eicu_hourly  # noqa: E402
from src.data_prep import FEATURES  # noqa: E402
from src.devices import WATCH_ALERT_SCORE, WATCH_FEATURES  # noqa: E402
from src.news2 import score_table  # noqa: E402

ORDER = ["Normal", "Warning", "Critical"]


def split_patients(table, share, seed):
    learn, keep = next(GroupShuffleSplit(1, test_size=share, random_state=seed).split(table, groups=table.patient_id))
    return table.iloc[learn], table.iloc[keep]


def scores(part, flagged):
    """Flagged = the approach would alert. Measured against the full-information label."""
    y = part.status.to_numpy()
    critical, worrying = y == "Critical", y != "Normal"
    return {"recall: Critical": round(flagged[critical].mean(), 3),
            "precision: Critical": round(critical[flagged].mean() if flagged.any() else 0, 3),
            "flagged Warning or Critical": round(worrying[flagged].mean() if flagged.any() else 0, 3),
            "hours flagged": round(flagged.mean(), 4)}


def watch_score(part):
    return score_table(part[["heart_rate", "spo2"]]).total.to_numpy()


def kit_score(part, vitals):
    """NEWS2 points of the vitals a community kit measures (breathing rate uses NEWS2's own bands)."""
    return score_table(part[vitals], vitals=vitals).total.to_numpy()


# Modern community kits (src/devices.py). Each threshold is chosen on VALIDATION patients: the one with
# the best recall whose flags still almost all need attention at an alarm load of about 3% or less.
KITS = {"watch + BP bracelet": (["heart_rate", "spo2", "systolic_bp"], 5),
        "watch + breathing rate": (["heart_rate", "spo2", "resp_rate"], 6),
        "watch + breathing rate + BP bracelet": (["heart_rate", "spo2", "resp_rate", "systolic_bp"], 7)}


def validation_grid(valid):
    y = valid.status.to_numpy()
    crit, worry = y == "Critical", y != "Normal"
    rows = []
    for name, vitals in [("watch", ["heart_rate", "spo2"])] + [(k, v) for k, (v, _) in KITS.items()]:
        total = kit_score(valid, vitals)
        for t in range(3, 8):
            f = total >= t
            rows.append({"kit": name, "flag at": f">= {t}", "recall: Critical": round(f[crit].mean(), 3),
                         "flagged Warning or Critical": round(worry[f].mean() if f.any() else 0, 3),
                         "hours flagged": round(f.mean(), 4)})
    return pd.DataFrame(rows)


def main():
    data = pd.read_csv(ROOT / "data" / "processed" / "challenge_labelled.csv.gz")
    A, B = data[data.hospital == "A"], data[data.hospital == "B"]
    train_all, test_A = split_patients(A, 0.2, 42)
    train, valid = split_patients(train_all, 0.2, 7)

    full = joblib.load(ROOT / "models" / "smart_vitals_model.joblib")
    full_th = json.loads((ROOT / "models" / "smart_vitals_model.json").read_text())["critical_threshold"]
    crit = list(full.classes_).index("Critical")

    # watch model: its threshold is chosen on validation to flag as many hours as the watch score does,
    # so the two are compared at the same alarm load
    watch = HistGradientBoostingClassifier(class_weight="balanced", max_iter=300, random_state=42)
    watch.fit(train[WATCH_FEATURES], train.status == "Critical")
    load = (watch_score(valid) >= WATCH_ALERT_SCORE).mean()
    watch_th = float(np.quantile(watch.predict_proba(valid[WATCH_FEATURES])[:, 1], 1 - load))

    eicu = eicu_hourly()
    rows, saved = [], {}
    for name, part in {"Unseen patients (hospital A)": test_A, "Another hospital (hospital B)": B,
                       "Another database (eICU)": eicu}.items():
        no_watch = part.copy()
        no_watch[[f for f in FEATURES if f not in WATCH_FEATURES]] = np.nan
        flagged_score = watch_score(part) >= WATCH_ALERT_SCORE
        approaches = {
            "full model, every vital sign (bedside monitor)": full.predict_proba(part[FEATURES])[:, crit] >= full_th,
            "1. full model, watch values only": full.predict_proba(no_watch[FEATURES])[:, crit] >= full_th,
            "2. watch model (trained on watch values)": watch.predict_proba(part[WATCH_FEATURES])[:, 1] >= watch_th,
            f"3. watch score >= {WATCH_ALERT_SCORE} (chosen, watch only)": flagged_score}
        for i, (kit, (vitals, at)) in enumerate(KITS.items(), start=4):
            used = "chosen when a BP bracelet is worn" if kit == "watch + BP bracelet" else "not used"
            approaches[f"{i}. {kit} score >= {at} ({used})"] = kit_score(part, vitals) >= at
        for label, flagged in approaches.items():
            rows.append({"test set": name, "approach": label, **scores(part, flagged)})
        y = part.status.to_numpy()
        matrix = confusion_matrix(y, np.where(flagged_score, "Flagged", "Not flagged"), labels=ORDER + ["Not flagged", "Flagged"])
        saved[name] = {"patients": int(part.patient_id.nunique()), "readings": int(len(part)),
                       **{k.replace(": ", "_").replace(" ", "_").lower(): v for k, v in scores(part, flagged_score).items()},
                       "confusion": matrix[:3, 3:].tolist()}          # rows Normal/Warning/Critical, columns not flagged/flagged
        bracelet_vitals, bracelet_at = KITS["watch + BP bracelet"]
        flagged_kit = kit_score(part, bracelet_vitals) >= bracelet_at
        matrix = confusion_matrix(y, np.where(flagged_kit, "Flagged", "Not flagged"), labels=ORDER + ["Not flagged", "Flagged"])
        saved[name]["with_bp_bracelet"] = {
            **{k.replace(": ", "_").replace(" ", "_").lower(): v for k, v in scores(part, flagged_kit).items()},
            "confusion": matrix[:3, 3:].tolist()}
    table = pd.DataFrame(rows)
    print(table.to_string(index=False))
    grid = validation_grid(valid)

    path = ROOT / "models" / "test_results.json"
    out = json.loads(path.read_text())
    out["smartwatch"] = {"alert_score": WATCH_ALERT_SCORE, "bp_bracelet_alert_score": KITS["watch + BP bracelet"][1],
                         "tests": saved, "comparison": rows}
    path.write_text(json.dumps(out, indent=2))

    (ROOT / "docs" / "results" / "watch_model.md").write_text(
        "# What a smartwatch alone can detect (heart rate and SpO2)\n\n"
        "Produced by `experiments/watch_model.py`. Same patients, split and labels as notebook 02. The labels come "
        "from **all** vital signs, so this measures how much of a real deterioration a watch can see. "
        "*Hours flagged* is the alarm load (share of hourly rows that would alert); the watch model's threshold "
        f"({watch_th:.3f}) was set on validation patients to flag the same share as the watch score, for a fair comparison.\n\n"
        + table.to_markdown(index=False) + "\n\n"
        "**Reading it.** Given watch values only, the full model catches no Critical readings: it relies on blood "
        "pressure and temperature. A model trained on watch values is no better than the simple watch score at the "
        "same alarm load, so the deployed decision for watch patients is the score (simpler, explainable, no "
        "training). A watch alone misses about a third of Critical hours (those that show mainly in blood pressure "
        "or temperature), but almost every hour it flags really needs attention (Warning or Critical).\n\n"
        "## Modern community kits (added 17 Nov 2026)\n\n"
        "Current wearables measure more: breathing rate (smartwatch, at rest) and blood pressure (a cuffless BP "
        "bracelet, a few readings a day). Each kit's threshold was chosen on **validation** patients (below), then "
        "reported on the test sets above (approaches 4-6).\n\n"
        + grid.to_markdown(index=False) + "\n\n"
        "**Decision.** Patients who wear a BP bracelet are scored on heart rate + SpO2 + systolic BP, flag at 5: it "
        "catches clearly more Critical hours than the watch alone at a similar alarm load, and its flags still "
        "need attention. Breathing rate is shown to the clinician but **not scored**: against these reference "
        "labels, which were built without breathing rate, adding it raises false alarms (ICU patients often breathe "
        "fast without being labelled unwell), so this data cannot show a benefit. Validating it would need outcome "
        "labels that include breathing rate. Skin temperature (a trend, not core temperature) and heart-rhythm "
        "alerts are shown for review, not scored.\n")
    print("watch model threshold", round(watch_th, 3))


if __name__ == "__main__":
    main()
