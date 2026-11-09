"""What happens to every reading that arrives: clean -> classify -> store -> alert.

  1. Sensor errors (impossible values) are set aside, never alerted on (R9, test T9).
  2. A message that was already received is ignored, so a resend raises no second alert (T10).
  3. The model classifies the reading from the patient's recent history (R3), at the time the
     reading was MEASURED, so a late reading is judged and stored in the right place (T8).
  4. A Critical reading, a breach of a clinician's threshold for this patient (R10) or a phone
     (edge) alarm opens an alert for the assigned clinician, with patient ID, vitals and time (R4).
  5. Alarm-fatigue control: one alert per episode; further Critical readings in the same episode
     are added to it. A high heart rate while exercising is not an alarm on its own.
"""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from src.data_prep import VITALS
from src.features import feature_row, impossible
from src.news2 import score_table

ROOT = Path(__file__).resolve().parents[1]
MODEL = joblib.load(ROOT / "models" / "smart_vitals_model.joblib")
INFO = json.loads((ROOT / "models" / "smart_vitals_model.json").read_text())
CRITICAL_THRESHOLD = INFO["critical_threshold"]
CRIT = list(MODEL.classes_).index("Critical")

EPISODE_GAP = timedelta(minutes=30)      # a new Critical more than 30 min after the last one is a new episode
ESCALATE_AFTER = timedelta(minutes=10)   # an alert nobody has acknowledged after 10 min is escalated
NAMES = {"heart_rate": "HR", "spo2": "SpO2", "systolic_bp": "SBP", "temperature": "Temp", "glucose": "Glucose"}
UNITS = {"heart_rate": "bpm", "spo2": "%", "systolic_bp": "mmHg", "temperature": "°C", "glucose": "mg/dL"}

# (threshold column, vital, which side of the limit is a breach)
THRESHOLD_RULES = [("hr_low", "heart_rate", "below"), ("hr_high", "heart_rate", "above"),
                   ("spo2_low", "spo2", "below"), ("sbp_low", "systolic_bp", "below"),
                   ("sbp_high", "systolic_bp", "above"), ("temp_high", "temperature", "above"),
                   ("glucose_low", "glucose", "below"), ("glucose_high", "glucose", "above")]


def now_utc():
    return datetime.now(timezone.utc)


def parse_time(text):
    when = datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    return when if when.tzinfo else when.replace(tzinfo=timezone.utc)


def audit(con, action, clinician_id=None, patient_id=None, detail=""):
    con.execute("INSERT INTO audit (at, clinician_id, action, patient_id, detail) VALUES (?, ?, ?, ?, ?)",
                (now_utc().isoformat(), clinician_id, action, patient_id, detail))


def history(con, patient_id, until, hours=3.5):
    rows = con.execute(f"SELECT measured_at, {', '.join(VITALS)} FROM readings WHERE patient_id = ? "
                       "AND measured_at > ? AND measured_at <= ? ORDER BY measured_at",
                       (patient_id, (until - timedelta(hours=hours)).isoformat(), until.isoformat())).fetchall()
    table = pd.DataFrame([dict(r) for r in rows], columns=["measured_at"] + VITALS)
    table["measured_at"] = pd.to_datetime(table.measured_at, utc=True, format="ISO8601")
    return table.astype({v: float for v in VITALS})


def thresholds_for(con, patient_id):
    row = con.execute("SELECT * FROM thresholds WHERE patient_id = ?", (patient_id,)).fetchone()
    if row is None:
        return {}
    return {col: row[col] for col, _, _ in THRESHOLD_RULES if row[col] is not None}


def classify(features, limits):
    """Model decision, with the patient's own SpO2 target respected (like NEWS2 Scale 2)."""
    x = features.copy()
    if "spo2_low" in limits and x.spo2.notna().all() and float(x.spo2.iloc[0]) >= limits["spo2_low"]:
        x["spo2"] = 96.0                    # on this patient's agreed target: not scored as low
    proba = MODEL.predict_proba(x)[0]
    status = str(MODEL.classes_[proba.argmax()])
    if proba[CRIT] >= CRITICAL_THRESHOLD:
        status = "Critical"
    return status, float(proba[CRIT])


def explain(features, p_critical):
    """Which vital signs drove the decision, in clinical terms (NEWS2 points) plus the model's certainty."""
    pts = score_table(features).iloc[0]
    parts = [f"{NAMES[v]} {features[v].iloc[0]:g} {UNITS[v]} (+{int(pts[v])})"
             for v in NAMES if v in pts and pts[v] > 0 and pd.notna(features[v].iloc[0])]
    return (", ".join(parts) or "no single vital out of range") + f"; deterioration risk {p_critical:.0%}"


def breaches(features, limits):
    found = []
    for col, vital, side in THRESHOLD_RULES:
        value = features[vital].iloc[0]
        if col in limits and pd.notna(value):
            if (side == "below" and value < limits[col]) or (side == "above" and value > limits[col]):
                found.append(f"{NAMES[vital]} {value:g} {side} this patient's limit {limits[col]:g}")
    return found


def only_heart_rate(features):
    pts = score_table(features).iloc[0]
    return pts.get("heart_rate", 0) > 0 and pts.drop(["heart_rate", "total"]).sum() == 0


def open_episode(con, patient_id, measured_at):
    """The patient's open alert from the last 30 minutes, if any."""
    return con.execute("SELECT * FROM alerts WHERE patient_id = ? AND status = 'open' AND measured_at >= ? "
                       "ORDER BY measured_at DESC LIMIT 1",
                       (patient_id, (measured_at - EPISODE_GAP).isoformat())).fetchone()


def raise_alert(con, patient, reading_id, measured_at, features, reason, source, location):
    episode = open_episode(con, patient["id"], measured_at)
    if episode:                                            # same episode: no new alarm (alarm fatigue)
        con.execute("UPDATE alerts SET readings_in_episode = readings_in_episode + 1 WHERE id = ?", (episode["id"],))
        return None
    vitals = {v: (None if pd.isna(features[v].iloc[0]) else float(features[v].iloc[0])) for v in VITALS}
    cur = con.execute("INSERT INTO alerts (patient_id, clinician_id, reading_id, measured_at, created_at, vitals, reason, "
                      "source, location) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                      (patient["id"], patient["clinician_id"], reading_id, measured_at.isoformat(), now_utc().isoformat(),
                       json.dumps(vitals), reason, source, location))
    return cur.lastrowid


def ingest(con, message):
    """Process one reading from a phone gateway. Returns what happened, for the response and tests."""
    patient = con.execute("SELECT * FROM patients WHERE id = ?", (message["patient_id"],)).fetchone()
    if patient is None:
        return {"message_id": message["message_id"], "result": "unknown patient"}
    if con.execute("SELECT 1 FROM readings WHERE message_id = ?", (message["message_id"],)).fetchone():
        return {"message_id": message["message_id"], "result": "duplicate ignored"}

    measured_at = parse_time(message["measured_at"])
    values, errors = {}, []
    for v in VITALS:
        value = message.get(v)
        if impossible(v, value):
            errors.append(f"{v}={value}")
            value = None
        values[v] = value

    cur = con.execute(f"INSERT INTO readings (message_id, patient_id, measured_at, received_at, {', '.join(VITALS)}, "
                      "activity, sensor_error) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                      (message["message_id"], patient["id"], measured_at.isoformat(), now_utc().isoformat(),
                       *[values[v] for v in VITALS], message.get("activity"), ", ".join(errors) or None))
    reading_id = cur.lastrowid

    features = feature_row(history(con, patient["id"], measured_at), now=pd.Timestamp(measured_at))
    if features[["heart_rate", "spo2"]].isna().all(axis=None):
        status, p_crit = "Unknown", None                     # sensor dropout: no data, no false alert (T7)
    else:
        status, p_crit = classify(features, thresholds_for(con, patient["id"]))
    con.execute("UPDATE readings SET status = ?, p_critical = ? WHERE id = ?", (status, p_crit, reading_id))

    alert_id, reasons, source = None, [], None
    limits = thresholds_for(con, patient["id"])
    exercising = message.get("activity") == "exercise"
    if status == "Critical" and not (exercising and only_heart_rate(features)):
        reasons.append("Critical: " + explain(features, p_crit)); source = "model"
    found = breaches(features, limits)
    if found:
        reasons += found; source = source or "clinician threshold"
    if message.get("edge_alert") and not reasons:
        reasons.append("Phone alarm: " + message.get("edge_reason", "urgent rule on the phone")); source = "phone (edge)"
    if reasons:
        location = message.get("location") if status == "Critical" or message.get("edge_alert") else None
        alert_id = raise_alert(con, patient, reading_id, measured_at, features, "; ".join(reasons), source, location)
    return {"message_id": message["message_id"], "result": "stored", "status": status,
            "p_critical": None if p_crit is None else round(p_crit, 3),
            "sensor_error": errors or None, "alert_id": alert_id}


def with_escalation(alert_row):
    alert = dict(alert_row)
    alert["vitals"] = json.loads(alert["vitals"])
    late = now_utc() - parse_time(alert["created_at"]) > ESCALATE_AFTER
    alert["escalated"] = bool(alert["status"] == "open" and late)
    return alert
