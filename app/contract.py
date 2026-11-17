"""The reading contract between the phone app and the API, and an adapter for known app changes (R9).

A seam fails silently when one side changes and the other is not told (schema drift): if app 2.0 sends
"SpO2" and the API only knows "spo2", a tolerant API drops the oxygen value, the reading is stored as if
oxygen were simply missing, and the patient can look Normal. So every reading is:
  1. adapted   - known changes are translated (a renamed field, glucose in the UK unit mmol/L), and
  2. checked   - strictly: an unknown field, a wrong type or an unknown unit rejects the reading loudly,
                 so it shows in the response, the audit log and the dashboard instead of disappearing.
The contract itself is written down in docs/api.md.
"""
VITALS = ["heart_rate", "spo2", "systolic_bp", "diastolic_bp", "temperature", "glucose", "resp_rate",
          "skin_temp_change"]
REQUIRED = {"message_id": str, "patient_id": str, "measured_at": str}
OPTIONAL = {**{v: (int, float) for v in VITALS}, "irregular_rhythm": bool, "buffered": bool, "activity": str, "edge_alert": bool,
            "edge_reason": str, "location": str}
KNOWN = set(REQUIRED) | set(OPTIONAL)

RENAMED = {"SpO2": "spo2", "spO2": "spo2", "SPO2": "spo2", "HR": "heart_rate", "heartRate": "heart_rate",
           "RR": "resp_rate", "respiratoryRate": "resp_rate"}
MG_DL_PER_MMOL_L = 18.016                 # glucose: 1 mmol/L = 18.016 mg/dL (molar mass of glucose / 10)


def to_mg_dl(value, unit):
    """Glucose in the unit the model and the limits use (mg/dL). None if the unit is unknown."""
    if unit in (None, "mg/dL"):
        return value
    if unit == "mmol/L":
        return round(value * MG_DL_PER_MMOL_L, 1)
    return None


def adapt(raw):
    """Translate the known changes of newer phone apps. Returns (reading, notes about what was changed)."""
    reading, notes = {}, []
    for key, value in raw.items():
        if key in RENAMED and RENAMED[key] not in raw:
            reading[RENAMED[key]] = value
            notes.append(f"{key} -> {RENAMED[key]}")
        else:
            reading[key] = value
    if "glucose_unit" in reading:
        unit = reading.pop("glucose_unit")
        glucose = reading.get("glucose")
        if glucose is not None and isinstance(glucose, (int, float)):
            converted = to_mg_dl(glucose, unit)
            if converted is None:
                reading["glucose_unit"] = unit                      # left in, so the check rejects it
            elif unit != "mg/dL":
                reading["glucose"] = converted
                notes.append(f"glucose {glucose:g} {unit} -> {converted:g} mg/dL")
    return reading, notes


def schema_problems(reading):
    """Everything about a reading that breaks the contract. An empty list means it may go in."""
    problems = [f"unknown field: {key}" for key in reading if key not in KNOWN]
    problems += [f"missing field: {key}" for key in REQUIRED if key not in reading]
    for key, types in {**REQUIRED, **OPTIONAL}.items():
        value = reading.get(key)
        if value is not None and (not isinstance(value, types) or (isinstance(value, bool) and types != bool)):
            problems.append(f"wrong type: {key} = {value!r}")
    return problems
