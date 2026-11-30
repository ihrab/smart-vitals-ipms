"""What happens to every reading that arrives: clean -> classify -> store -> alert.

  1. Sensor errors (impossible values) are set aside, never alerted on (R9, test T9).
  2. A message that was already received is ignored, so a resend raises no second alert (T10).
  3. The reading is judged at the time it was MEASURED, so a late reading is judged and stored in the
     right place (T8), using what the patient's device can actually measure:
       * hospital bedside monitor (every vital sign): the model, from the patient's recent history (R3)
       * smartwatch or fitness band: the kit score - NEWS2 points of heart rate + SpO2, plus systolic BP
         when the patient wears a BP bracelet (a reading from the last 4 hours). Flag at 4 (watch) or 5
         (watch + bracelet). Measured in experiments/watch_model.py: the full model catches no Critical
         readings from watch values alone; the bracelet kit catches 84-96% (watch alone 65-83%).
         Breathing rate, skin temperature change and the rhythm check are stored, shown and named in the
         alert, but not scored (the reference labels cannot validate them).
  4. A Critical reading, a flagged kit score on two readings in a row, a breach of a clinician's
     threshold for this patient (R10) or a phone (edge) alarm opens an alert for the assigned
     clinician, with patient ID, vitals and time (R4).
  5. Alarm-fatigue control: one alert per episode; further Critical readings in the same episode
     are added to it. A high heart rate while exercising is not an alarm on its own.
"""
import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from src.data_prep import VITALS
from src.devices import (BRACELET_ALERT_SCORE, BRACELET_BP_FRESH_HOURS, WATCH_ALERT_SCORE,
                         WATCH_CONFIRM_WITHIN_MINUTES, WEARABLES, parse_addons)
from src.features import feature_row, impossible
from src.news2 import score_table

EXTRAS = ["resp_rate", "skin_temp_change", "irregular_rhythm"]     # modern kit: stored and shown, not scored

ROOT = Path(__file__).resolve().parents[1]
def load_model(path, info):
    """Load the model only if the file is exactly the one we trained and tested (its SHA-256 fingerprint is in
    the model card). joblib can run code hidden in a file, so it is checked BEFORE loading: a swapped or changed
    model stops the API from starting instead of silently missing emergencies (STRIDE: tampering)."""
    found = hashlib.sha256(Path(path).read_bytes()).hexdigest()
    if found != info.get("sha256"):
        raise RuntimeError(f"Model file {path} does not match its fingerprint: refusing to start "
                           "(run scripts/fingerprint_model.py only after retraining and re-testing it)")
    return joblib.load(path)


INFO = json.loads((ROOT / "models" / "smart_vitals_model.json").read_text())
MODEL = load_model(ROOT / "models" / "smart_vitals_model.joblib", INFO)
CRITICAL_THRESHOLD = INFO["critical_threshold"]
CRIT = list(MODEL.classes_).index("Critical")

EPISODE_GAP = timedelta(minutes=30)      # 30 min with no worrying reading ends an episode; the next one is new
ESCALATE_AFTER = timedelta(minutes=10)   # an alert nobody has acknowledged after 10 min is escalated
REMIND_AFTER = timedelta(hours=1)        # still abnormal 1 h after it was acknowledged: one reminder alert
SAFETY_NET_SCORE = 5                     # NEWS2 "urgent response" level, on the vitals that are still measured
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


def on_target(table, limits):
    """SpO2 at or above the patient's own target is not scored as low (like NEWS2 Scale 2)."""
    x = table.copy()
    if "spo2_low" in limits and x.spo2.notna().all() and float(x.spo2.iloc[0]) >= limits["spo2_low"]:
        x["spo2"] = 96.0
    return x


def classify(features, limits):
    """Model decision (hospital monitor patients), with the patient's own SpO2 target respected."""
    proba = MODEL.predict_proba(on_target(features, limits))[0]
    status = str(MODEL.classes_[proba.argmax()])
    if proba[CRIT] >= CRITICAL_THRESHOLD:
        status = "Critical"
    return status, float(proba[CRIT])


def recent_sbp(con, patient_id, measured_at):
    row = con.execute("SELECT systolic_bp FROM readings WHERE patient_id = ? AND systolic_bp IS NOT NULL "
                      "AND measured_at <= ? AND measured_at >= ? ORDER BY measured_at DESC LIMIT 1",
                      (patient_id, measured_at.isoformat(),
                       (measured_at - timedelta(hours=BRACELET_BP_FRESH_HOURS)).isoformat())).fetchone()
    return None if row is None else row["systolic_bp"]


def kit_judgement(con, patient, values, limits, measured_at):
    """Kit score for a community patient and the reading's status: NEWS2 points of heart rate and SpO2,
    plus systolic BP if they wear a BP bracelet and it measured in the last 4 hours (then flag at 5, else 4).
    A kit cannot confirm Critical (no core temperature), so the worst is Warning.
    Returns (vitals scored, score, flag threshold, status)."""
    vitals, threshold = {"heart_rate": values["heart_rate"], "spo2": values["spo2"]}, WATCH_ALERT_SCORE
    if "bp bracelet" in parse_addons(patient["addons"]):
        sbp = values["systolic_bp"] if values["systolic_bp"] is not None else recent_sbp(con, patient["id"], measured_at)
        if sbp is not None:
            vitals["systolic_bp"], threshold = sbp, BRACELET_ALERT_SCORE
    row = on_target(pd.DataFrame([vitals], dtype=float), limits)
    pts = score_table(row, vitals=list(vitals)).iloc[0]
    score = int(pts["total"])
    flagged = score >= threshold or (pts.drop("total") == 3).any()
    return row, score, threshold, "Warning" if flagged else "Normal"


def safety_net(features, limits):
    """The model leans on SpO2 and blood pressure: with one missing it catches few Critical hours (2% with no blood
    pressure, experiments/trust_scorecard.py). Then NEWS2 points of the vitals still there decide too: 5 or more
    (NEWS2 "urgent response") raises an alert. Measured: 2% -> 50% caught with no blood pressure, 27% -> 60% with
    no SpO2, no change when every sensor works, alarm load 0.68% -> 0.79% of hours."""
    missing = [NAMES[v] for v in ("spo2", "systolic_bp") if pd.isna(features[v].iloc[0])]
    if not missing:
        return None
    vitals = ["heart_rate", "spo2", "systolic_bp", "temperature"]
    row = on_target(features[vitals], limits)
    total = int(score_table(row).total.iloc[0])
    if total < SAFETY_NET_SCORE:
        return None
    return (f"Safety net: {' and '.join(missing)} not measured, so the model cannot judge this reading; NEWS2 points "
            f"of the other vital signs = {total} ({explain(row)})")


def context(values):
    """What else the kit saw, for the clinician (not scored)."""
    notes = []
    if values.get("resp_rate") is not None:
        notes.append(f"breathing {values['resp_rate']:g}/min")
    if values.get("skin_temp_change") is not None and abs(values["skin_temp_change"]) >= 0.5:
        notes.append(f"skin temperature {values['skin_temp_change']:+.1f} °C from usual")
    if values.get("irregular_rhythm"):
        notes.append("irregular heart rhythm")
    return notes


def explain(features, p_critical=None):
    """Which vital signs drove the decision, in clinical terms (NEWS2 points) plus the model's certainty."""
    pts = score_table(features).iloc[0]
    parts = [f"{NAMES[v]} {features[v].iloc[0]:g} {UNITS[v]} (+{int(pts[v])})"
             for v in NAMES if v in pts and pts[v] > 0 and pd.notna(features[v].iloc[0])]
    risk = "" if p_critical is None else f"; deterioration risk {p_critical:.0%}"
    return (", ".join(parts) or "no single vital out of range") + risk


def breaches(features, limits):
    found = []
    for col, vital, side in THRESHOLD_RULES:
        value = features[vital].iloc[0]
        if col in limits and pd.notna(value):
            if (side == "below" and value < limits[col]) or (side == "above" and value > limits[col]):
                found.append(f"{NAMES[vital]} {value:g} {side} this patient's limit {limits[col]:g}")
    return found


def watch_score_before(con, patient_id, measured_at, threshold=WATCH_ALERT_SCORE):
    """Was the patient's previous reading (within a few minutes) also scored at the flag threshold or more?"""
    row = con.execute("SELECT score FROM readings WHERE patient_id = ? AND measured_at < ? AND measured_at >= ? "
                      "AND score IS NOT NULL ORDER BY measured_at DESC LIMIT 1",
                      (patient_id, measured_at.isoformat(),
                       (measured_at - timedelta(minutes=WATCH_CONFIRM_WITHIN_MINUTES)).isoformat())).fetchone()
    return row is not None and row["score"] >= threshold


def only_heart_rate(features):
    pts = score_table(features).iloc[0]
    return pts.get("heart_rate", 0) > 0 and pts.drop(["heart_rate", "total"]).sum() == 0


def current_episode(con, patient_id, measured_at):
    """The patient's latest alert, open or acknowledged, whose episode is still going: a worrying reading
    within the last 30 minutes. A late reading (sent after a signal loss) joins the episode it belongs to."""
    return con.execute("SELECT * FROM alerts WHERE patient_id = ? AND measured_at <= ? "
                       "AND COALESCE(last_reading_at, measured_at) >= ? ORDER BY created_at DESC LIMIT 1",
                       (patient_id, (measured_at + EPISODE_GAP).isoformat(),
                        (measured_at - EPISODE_GAP).isoformat())).fetchone()


def raise_alert(con, patient, reading_id, measured_at, features, reason, source, location):
    """One alert per episode (alarm fatigue). Worrying readings join the episode's alert, open or acknowledged,
    so a clinician who has acknowledged is not paged again for the same problem - unless it is still going
    an hour after they acknowledged it: then one reminder alert."""
    episode = current_episode(con, patient["id"], measured_at)
    if episode:
        acknowledged = episode["status"] == "acknowledged" and episode["acknowledged_at"]
        if not (acknowledged and measured_at - parse_time(episode["acknowledged_at"]) >= REMIND_AFTER):
            con.execute("UPDATE alerts SET readings_in_episode = readings_in_episode + 1, "
                        "last_reading_at = MAX(COALESCE(last_reading_at, measured_at), ?) WHERE id = ?",
                        (measured_at.isoformat(), episode["id"]))
            return None
        reason = "Still abnormal 1 hour after this alert was acknowledged: " + reason
    vitals = {v: (None if pd.isna(features[v].iloc[0]) else float(features[v].iloc[0])) for v in VITALS}
    cur = con.execute("INSERT INTO alerts (patient_id, clinician_id, reading_id, measured_at, created_at, vitals, reason, "
                      "source, location, last_reading_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                      (patient["id"], patient["clinician_id"], reading_id, measured_at.isoformat(), now_utc().isoformat(),
                       json.dumps(vitals), reason, source, location, measured_at.isoformat()))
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
    for v in VITALS + ["resp_rate", "skin_temp_change"]:
        value = message.get(v)
        if impossible(v, value):
            errors.append(f"{v}={value}")
            value = None
        values[v] = value
    values["irregular_rhythm"] = None if message.get("irregular_rhythm") is None else int(bool(message["irregular_rhythm"]))

    columns = VITALS + EXTRAS
    cur = con.execute(f"INSERT INTO readings (message_id, patient_id, measured_at, received_at, {', '.join(columns)}, "
                      f"activity, sensor_error, buffered) VALUES (?, ?, ?, ?, {', '.join('?' * len(columns))}, ?, ?, ?)",
                      (message["message_id"], patient["id"], measured_at.isoformat(), now_utc().isoformat(),
                       *[values[v] for v in columns], message.get("activity"), ", ".join(errors) or None,
                       int(bool(message.get("buffered")))))
    reading_id = cur.lastrowid

    features = feature_row(history(con, patient["id"], measured_at), now=pd.Timestamp(measured_at))
    limits = thresholds_for(con, patient["id"])
    watch = patient["device"] in WEARABLES
    score, threshold, scored, net = None, WATCH_ALERT_SCORE, None, None
    if features[["heart_rate", "spo2"]].isna().all(axis=None):
        status, p_crit = "Unknown", None                     # sensor dropout: no data, no false alert (T7)
    elif watch:
        (scored, score, threshold, status), p_crit = kit_judgement(con, patient, values, limits, measured_at), None
    else:
        status, p_crit = classify(features, limits)
        score = int(score_table(on_target(pd.DataFrame([values], dtype=float), limits)).total.iloc[0])
        net = safety_net(features, limits)
        if net and status == "Normal":
            status = "Warning"
    con.execute("UPDATE readings SET status = ?, p_critical = ?, score = ? WHERE id = ?", (status, p_crit, score, reading_id))

    alert_id, reasons, source = None, [], None
    exercising = message.get("activity") == "exercise"
    if status == "Critical" and not (exercising and only_heart_rate(features)):
        reasons.append("Critical: " + explain(features, p_crit)); source = "model"
    if watch and score is not None and score >= threshold and watch_score_before(con, patient["id"], measured_at, threshold):
        bracelet = "systolic_bp" in scored
        seen = ", ".join([explain(scored)] + context(values))
        reasons.append(f"Possible deterioration ({'watch + BP bracelet' if bracelet else 'watch only'}): {seen}, on 2 "
                       "readings in a row. " + ("Core temperature is not measured" if bracelet else
                                                "Blood pressure and temperature are not measured") + ": please confirm")
        source = "watch score"
    if not watch and status != "Critical" and net:
        reasons.append(net); source = source or "safety net"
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
