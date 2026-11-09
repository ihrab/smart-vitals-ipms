"""Risk group from a patient's chronic conditions and history (R1).

The brief: "Low, Medium, and High risk, determined by their existing chronic condition(s) and
clinical history". Our rule (an assumption, stated in docs/assumptions.md):

  High   : heart failure or COPD, or three or more conditions, or a recent hospital admission
  Medium : arrhythmia, or diabetes, or two conditions
  Low    : everything else (e.g. well-controlled hypertension only)

Heart failure and COPD are ranked highest because their patients deteriorate fastest at home;
the condition list matches the most common chronic conditions in the eICU demo's past history.
"""
CONDITIONS = ["hypertension", "diabetes", "arrhythmia", "copd", "heart failure"]


def risk_group(conditions, recent_admission=False):
    found = {c.strip().lower() for c in conditions if c.strip()}
    unknown = found - set(CONDITIONS)
    if unknown:
        raise ValueError(f"unknown condition(s): {sorted(unknown)}")
    if {"heart failure", "copd"} & found or len(found) >= 3 or recent_admission:
        return "High"
    if {"arrhythmia", "diabetes"} & found or len(found) == 2:
        return "Medium"
    return "Low"
