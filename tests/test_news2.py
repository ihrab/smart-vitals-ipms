"""The labelling rule must follow the NEWS2 bands (Royal College of Physicians, 2017)."""
import numpy as np
import pandas as pd

from src.news2 import label, points


def one(**vitals):
    """A table with one reading; vital signs not given are missing."""
    base = dict(heart_rate=np.nan, spo2=np.nan, systolic_bp=np.nan, temperature=np.nan, glucose=np.nan)
    base.update(vitals)
    return pd.DataFrame([base])


def test_heart_rate_bands():
    assert list(points([35, 45, 70, 100, 120, 140], "heart_rate")) == [3, 1, 0, 1, 2, 3]


def test_spo2_bands():
    assert list(points([88, 92, 95, 98], "spo2")) == [3, 2, 1, 0]


def test_systolic_bp_bands():
    assert list(points([85, 95, 105, 140, 230], "systolic_bp")) == [3, 2, 1, 0, 3]


def test_temperature_bands():
    assert list(points([34.5, 35.8, 37.0, 38.5, 39.5], "temperature")) == [3, 1, 0, 1, 2]


def test_glucose_hypoglycaemia_levels():
    assert list(points([50, 65, 120, 300, 450], "glucose")) == [3, 2, 0, 1, 2]


def test_healthy_reading_is_normal():
    assert label(one(heart_rate=72, spo2=97, systolic_bp=120, temperature=36.8))[0] == "Normal"


def test_one_red_parameter_is_warning():
    # SpO2 88 scores 3 on its own: NEWS2 asks for an urgent review
    assert label(one(heart_rate=72, spo2=88, systolic_bp=120, temperature=36.8))[0] == "Warning"


def test_total_of_seven_is_critical():
    # HR 135 (3) + SpO2 92 (2) + SBP 95 (2) = 7
    assert label(one(heart_rate=135, spo2=92, systolic_bp=95, temperature=36.8))[0] == "Critical"


def test_missing_vitals_never_raise_an_alert():
    """R9: a sensor dropout must not create a false alert."""
    assert label(one())[0] == "Normal"
