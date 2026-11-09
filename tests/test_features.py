"""The live system must build the same model columns the model was trained on."""
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd

from src.data_prep import FEATURES
from src.features import feature_row, impossible

NOW = datetime(2026, 11, 20, 12, 0, tzinfo=timezone.utc)


def table(rows):
    df = pd.DataFrame(rows)
    df["measured_at"] = pd.to_datetime(df.measured_at, utc=True)
    for c in ["heart_rate", "spo2", "systolic_bp", "diastolic_bp", "temperature", "glucose"]:
        df[c] = df.get(c, np.nan)
    return df


def test_columns_match_training():
    row = feature_row(table([{"measured_at": NOW, "heart_rate": 70, "spo2": 97}]), now=NOW)
    assert list(row.columns) == FEATURES


def test_change_is_against_one_hour_ago_and_average_over_three_hours():
    rows = [{"measured_at": NOW - timedelta(minutes=m), "heart_rate": 100 - m / 6} for m in range(0, 180, 10)]
    row = feature_row(table(rows), now=NOW).iloc[0]
    assert row.heart_rate == 100
    assert row.hr_change == 10                       # 100 now, 90 an hour ago
    assert abs(row.hr_avg_3 - np.mean([100 - m / 6 for m in range(0, 180, 10)])) < 1e-9


def test_stale_values_are_not_used():
    rows = [{"measured_at": NOW - timedelta(minutes=30), "heart_rate": 80, "spo2": 96}]
    row = feature_row(table(rows), now=NOW).iloc[0]
    assert np.isnan(row.heart_rate) and np.isnan(row.spo2)       # older than 15 minutes


def test_blood_pressure_from_the_morning_cuff_is_still_used():
    rows = [{"measured_at": NOW - timedelta(hours=4), "systolic_bp": 150},
            {"measured_at": NOW, "heart_rate": 72, "spo2": 97}]
    assert feature_row(table(rows), now=NOW).iloc[0].systolic_bp == 150


def test_impossible_values():
    assert impossible("heart_rate", 300) and impossible("spo2", 0)
    assert not impossible("heart_rate", 72) and not impossible("spo2", None)
