"""Label each reading Normal, Warning or Critical with a points rule based on NEWS2.

NEWS2 (Royal College of Physicians, 2017) gives 0-3 points for each of six measurements and
adds them up. Our wearable kit measures five vital signs (heart rate, SpO2, blood pressure,
temperature and, for diabetic patients, glucose), so this rule is adapted:

  * kept from NEWS2: pulse, SpO2 (scale 1), systolic BP and temperature, with NEWS2's bands
  * left out: respiration rate and level of consciousness (a wearable cannot measure them
    reliably) and supplemental oxygen (assumed: patients at home breathe room air)
  * added: glucose, for diabetic patients only, using the hypoglycaemia levels of the
    American Diabetes Association (level 1 < 70 mg/dL, level 2 < 54 mg/dL)

Labels (NEWS2 thresholds, applied to our total):
  * Critical: total >= 7                          (NEWS2 "high": emergency response)
  * Warning:  total 5-6, or 3 points in any one   (NEWS2 "medium" / "low-medium": urgent review)
  * Normal:   everything else

A vital sign that is missing scores 0, so a missing reading can never raise an alert by itself.
"""
import numpy as np
import pandas as pd

LABELS = ["Normal", "Warning", "Critical"]

# (upper bound, points) pairs, checked in order: the first band the value fits wins.
BANDS = {
    "heart_rate":  [(40, 3), (50, 1), (90, 0), (110, 1), (130, 2), (np.inf, 3)],
    "spo2":        [(91, 3), (93, 2), (95, 1), (np.inf, 0)],
    "systolic_bp": [(90, 3), (100, 2), (110, 1), (219, 0), (np.inf, 3)],
    "temperature": [(35.0, 3), (36.0, 1), (38.0, 0), (39.0, 1), (np.inf, 2)],
    "glucose":     [(53, 3), (69, 2), (250, 0), (400, 1), (np.inf, 2)],
}
# Breathing rate, NEWS2's own bands. Modern smartwatches measure it at rest, so the community
# patients' kit score uses it (src/devices.py). It is NOT part of the reference labels above, which
# stay exactly as the model was trained and tested; the kit score is measured against those labels.
RESP_BANDS = [(8, 3), (11, 1), (20, 0), (24, 2), (np.inf, 3)]
ALL_BANDS = {**BANDS, "resp_rate": RESP_BANDS}


def points(values, vital):
    """Points for one vital sign, for a whole column at once. Missing values score 0."""
    values = pd.Series(values, dtype=float)
    result = pd.Series(0, index=values.index)
    lower = -np.inf
    for upper, score in ALL_BANDS[vital]:
        result[(values > lower) & (values <= upper)] = score
        lower = upper
    return result


def score_table(readings, vitals=BANDS):
    """One column of points per vital sign, plus the total (the label vitals unless others are named)."""
    table = pd.DataFrame({vital: points(readings[vital], vital)
                          for vital in vitals if vital in readings})
    table["total"] = table.sum(axis=1)
    return table


def label(readings):
    """Normal / Warning / Critical for every row of a table of readings."""
    table = score_table(readings)
    single_three = (table.drop(columns="total") == 3).any(axis=1)
    result = pd.Series("Normal", index=readings.index)
    result[(table.total >= 5) | single_three] = "Warning"
    result[table.total >= 7] = "Critical"
    return result
