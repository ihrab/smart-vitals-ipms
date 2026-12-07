"""Smart Vitals API (FastAPI). Run:  uvicorn app.main:app --reload   then open http://localhost:8000/docs

Who can call what:
  * phone gateways  -> POST /ingest            (X-Device-Id + its own X-Device-Key: one patient per phone)
  * clinicians      -> everything else         (log in at POST /auth/login, then send the token)
A clinician only ever sees their own patients: anything else is refused with HTTP 403 (R5, test T4).
The doctor's portal (portal/) is served at /portal and uses only these endpoints, like any other client.
"""
import json
import os
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import List, Optional

import pandas as pd
from fastapi import Body, Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import src.settings  # noqa: F401  (reads .env)
from app import contract, db, insights, monitor
from app.security import check_password, device_key, new_session

ROOT = Path(__file__).resolve().parents[1]
GATEWAY_KEY = os.environ.get("GATEWAY_KEY", "dev-gateway-key")     # set a real one in .env
app = FastAPI(title="Smart Vitals API", version="1.0",
              description="Intelligent Patient Monitoring System for MedLink (simulated data only).")
con = db.connect()

# The portal may only load its own files and Google's font files: an injected script could not run (XSS)
PORTAL_POLICY = ("default-src 'self'; style-src 'self' https://fonts.googleapis.com; "
                 "font-src https://fonts.gstatic.com; img-src 'self' data:; frame-ancestors 'none'")


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    if request.url.path.startswith("/portal"):
        response.headers["Content-Security-Policy"] = PORTAL_POLICY
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-cache"      # re-check on every load: an update is never stuck behind an old copy
    return response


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
    resp_rate: Optional[float] = Field(None, description="breaths per minute (watch, while still)")
    skin_temp_change: Optional[float] = Field(None, description="°C from the patient's usual skin temperature (a trend)")
    irregular_rhythm: Optional[bool] = Field(None, description="the watch's irregular-rhythm check")
    buffered: bool = Field(False, description="kept on the phone while there was no signal, sent later")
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
def gateway(x_device_id: str = Header(...), x_device_key: str = Header(...)):
    """Which patient's phone is calling. Each phone has its own key, valid only for its own patient."""
    if not secrets.compare_digest(x_device_key, device_key(GATEWAY_KEY, x_device_id)):
        monitor.audit(con, "refused device", patient_id=x_device_id[:20], detail="wrong device key"); con.commit()
        raise HTTPException(401, "unknown device")
    return x_device_id


def clinician(authorization: str = Header(...)):
    token = authorization.removeprefix("Bearer ").strip()
    row = con.execute("SELECT c.* , s.expires_at FROM sessions s JOIN clinicians c ON c.id = s.clinician_id "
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


@app.post("/ingest")
def ingest(readings: List[dict] = Body(..., description="readings in the shape of `Reading` (docs/api.md)"),
           device=Depends(gateway)):
    """Readings from a phone gateway: one, or a batch sent after the signal came back.
    Each reading is adapted (known app changes) and then checked strictly against the contract: a reading
    that still breaks it is rejected loudly - in its result and in the audit log - never stored half-read."""
    results = []
    for raw in readings:
        reading, notes = contract.adapt(raw)
        problems = contract.schema_problems(reading)
        if reading.get("patient_id") not in (None, device):
            problems.append(f"this phone may only send readings for {device}")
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


# ---------- the doctor's portal ----------
READING_COLUMNS = "patient_id, measured_at, buffered, status, score, activity, " + ", ".join(insights.MEASURES)


def recent_readings(patient_ids, since):
    marks = ", ".join("?" * len(patient_ids))
    return insights.readings_frame(con.execute(
        f"SELECT {READING_COLUMNS} FROM readings WHERE patient_id IN ({marks}) AND measured_at >= ? ORDER BY measured_at",
        (*patient_ids, since.isoformat())).fetchall())


def patient_card(p, data, open_alerts, now):
    latest = insights.latest_values(data, now)
    word, why = insights.state(p, data, latest, open_alerts, now)
    return {"id": p["id"], "name": p["name"], "age_band": p["age_band"], "conditions": p["conditions"],
            "risk_group": p["risk_group"], "device": p["device"], "kit": insights.kit_text(p),
            "spo2_target": monitor.thresholds_for(con, p["id"]).get("spo2_low"),
            "state": word, "why": why, "latest": latest,
            "changes": insights.changes(latest, insights.usual(data, now))[:3],
            "activity": data.activity.dropna().iloc[-1] if data.activity.notna().any() else None,
            "last_reading": data.measured_at.iloc[-1] if len(data) else None,
            "spark": {"heart_rate": insights.spark(data, now, "heart_rate"), "spo2": insights.spark(data, now, "spo2")},
            "alert": open_alerts[0] if open_alerts else None}


@app.get("/overview")
def overview(me=Depends(clinician)):
    """Everything the triage board needs, for my patients only, in one call."""
    now = pd.Timestamp.now(tz="UTC")
    patients = [dict(r) for r in con.execute("SELECT * FROM patients WHERE clinician_id = ? ORDER BY id", (me["id"],))]
    data = recent_readings([p["id"] for p in patients], now - insights.BASELINE[0]) if patients else None
    alerts = [monitor.with_escalation(r) for r in con.execute(
        "SELECT * FROM alerts WHERE clinician_id = ? AND status = 'open' ORDER BY measured_at DESC", (me["id"],))]
    cards = [patient_card(p, data[data.patient_id == p["id"]], [a for a in alerts if a["patient_id"] == p["id"]], now)
             for p in patients]
    return {"now": now.isoformat(), "clinician": me["display_name"], "patients": cards}


@app.get("/patients/{patient_id}/story")
def story(patient_id: str, hours: float = 24, me=Depends(clinician)):
    """One patient's day for the patient page: every measurement on one timeline, and what happened."""
    p = own_patient(patient_id, me)
    hours = min(max(hours, 1), 24 * 7)
    now = pd.Timestamp.now(tz="UTC")
    since = now - timedelta(hours=hours)
    data = recent_readings([patient_id], min(since, now - insights.BASELINE[0]))
    window = data[data.time >= since]
    alerts = [monitor.with_escalation(r) for r in con.execute(
        "SELECT * FROM alerts WHERE patient_id = ? AND (status = 'open' OR created_at >= ?) ORDER BY created_at DESC",
        (patient_id, since.isoformat()))]
    changed = [dict(r) for r in con.execute(
        "SELECT at, detail FROM audit WHERE patient_id = ? AND action = 'changed thresholds' AND at >= ?",
        (patient_id, since.isoformat()))]
    limits = monitor.thresholds_for(con, patient_id)
    latest = insights.latest_values(data, now)
    open_alerts = [a for a in alerts if a["status"] == "open"]
    word, why = insights.state(p, data, latest, open_alerts, now)
    viewed_lately = con.execute("SELECT 1 FROM audit WHERE clinician_id = ? AND patient_id = ? AND action = 'viewed patient' "
                                "AND at >= ?", (me["id"], patient_id, (now - timedelta(minutes=30)).isoformat())).fetchone()
    if not viewed_lately:            # the page refreshes itself every 10 s: one view per 30 minutes, not a flood
        monitor.audit(con, "viewed patient", me["id"], patient_id); con.commit()
    series ={"t": window.measured_at.tolist(), "status": window.status.where(window.status.notna(), None).tolist()}
    for m in insights.MEASURES:
        series[m] = [None if pd.isna(v) else float(v) for v in window[m]]
    return {"now": now.isoformat(), "from": since.isoformat(), "hours": hours,
            "patient": {**patient_card(p, data, open_alerts, now), "state": word, "why": why},
            "every": insights.device_every(p), "limits": limits, "usual": insights.usual(data, now),
            "score": insights.score_breakdown(p, latest, limits), "alerts": alerts,
            "activity": insights.activity_segments(window),
            "events": insights.events(p, window, alerts, changed), "series": series}


@app.get("/accuracy")
def accuracy(me=Depends(clinician)):
    """The measured results shown on the portal's Accuracy page (models/test_results.json)."""
    return json.loads((ROOT / "models" / "test_results.json").read_text())


# ---------- demo switch (for presenting the prototype; off unless DEMO_CONTROLS=1) ----------
DEMO_CONTROLS = os.environ.get("DEMO_CONTROLS") == "1"
DEMO_QUIET = timedelta(minutes=90)     # a patient alerted this recently is skipped: their readings would join that episode


class DemoSwitch(BaseModel):
    on: bool


def demo_state():
    row = con.execute("SELECT * FROM demo WHERE id = 1").fetchone()
    if row is None:
        return {"on": False, "since": None, "patients": []}
    return {"on": bool(row["active"]), "since": row["since"], "patients": json.loads(row["patients"] or "[]")}


def demo_patients(me, now):
    """Two of my patients with no alert in the last 90 minutes, a COPD patient first. Their simulated bodies
    deteriorate and the readings take the real path (phone, /ingest, alerting), so nothing is written by hand."""
    recent = {r["patient_id"] for r in con.execute(
        "SELECT patient_id FROM alerts WHERE COALESCE(last_reading_at, measured_at) >= ?", ((now - DEMO_QUIET).isoformat(),))}
    mine = [dict(r) for r in con.execute("SELECT * FROM patients WHERE clinician_id = ? ORDER BY id", (me["id"],))
            if r["id"] not in recent]
    mine.sort(key=lambda p: ("copd" not in (p["conditions"] or ""), p["id"]))
    return [[p["id"], "copd exacerbation" if "copd" in (p["conditions"] or "") else "sepsis-like"] for p in mine[:2]]


@app.get("/demo")
def get_demo(me=Depends(clinician)):
    return {"enabled": DEMO_CONTROLS, **(demo_state() if DEMO_CONTROLS else {"on": False, "since": None, "patients": []})}


@app.post("/demo")
def set_demo(switch: DemoSwitch, me=Depends(clinician)):
    if not DEMO_CONTROLS:
        raise HTTPException(404, "demo controls are switched off")
    now = datetime.now(timezone.utc)
    patients = demo_patients(me, now) if switch.on else []
    if switch.on and not patients:
        raise HTTPException(409, "every one of your patients had an alert in the last 90 minutes: try again later")
    con.execute("INSERT INTO demo (id, active, since, patients, changed_by) VALUES (1, ?, ?, ?, ?) "
                "ON CONFLICT(id) DO UPDATE SET active = excluded.active, since = excluded.since, "
                "patients = excluded.patients, changed_by = excluded.changed_by",
                (int(switch.on), now.isoformat(), json.dumps(patients), me["id"]))
    monitor.audit(con, "demo mode on" if switch.on else "demo mode off", me["id"],
                  detail=", ".join(pid for pid, _ in patients)); con.commit()
    return {"enabled": True, **demo_state()}


@app.get("/demo/state")
def demo_for_simulator(device=Depends(gateway)):
    """What the patient simulator should play out. Needs a phone's key; a real deployment has no demo controls."""
    if not DEMO_CONTROLS:
        raise HTTPException(404, "demo controls are switched off")
    return demo_state()


@app.get("/", include_in_schema=False)
def home():
    return RedirectResponse("/portal/")


app.mount("/portal", StaticFiles(directory=ROOT / "portal", html=True, check_dir=False), name="portal")
