"""Smart Vitals API (FastAPI). Run:  uvicorn app.main:app --reload   then open http://localhost:8000/docs

Who can call what:
  * phone gateways  -> POST /ingest            (device key in the X-Device-Key header)
  * clinicians      -> everything else         (log in at POST /auth/login, then send the token)
A clinician only ever sees their own patients: anything else is refused with HTTP 403 (R5, test T4).
"""
import os
import secrets
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import Body, Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

import src.settings  # noqa: F401  (reads .env)
from app import contract, db, monitor
from app.security import check_password, new_session

GATEWAY_KEY = os.environ.get("GATEWAY_KEY", "dev-gateway-key")     # set a real one in .env
app = FastAPI(title="Smart Vitals API", version="1.0",
              description="Intelligent Patient Monitoring System for MedLink (simulated data only).")
con = db.connect()


def use_database(path):
    """Point the API at another database file (tests use a fresh one each time)."""
    global con
    con = db.connect(path)
    return con


# ---------- data shapes ----------
class Reading(BaseModel):
    message_id: str = Field(description="unique per reading: a resend with the same ID is ignored")
    patient_id: str
    measured_at: str = Field(description="ISO time the device measured it (UTC)")
    heart_rate: Optional[float] = None
    spo2: Optional[float] = None
    systolic_bp: Optional[float] = None
    diastolic_bp: Optional[float] = None
    temperature: Optional[float] = None
    glucose: Optional[float] = None
    activity: Optional[str] = Field(None, description="resting / sleeping / walking / exercise")
    edge_alert: bool = False
    edge_reason: Optional[str] = None
    location: Optional[str] = Field(None, description="sent by the phone only with an urgent reading")


class Login(BaseModel):
    username: str
    password: str


class Thresholds(BaseModel):
    hr_low: Optional[float] = None
    hr_high: Optional[float] = None
    spo2_low: Optional[float] = None
    sbp_low: Optional[float] = None
    sbp_high: Optional[float] = None
    temp_high: Optional[float] = None
    glucose_low: Optional[float] = None
    glucose_high: Optional[float] = None
    reason: str = Field("", description="why the limits change: required, it goes in the audit log")


# A limit outside these ranges cannot be a sensible clinical choice (e.g. "page if SpO2 below 40")
POSSIBLE = {"hr_low": (25, 100), "hr_high": (60, 200), "spo2_low": (75, 98), "sbp_low": (60, 130),
            "sbp_high": (110, 230), "temp_high": (37, 41), "glucose_low": (40, 110), "glucose_high": (140, 500)}
PAIRS = [("hr_low", "hr_high"), ("sbp_low", "sbp_high"), ("glucose_low", "glucose_high")]


def limit_problems(values, reason):
    problems = [] if reason.strip() else ["a reason is required (it goes in the audit log)"]
    for key, value in values.items():
        low, high = POSSIBLE[key]
        if value is not None and not low <= value <= high:
            problems.append(f"{key}: {value:g} is not a possible limit (allowed {low} to {high})")
    for low_key, high_key in PAIRS:
        if values.get(low_key) is not None and values.get(high_key) is not None and values[low_key] >= values[high_key]:
            problems.append(f"{low_key} must be below {high_key}")
    return problems


# ---------- who is calling ----------
def gateway(x_device_key: str = Header(...)):
    if not secrets.compare_digest(x_device_key, GATEWAY_KEY):
        raise HTTPException(401, "unknown device")


def clinician(authorization: str = Header(...)):
    token = authorization.removeprefix("Bearer ").strip()
    row = con.execute("SELECT c.* , s.expires_at FROM sessions s JOIN clinicians c ON c.id = s.clinician_id "
                      "WHERE s.token = ?", (token,)).fetchone()
    if row is None or monitor.parse_time(row["expires_at"]) < datetime.now(timezone.utc):
        raise HTTPException(401, "please log in")
    return dict(row)


def patient_user(authorization: str = Header(...)):
    """A patient logged in to the patient view. Their token only opens /me/... (never clinician endpoints)."""
    token = authorization.removeprefix("Bearer ").strip()
    row = con.execute("SELECT p.*, s.expires_at FROM patient_sessions s JOIN patients p ON p.id = s.patient_id "
                      "WHERE s.token = ?", (token,)).fetchone()
    if row is None or monitor.parse_time(row["expires_at"]) < datetime.now(timezone.utc):
        raise HTTPException(401, "please log in")
    return dict(row)


def own_patient(patient_id, me):
    patient = con.execute("SELECT * FROM patients WHERE id = ?", (patient_id,)).fetchone()
    if patient is None:
        raise HTTPException(404, "no such patient")
    if patient["clinician_id"] != me["id"]:
        monitor.audit(con, "refused: not own patient", me["id"], patient_id); con.commit()
        raise HTTPException(403, "this patient is not assigned to you")
    return dict(patient)


# ---------- endpoints ----------
@app.get("/health")
def health():
    return {"status": "ok", "model": monitor.INFO["model"], "critical_threshold": monitor.CRITICAL_THRESHOLD}


@app.post("/ingest", dependencies=[Depends(gateway)])
def ingest(readings: List[dict] = Body(..., description="readings in the shape of `Reading` (docs/api.md)")):
    """Readings from a phone gateway: one, or a batch sent after the signal came back.
    Each reading is adapted (known app changes) and then checked strictly against the contract: a reading
    that still breaks it is rejected loudly - in its result and in the audit log - never stored half-read."""
    results = []
    for raw in readings:
        reading, notes = contract.adapt(raw)
        problems = contract.schema_problems(reading)
        if problems:
            monitor.audit(con, "rejected reading", patient_id=str(raw.get("patient_id")),
                          detail=f"{raw.get('message_id')}: {'; '.join(problems)}")
            results.append({"message_id": raw.get("message_id"), "result": "rejected", "problems": problems})
            continue
        result = monitor.ingest(con, Reading(**reading).model_dump())
        results.append({**result, "adapted": notes} if notes else result)
    con.commit()
    return {"received": len(readings), "results": results}


@app.post("/auth/login")
def login(body: Login):
    row = con.execute("SELECT * FROM clinicians WHERE username = ?", (body.username,)).fetchone()
    if row is None or not check_password(body.password, row["password_hash"]):
        monitor.audit(con, "failed log-in", detail=body.username); con.commit()
        raise HTTPException(401, "wrong username or password")
    token, expires = new_session()
    con.execute("INSERT INTO sessions VALUES (?, ?, ?)", (token, row["id"], expires))
    monitor.audit(con, "log-in", row["id"]); con.commit()
    return {"token": token, "expires_at": expires, "display_name": row["display_name"]}


@app.post("/auth/patient-login")
def patient_login(body: Login):
    row = con.execute("SELECT * FROM patient_accounts WHERE username = ?", (body.username.lower(),)).fetchone()
    if row is None or not check_password(body.password, row["password_hash"]):
        monitor.audit(con, "failed patient log-in", detail=body.username); con.commit()
        raise HTTPException(401, "wrong username or password")
    token, expires = new_session()
    con.execute("INSERT INTO patient_sessions VALUES (?, ?, ?)", (token, row["patient_id"], expires))
    monitor.audit(con, "patient log-in", patient_id=row["patient_id"]); con.commit()
    name = con.execute("SELECT name FROM patients WHERE id = ?", (row["patient_id"],)).fetchone()["name"]
    return {"token": token, "expires_at": expires, "display_name": name, "patient_id": row["patient_id"]}


@app.get("/me")
def me_patient(me=Depends(patient_user)):
    """The patient-facing view: only this patient's own record, latest status and care-team contact."""
    doctor = con.execute("SELECT display_name FROM clinicians WHERE id = ?", (me["clinician_id"],)).fetchone()
    last = con.execute("SELECT status, measured_at FROM readings WHERE patient_id = ? ORDER BY measured_at DESC LIMIT 1",
                       (me["id"],)).fetchone()
    open_alert = con.execute("SELECT COUNT(*) FROM alerts WHERE patient_id = ? AND status = 'open'", (me["id"],)).fetchone()[0]
    return {"id": me["id"], "name": me["name"], "device": me["device"], "conditions": me["conditions"],
            "spo2_target": monitor.thresholds_for(con, me["id"]).get("spo2_low"),
            "clinician": doctor["display_name"], "last_status": last["status"] if last else None,
            "last_reading": last["measured_at"] if last else None, "care_team_alerted": bool(open_alert)}


@app.get("/me/readings")
def me_readings(hours: float = 24, me=Depends(patient_user)):
    """The patient's own readings only: there is no way to ask for another patient's (R5)."""
    since = datetime.fromtimestamp(datetime.now(timezone.utc).timestamp() - hours * 3600, timezone.utc).isoformat()
    rows = con.execute("SELECT measured_at, heart_rate, spo2, systolic_bp, diastolic_bp, temperature, glucose, activity, "
                       "status FROM readings WHERE patient_id = ? AND measured_at >= ? ORDER BY measured_at",
                       (me["id"], since)).fetchall()
    return [dict(r) for r in rows]


@app.get("/patients")
def my_patients(me=Depends(clinician)):
    rows = con.execute("""
        SELECT p.*, (SELECT status FROM readings r WHERE r.patient_id = p.id ORDER BY measured_at DESC LIMIT 1) AS last_status,
               (SELECT MAX(measured_at) FROM readings r WHERE r.patient_id = p.id) AS last_reading,
               (SELECT MAX(measured_at) FROM readings r WHERE r.patient_id = p.id AND r.spo2 IS NOT NULL) AS last_spo2,
               (SELECT heart_rate FROM readings r WHERE r.patient_id = p.id AND r.heart_rate IS NOT NULL
                ORDER BY measured_at DESC LIMIT 1) AS latest_heart_rate,
               (SELECT spo2 FROM readings r WHERE r.patient_id = p.id AND r.spo2 IS NOT NULL
                ORDER BY measured_at DESC LIMIT 1) AS latest_spo2,
               (SELECT score FROM readings r WHERE r.patient_id = p.id AND r.score IS NOT NULL
                ORDER BY measured_at DESC LIMIT 1) AS latest_score,
               (SELECT activity FROM readings r WHERE r.patient_id = p.id AND r.activity IS NOT NULL
                ORDER BY measured_at DESC LIMIT 1) AS latest_activity,
               (SELECT COUNT(*) FROM alerts a WHERE a.patient_id = p.id AND a.status = 'open') AS open_alerts,
               t.spo2_low AS spo2_target
        FROM patients p LEFT JOIN thresholds t ON t.patient_id = p.id
        WHERE p.clinician_id = ? ORDER BY open_alerts DESC, p.id""", (me["id"],)).fetchall()
    return [dict(r) for r in rows]


@app.get("/patients/{patient_id}")
def patient(patient_id: str, me=Depends(clinician)):
    p = own_patient(patient_id, me)
    monitor.audit(con, "viewed patient", me["id"], patient_id); con.commit()
    return p


@app.get("/patients/{patient_id}/readings")
def readings(patient_id: str, hours: float = 24, me=Depends(clinician)):
    """History in time order (R6), by the time each reading was measured, not when it arrived."""
    own_patient(patient_id, me)
    since = (datetime.now(timezone.utc).timestamp() - hours * 3600)
    rows = con.execute("SELECT * FROM readings WHERE patient_id = ? AND measured_at >= ? ORDER BY measured_at",
                       (patient_id, datetime.fromtimestamp(since, timezone.utc).isoformat())).fetchall()
    return [dict(r) for r in rows]


@app.get("/patients/{patient_id}/alerts")
def patient_alerts(patient_id: str, me=Depends(clinician)):
    own_patient(patient_id, me)
    rows = con.execute("SELECT * FROM alerts WHERE patient_id = ? ORDER BY measured_at DESC", (patient_id,)).fetchall()
    return [monitor.with_escalation(r) for r in rows]


@app.get("/alerts")
def my_alerts(status: str = "open", me=Depends(clinician)):
    rows = con.execute("SELECT * FROM alerts WHERE clinician_id = ? AND (? = 'all' OR status = ?) "
                       "ORDER BY status = 'open' DESC, measured_at DESC", (me["id"], status, status)).fetchall()
    return [monitor.with_escalation(r) for r in rows]


@app.post("/alerts/{alert_id}/acknowledge")
def acknowledge(alert_id: int, me=Depends(clinician)):
    alert = con.execute("SELECT * FROM alerts WHERE id = ?", (alert_id,)).fetchone()
    if alert is None:
        raise HTTPException(404, "no such alert")
    own_patient(alert["patient_id"], me)
    con.execute("UPDATE alerts SET status = 'acknowledged', acknowledged_by = ?, acknowledged_at = ? WHERE id = ?",
                (me["id"], datetime.now(timezone.utc).isoformat(), alert_id))
    monitor.audit(con, "acknowledged alert", me["id"], alert["patient_id"], f"alert {alert_id}"); con.commit()
    return monitor.with_escalation(con.execute("SELECT * FROM alerts WHERE id = ?", (alert_id,)).fetchone())


@app.get("/patients/{patient_id}/thresholds")
def get_thresholds(patient_id: str, me=Depends(clinician)):
    own_patient(patient_id, me)
    return monitor.thresholds_for(con, patient_id)


@app.put("/patients/{patient_id}/thresholds")
def set_thresholds(patient_id: str, body: Thresholds, me=Depends(clinician)):
    """R10: alert limits for this patient only, set by their own clinician with a reason. Empty values remove
    a limit. Impossible limits are refused (422): a wrong limit could silence a real emergency."""
    own_patient(patient_id, me)
    values = body.model_dump()
    reason = values.pop("reason")
    problems = limit_problems(values, reason)
    if problems:
        raise HTTPException(422, {"outcome": "invalid", "problems": problems})
    con.execute("INSERT OR REPLACE INTO thresholds (patient_id, " + ", ".join(values) + ", updated_by, updated_at) "
                "VALUES (?, " + ", ".join("?" * len(values)) + ", ?, ?)",
                (patient_id, *values.values(), me["id"], datetime.now(timezone.utc).isoformat()))
    monitor.audit(con, "changed thresholds", me["id"], patient_id,
                  f"{ {k: v for k, v in values.items() if v is not None} } because: {reason.strip()}")
    con.commit()
    return monitor.thresholds_for(con, patient_id)


@app.get("/audit")
def audit_log(me=Depends(clinician)):
    rows = con.execute("SELECT * FROM audit WHERE clinician_id = ? ORDER BY id DESC LIMIT 200", (me["id"],)).fetchall()
    return [dict(r) for r in rows]
