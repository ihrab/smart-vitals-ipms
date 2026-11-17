"""Turn a patient's recent readings into the model's input row (live system).

Training used hourly ICU rows: the current value, the change since the previous hour and the
average of the last 3 hours. The wearable sends a reading every minute, so the live system
rebuilds the same columns on the same time scale:
  * current value = the latest reading that is still fresh (FRESH_FOR)
  * change        = current value minus the patient's value about one hour earlier
  * avg_3         = average of the readings in the last 3 hours
"""
from datetime import timedelta

import numpy as np
import pandas as pd

from src.data_prep import FEATURES, VITALS

# How long a measurement stays usable (wearable kit: watch every minute, CGM every 5 min, BP cuff 2-4 a day)
FRESH_FOR = {"heart_rate": timedelta(minutes=15), "spo2": timedelta(minutes=15),
             "temperature": timedelta(minutes=60), "glucose": timedelta(minutes=30),
             "systolic_bp": timedelta(hours=12), "diastolic_bp": timedelta(hours=12)}

# Values no living patient can have: sensor errors, never alerts (R9)
POSSIBLE = {"heart_rate": (25, 240), "spo2": (50, 100), "systolic_bp": (50, 260),
            "diastolic_bp": (20, 160), "temperature": (30, 43), "glucose": (20, 800),
            "resp_rate": (4, 60), "skin_temp_change": (-5, 5)}


def impossible(vital, value):
    """True when a value is outside what a living patient can have."""
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return False
    low, high = POSSIBLE[vital]
    return not (low <= value <= high)


def latest(history, vital, now):
    """The newest fresh value of one vital sign, or NaN."""
    fresh = history[(history[vital].notna()) & (history.measured_at >= now - FRESH_FOR[vital])]
    return float(fresh[vital].iloc[-1]) if len(fresh) else np.nan


def value_near(history, vital, when, window=timedelta(minutes=20)):
    """The patient's value closest to a past moment (within 20 minutes), or NaN."""
    near = history[(history[vital].notna()) & ((history.measured_at - when).abs() <= window)]
    if not len(near):
        return np.nan
    return float(near.loc[(near.measured_at - when).abs().idxmin(), vital])


def feature_row(history, now=None):
    """One row with the model's columns, from a patient's readings (columns: measured_at + VITALS).

    Same rules as latest() and value_near() above, written with NumPy arrays because the API runs
    this for every reading that arrives."""
    history = history.sort_values("measured_at")
    now = pd.Timestamp(now) if now is not None else history.measured_at.max()
    history = history[history.measured_at <= now]
    minutes = ((history.measured_at - now).dt.total_seconds() / 60).to_numpy()   # 0 = now, negative = past
    row = {}
    for v in VITALS:
        values = history[v].to_numpy(dtype=float)
        fresh = ~np.isnan(values) & (minutes >= -FRESH_FOR[v].total_seconds() / 60)
        row[v] = values[fresh][-1] if fresh.any() else np.nan
    for vital, short in [("heart_rate", "hr"), ("spo2", "spo2"), ("systolic_bp", "sbp")]:
        values = history[vital].to_numpy(dtype=float)
        known = ~np.isnan(values)
        gap = np.abs(minutes + 60)                                   # distance from "one hour ago"
        near = known & (gap <= 20)
        before = values[near][np.argmin(gap[near])] if near.any() else np.nan
        row[f"{short}_change"] = row[vital] - before
        recent = known & (minutes > -180)
        row[f"{short}_avg_3"] = values[recent].mean() if recent.any() else np.nan
    return pd.DataFrame([row], columns=FEATURES)
