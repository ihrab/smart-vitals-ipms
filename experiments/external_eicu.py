"""External checks with the eICU Collaborative Research Database Demo v2.0.1 (ODbL 1.0).

1. A third test of the chosen model: ICU stays from another database (208 US hospitals in eICU),
   turned into hourly rows exactly like the training data and labelled with the same rule.
2. Realism: are the simulator's resting vital signs in a believable range compared with real
   patients (Challenge 2019 and eICU)?
3. The conditions behind our risk groups: how common they are in eICU past history.

    python experiments/external_eicu.py      -> docs/results/external_eicu.md
"""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import joblib  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.metrics import confusion_matrix, f1_score, precision_score, recall_score  # noqa: E402

from app.seed import PATIENTS  # noqa: E402
from simulator.wearable import Patient  # noqa: E402
from src.data_prep import FEATURES, add_labels, add_trends, carry_forward, impossible_to_missing  # noqa: E402

E = ROOT / "data" / "raw" / "eicu_demo"
ORDER = ["Normal", "Warning", "Critical"]


def eicu_hourly():
    vp = pd.read_csv(E / "vitalPeriodic.csv.gz", usecols=["patientunitstayid", "observationoffset", "heartrate", "sao2", "respiration",
                                                          "temperature", "systemicsystolic", "systemicdiastolic"])
    va = pd.read_csv(E / "vitalAperiodic.csv.gz", usecols=["patientunitstayid", "observationoffset",
                                                           "noninvasivesystolic", "noninvasivediastolic"])
    lab = pd.read_csv(E / "lab.csv.gz", usecols=["patientunitstayid", "labresultoffset", "labname", "labresult"])
    lab = lab[lab.labname.str.lower().isin(["glucose", "bedside glucose"])]
    for t, col in [(vp, "observationoffset"), (va, "observationoffset"), (lab, "labresultoffset")]:
        t["hour"] = t[col] // 60
    keys = ["patientunitstayid", "hour"]
    v = vp.groupby(keys).agg(heart_rate=("heartrate", "mean"), spo2=("sao2", "mean"), temperature=("temperature", "mean"), resp_rate=("respiration", "mean"),
                             sbp_art=("systemicsystolic", "mean"), dbp_art=("systemicdiastolic", "mean"))
    n = va.groupby(keys).agg(sbp_cuff=("noninvasivesystolic", "mean"), dbp_cuff=("noninvasivediastolic", "mean"))
    g = lab.groupby(keys).agg(glucose=("labresult", "mean"))
    t = v.join(n, how="outer").join(g, how="left").reset_index()
    t["systolic_bp"] = t.sbp_cuff.fillna(t.sbp_art)          # a cuff, like the home kit; arterial line if no cuff
    t["diastolic_bp"] = t.dbp_cuff.fillna(t.dbp_art)
    t = t[t.hour >= 0].rename(columns={"patientunitstayid": "patient_id"})
    t["patient_id"] = "eICU-" + t.patient_id.astype(str)
    t = (t.pipe(impossible_to_missing).pipe(carry_forward).pipe(add_trends).pipe(add_labels)
          .dropna(subset=["heart_rate", "spo2"], how="all"))
    return t


def scores(y, p):
    normal = y == "Normal"
    return {"readings": len(y), "Critical readings": int((y == "Critical").sum()),
            "recall: Critical": round(recall_score(y, p, labels=["Critical"], average="macro", zero_division=0), 3),
            "precision: Critical": round(precision_score(y, p, labels=["Critical"], average="macro", zero_division=0), 3),
            "F1 (macro)": round(f1_score(y, p, average="macro", zero_division=0), 3),
            "false Critical per 100 Normal": round(100 * ((p == "Critical") & normal).sum() / normal.sum(), 2)}


def main():
    model = joblib.load(ROOT / "models" / "smart_vitals_model.joblib")
    info = json.loads((ROOT / "models" / "smart_vitals_model.json").read_text())
    crit = list(model.classes_).index("Critical")

    eicu = eicu_hourly()
    proba = model.predict_proba(eicu[FEATURES])
    pred = np.where(proba[:, crit] >= info["critical_threshold"], "Critical", np.array(model.classes_)[proba.argmax(1)])
    external = scores(eicu.status.to_numpy(), pred)
    external["stays"] = eicu.patient_id.nunique()
    cm = pd.DataFrame(confusion_matrix(eicu.status, pred, labels=ORDER), index=[f"true {c}" for c in ORDER],
                      columns=[f"predicted {c}" for c in ORDER])

    # realism: resting daytime vitals from the simulator vs real patients' Normal-labelled hours
    challenge = pd.read_csv(ROOT / "data" / "processed" / "challenge_labelled.csv.gz", usecols=["heart_rate", "spo2", "systolic_bp", "temperature", "status"])
    sim = []
    start = datetime(2026, 11, 20, 10, tzinfo=timezone.utc)
    for i, (pid, _, conditions, _, _, _, routine) in enumerate(PATIENTS):
        p = Patient(pid, conditions, seed=500 + i, routine=routine)      # the true body, all vital signs
        sim += [p.body(start + timedelta(minutes=m))[0] for m in range(0, 600)]
    sim = pd.DataFrame(sim)
    rows = []
    for name, t in [("Simulator (home, my patients)", sim), ("Challenge 2019 (ICU, Normal hours)", challenge[challenge.status == "Normal"]),
                    ("eICU demo (ICU, Normal hours)", eicu[eicu.status == "Normal"])]:
        rows.append({"source": name, **{f"{v} median [IQR]": f"{t[v].median():.1f} [{t[v].quantile(.25):.1f}-{t[v].quantile(.75):.1f}]"
                                        for v in ["heart_rate", "spo2", "systolic_bp", "temperature"]}})
    realism = pd.DataFrame(rows).set_index("source")

    ph = pd.read_csv(E / "pastHistory.csv.gz", usecols=["patientunitstayid", "pasthistorypath"])
    stays = pd.read_csv(E / "patient.csv.gz", usecols=["patientunitstayid"]).patientunitstayid.nunique()
    pattern = {"hypertension": "Hypertension", "diabetes": "Diabetes|Insulin", "arrhythmia": "Arrhythmia|Atrial Fibrillation",
               "copd": "COPD", "heart failure": "CHF|Congestive Heart Failure"}
    prevalence = {c: f"{ph[ph.pasthistorypath.str.contains(p, case=False)].patientunitstayid.nunique() / stays:.0%}" for c, p in pattern.items()}

    print("External test on eICU:", external); print(cm); print(realism.to_string()); print(prevalence)
    text = ["# External checks with the eICU demo (ODbL 1.0)", "",
            "Produced by `experiments/external_eicu.py`. The model and its Critical threshold are unchanged from notebook 02.", "",
            "## 1. Third test set: eICU ICU stays (a different database)", "",
            pd.DataFrame([external]).to_markdown(index=False), "", cm.to_markdown(), "",
            "## 2. Are the simulator's resting vitals realistic?", "",
            f"Simulator: {len(PATIENTS)} demo patients, 10 daytime hours each. Real data: hours labelled Normal.", "",
            realism.to_markdown(), "",
            "## 3. How common are the risk-group conditions? (share of eICU demo stays with each in past history)", "",
            pd.DataFrame([prevalence]).to_markdown(index=False), ""]
    (ROOT / "docs" / "results" / "external_eicu.md").write_text("\n".join(text))
    print("Written docs/results/external_eicu.md")


if __name__ == "__main__":
    main()
