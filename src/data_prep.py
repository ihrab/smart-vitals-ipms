"""Turn the open ICU datasets into labelled rows a model can learn from.

Steps (each one a small function, chained like the Week 5 pipeline):
  load_challenge  -> one table, one row per patient per hour, our column names
  carry_forward   -> use the last known value for a short time (a vital is not re-measured every hour)
  add_trends      -> how each vital is changing for this patient (a sequence, not one reading)
  add_labels      -> Normal / Warning / Critical from the NEWS2-based rule (src/news2.py)
"""
from pathlib import Path

import numpy as np
import pandas as pd

from src.news2 import label

VITALS = ["heart_rate", "spo2", "systolic_bp", "diastolic_bp", "temperature", "glucose"]
TRENDS = ["hr_change", "spo2_change", "sbp_change", "hr_avg_3", "spo2_avg_3", "sbp_avg_3"]
FEATURES = VITALS + TRENDS

RENAME = {"HR": "heart_rate", "O2Sat": "spo2", "SBP": "systolic_bp", "DBP": "diastolic_bp",
          "Temp": "temperature", "Glucose": "glucose", "Resp": "resp_rate", "Age": "age", "Gender": "gender",
          "ICULOS": "hour", "SepsisLabel": "sepsis"}

# How long (in readings) a last known value stays usable: vitals measured often expire fast,
# glucose and temperature are measured less often (matches the wearable kit: CGM, skin sensor).
# Breathing rate is carried for the wearable-kit experiment only: it is not a model input and not
# part of the reference labels, so adding it changes neither (experiments/watch_model.py).
KEEP_FOR = {"heart_rate": 2, "spo2": 2, "systolic_bp": 4, "diastolic_bp": 4, "temperature": 6, "glucose": 8,
            "resp_rate": 2}


def load_challenge(folder, hospital):
    """All patient files in one Challenge 2019 training set, as one table."""
    frames = []
    for path in sorted(Path(folder).glob("*.psv")):
        part = pd.read_csv(path, sep="|", usecols=list(RENAME)).rename(columns=RENAME)
        part.insert(0, "patient_id", f"{hospital}-{path.stem}")
        frames.append(part)
    table = pd.concat(frames, ignore_index=True)
    table["hospital"] = hospital
    return table


def impossible_to_missing(table):
    """Values no living patient can have are sensor errors: treat them as missing (R9)."""
    limits = {"heart_rate": (25, 240), "spo2": (50, 100), "systolic_bp": (50, 260),
              "diastolic_bp": (20, 160), "temperature": (30, 43), "glucose": (20, 800), "resp_rate": (4, 60)}
    table = table.copy()
    for col, (low, high) in [(c, r) for c, r in limits.items() if c in table]:
        table.loc[(table[col] < low) | (table[col] > high), col] = np.nan
    return table


def carry_forward(table):
    """Fill a gap with the patient's last value, but only for a short time (KEEP_FOR readings)."""
    table = table.sort_values(["patient_id", "hour"]).copy()
    for col, limit in [(c, n) for c, n in KEEP_FOR.items() if c in table]:
        table[col] = table.groupby("patient_id")[col].ffill(limit=limit)
    return table


def add_trends(table):
    """Change since the previous reading, and the average of the last 3 readings, per patient."""
    table = table.copy()
    by_patient = table.groupby("patient_id")
    for col, short in [("heart_rate", "hr"), ("spo2", "spo2"), ("systolic_bp", "sbp")]:
        table[f"{short}_change"] = by_patient[col].diff()
        table[f"{short}_avg_3"] = by_patient[col].transform(lambda s: s.rolling(3, min_periods=1).mean())
    return table


def add_labels(table):
    """The answer the model learns: Normal / Warning / Critical (src/news2.py)."""
    table = table.copy()
    table["status"] = label(table)
    return table


def drop_empty_rows(table):
    """Keep rows where at least heart rate or SpO2 is known: nothing else is worth classifying."""
    return table.dropna(subset=["heart_rate", "spo2"], how="all").reset_index(drop=True)


def prepare(folder, hospital):
    """The whole pipeline for one hospital system."""
    return (load_challenge(folder, hospital)
            .pipe(impossible_to_missing)
            .pipe(carry_forward)
            .pipe(add_trends)
            .pipe(add_labels)
            .pipe(drop_empty_rows))
