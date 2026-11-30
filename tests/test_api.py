"""System tests for the API: one test per row of docs/test-plan.md (T1, T3-T11).

Each test gets a fresh database with the three demo clinicians and thirteen demo patients:
P001-P005 Community clinician 1 and P006-P010 Community clinician 2 (smartwatch or fitness band, in the community),
P011-P013 Ward clinician 1 (hospital bedside monitor: every vital sign, judged by the model).
"""
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app import main
from app.security import device_key
from app.seed import seed

PASSWORD = "test-only-password"
def phone(pid):
    """The headers of one patient's own phone (each phone has its own key)."""
    return {"X-Device-Id": pid, "X-Device-Key": device_key(main.GATEWAY_KEY, pid)}


def post_batch(api, batch):
    """What a phone does: send its batch with its own key. Returns True if delivered."""
    return api.post("/ingest", json=batch, headers=phone(batch[0]["patient_id"])).status_code == 200
T0 = datetime(2026, 11, 20, 9, 0, tzinfo=timezone.utc)
HEALTHY = dict(heart_rate=72, spo2=97, systolic_bp=122, diastolic_bp=78, temperature=36.8)
CRITICAL = dict(heart_rate=138, spo2=86, systolic_bp=86, diastolic_bp=50, temperature=39.4)
WATCH_WORRYING = dict(heart_rate=125, spo2=89)        # HR +2, SpO2 +3: watch score 5
WARD, WARD2 = "P011", "P012"                          # Ward clinician 1's hospital patients


@pytest.fixture
def api(tmp_path):
    con = main.use_database(tmp_path / "test.db")
    seed(con, PASSWORD)
    return TestClient(main.app)


def login(api, username):
    r = api.post("/auth/login", json={"username": username, "password": PASSWORD})
    assert r.status_code == 200
    return {"Authorization": "Bearer " + r.json()["token"]}


def reading(pid, minute, msg=None, **vitals):
    return {"message_id": msg or f"{pid}-{minute}", "patient_id": pid,
            "measured_at": (T0 + timedelta(minutes=minute)).isoformat(), **vitals}


def send(api, *readings):
    results = []
    for r in readings:                         # each patient's readings come from that patient's own phone
        response = api.post("/ingest", json=[r], headers=phone(r["patient_id"]))
        assert response.status_code == 200, response.text
        results += response.json()["results"]
    return results


def test_T1_readings_from_ten_patients_are_all_stored(api):
    batch = [reading(f"P{p:03d}", m, **HEALTHY) for p in range(1, 11) for m in range(10)]
    send(api, *batch)
    stored = main.con.execute("SELECT COUNT(*) FROM readings").fetchone()[0]
    assert stored == 100


def test_T3_critical_reading_alerts_the_assigned_clinician(api):
    result = send(api, reading(WARD, 0, **CRITICAL))[0]
    assert result["status"] == "Critical" and result["alert_id"]
    alerts = api.get("/alerts", headers=login(api, "ward1")).json()
    assert len(alerts) == 1
    alert = alerts[0]
    assert alert["patient_id"] == WARD                                  # patient ID
    assert alert["vitals"]["spo2"] == 86 and alert["vitals"]["heart_rate"] == 138   # the vitals
    assert alert["measured_at"].startswith("2026-11-20T09:00")          # the timestamp
    assert "SpO2 86" in alert["reason"]                                 # why it fired
    assert api.get("/alerts", headers=login(api, "community1")).json() == []    # not sent to another clinician


def test_T4_clinician_cannot_see_another_clinicians_patient(api):
    patel = login(api, "community2")
    for path in ["/patients/P001", "/patients/P001/readings", "/patients/P001/alerts", "/patients/P001/thresholds"]:
        assert api.get(path, headers=patel).status_code == 403
    assert api.get("/patients/P006", headers=patel).status_code == 200
    assert {p["id"] for p in api.get("/patients", headers=patel).json()} == {f"P{i:03d}" for i in range(6, 11)}


def test_T4_no_token_no_access(api):
    assert api.get("/patients", headers={"Authorization": "Bearer made-up"}).status_code == 401
    assert api.post("/auth/login", json={"username": "community1", "password": "wrong"}).status_code == 401
    assert api.post("/ingest", json=[], headers={"X-Device-Id": "P001", "X-Device-Key": "wrong"}).status_code == 401


def test_T5_history_is_in_measured_time_order(api):
    send(api, reading("P001", 2, **HEALTHY), reading("P001", 0, **HEALTHY), reading("P001", 1, **HEALTHY))
    rows = main.con.execute("SELECT measured_at FROM readings WHERE patient_id = 'P001' ORDER BY measured_at").fetchall()
    history = api.get("/patients/P001/readings", params={"hours": 24 * 3650}, headers=login(api, "community1")).json()
    assert [r["measured_at"] for r in history] == [r[0] for r in rows]
    assert len(history) == 3


def test_T7_sensor_dropout_no_crash_no_false_alert(api):
    send(api, reading("P001", 0, **HEALTHY))
    result = send(api, reading("P001", 30))[0]          # every vital missing
    assert result["status"] == "Unknown" and result["alert_id"] is None
    partial = send(api, reading("P002", 0, heart_rate=75))[0]   # only one vital
    assert partial["alert_id"] is None


def test_T8_late_reading_stored_in_order_without_a_second_alert(api):
    first = send(api, reading(WARD, 10, **CRITICAL))[0]
    late = send(api, reading(WARD, 5, **CRITICAL))[0]   # measured earlier, arrives later
    assert first["alert_id"] and late["alert_id"] is None
    assert main.con.execute("SELECT COUNT(*) FROM alerts").fetchone()[0] == 1
    order = [r[0] for r in main.con.execute("SELECT measured_at FROM readings ORDER BY measured_at")]
    assert order[0].startswith("2026-11-20T09:05")


def test_T9_impossible_value_is_a_sensor_error_not_an_alert(api):
    result = send(api, reading("P001", 0, **{**HEALTHY, "heart_rate": 250}))[0]
    assert result["sensor_error"] == ["heart_rate=250.0"]
    assert result["alert_id"] is None


def test_T10_same_message_twice_gives_one_alert(api):
    message = reading(WARD, 0, msg="phone-42", **CRITICAL)
    first, again = send(api, message)[0], send(api, message)[0]
    assert first["alert_id"] and again["result"] == "duplicate ignored"
    assert main.con.execute("SELECT COUNT(*) FROM readings").fetchone()[0] == 1
    assert main.con.execute("SELECT COUNT(*) FROM alerts").fetchone()[0] == 1


def test_T11_threshold_changes_alerts_for_one_patient_only(api):
    khan = login(api, "community1")
    slightly_low = {**HEALTHY, "spo2": 93}
    assert send(api, reading("P001", 0, **slightly_low))[0]["alert_id"] is None      # no limit yet
    r = api.put("/patients/P001/thresholds", json={"spo2_low": 94, "reason": "test"}, headers=khan)
    assert r.status_code == 200 and r.json() == {"spo2_low": 94}
    assert send(api, reading("P001", 60, **slightly_low))[0]["alert_id"]              # P001: now alerts
    assert send(api, reading("P002", 60, **slightly_low))[0]["alert_id"] is None      # P002: unchanged
    patel = login(api, "community2")
    assert api.put("/patients/P001/thresholds", json={"spo2_low": 98, "reason": "test"}, headers=patel).status_code == 403


def test_copd_target_spo2_is_respected(api):
    """A clinician can lower a COPD patient's SpO2 limit (like NEWS2 Scale 2): 89% is then on target."""
    copd_usual = {**HEALTHY, "spo2": 89}
    khan = login(api, "community1")
    api.put("/patients/P003/thresholds", json={"spo2_low": 88, "reason": "COPD target"}, headers=khan)
    result = send(api, reading("P003", 0, **copd_usual))[0]
    assert result["status"] == "Normal" and result["alert_id"] is None


def test_one_alert_per_episode_then_a_new_episode(api):
    ids = [send(api, reading(WARD, m, **CRITICAL))[0]["alert_id"] for m in range(5)]
    assert ids[0] and ids[1:] == [None] * 4
    alert = api.get("/alerts", headers=login(api, "ward1")).json()[0]
    assert alert["readings_in_episode"] == 5
    assert send(api, reading(WARD, 120, **CRITICAL))[0]["alert_id"]       # 2 hours later: new episode


def test_acknowledged_episode_is_not_paged_again_until_an_hour_later(api):
    """Found in the portal review (17 Nov 2026): after Acknowledge, the next worrying reading raised a NEW alert for
    the same ongoing problem. Now it joins the acknowledged episode; still abnormal an hour later = one reminder."""
    first = send(api, reading(WARD, 0, **CRITICAL))[0]["alert_id"]
    ack_time = (T0 + timedelta(minutes=1)).isoformat()
    main.con.execute("UPDATE alerts SET status = 'acknowledged', acknowledged_at = ? WHERE id = ?", (ack_time, first))
    later = [send(api, reading(WARD, m, **CRITICAL))[0]["alert_id"] for m in range(2, 60, 5)]
    assert later == [None] * len(later)                                  # same episode: no new page
    assert main.con.execute("SELECT readings_in_episode FROM alerts WHERE id = ?", (first,)).fetchone()[0] == 1 + len(later)
    reminder = send(api, reading(WARD, 62, **CRITICAL))[0]["alert_id"]
    assert reminder and "Still abnormal 1 hour after" in main.con.execute(
        "SELECT reason FROM alerts WHERE id = ?", (reminder,)).fetchone()[0]


def test_an_episode_lasts_while_worrying_readings_keep_coming(api):
    ids = [send(api, reading(WARD, m, **CRITICAL))[0]["alert_id"] for m in range(0, 50, 10)]   # 40 min, never a 30-min gap
    assert ids[0] and ids[1:] == [None] * 4


def test_acknowledge_and_escalation(api):
    alert_id = send(api, reading(WARD, 0, **CRITICAL))[0]["alert_id"]
    main.con.execute("UPDATE alerts SET created_at = ? WHERE id = ?",
                     ((datetime.now(timezone.utc) - timedelta(minutes=15)).isoformat(), alert_id))
    ahmed = login(api, "ward1")
    assert api.get("/alerts", headers=ahmed).json()[0]["escalated"] is True
    done = api.post(f"/alerts/{alert_id}/acknowledge", headers=ahmed).json()
    assert done["status"] == "acknowledged" and done["escalated"] is False
    assert api.post(f"/alerts/{alert_id}/acknowledge", headers=login(api, "community2")).status_code == 403


def test_location_only_kept_with_critical_alerts(api):
    send(api, reading(WARD, 0, location="51.50,-0.12", **HEALTHY))
    send(api, reading(WARD2, 0, location="51.50,-0.12", **CRITICAL))
    rows = main.con.execute("SELECT patient_id, location FROM alerts").fetchall()
    assert [(r[0], r[1]) for r in rows] == [(WARD2, "51.50,-0.12")]
    assert "location" not in [c[1] for c in main.con.execute("PRAGMA table_info(readings)")]


def test_phone_alarm_reaches_the_clinician(api):
    result = send(api, reading("P001", 0, edge_alert=True, edge_reason="SpO2 below 88% for 3 minutes",
                               **{**HEALTHY, "spo2": 90}))[0]
    alert = api.get("/alerts", headers=login(api, "community1")).json()[0]
    assert result["alert_id"] and alert["source"] in ("phone (edge)", "model")


def test_every_access_is_audited(api):
    khan = login(api, "community1")
    api.get("/patients/P001", headers=khan)
    api.get("/patients/P006", headers=khan)       # refused (Community clinician 2's patient)
    actions = [r["action"] for r in api.get("/audit", headers=khan).json()]
    assert "viewed patient" in actions and "refused: not own patient" in actions


# ---------- smartwatch / fitness band patients (community) ----------
def test_watch_alert_needs_two_worrying_readings_in_a_row(api):
    first = send(api, reading("P001", 0, **WATCH_WORRYING))[0]
    assert first["status"] == "Warning" and first["alert_id"] is None       # one reading could be a glitch
    second = send(api, reading("P001", 1, **WATCH_WORRYING))[0]
    assert second["alert_id"]
    alert = api.get("/alerts", headers=login(api, "community1")).json()[0]
    assert alert["source"] == "watch score" and "please confirm" in alert["reason"]


def test_one_worrying_watch_reading_then_normal_does_not_alert(api):
    send(api, reading("P001", 0, **WATCH_WORRYING))
    assert send(api, reading("P001", 1, heart_rate=80, spo2=96))[0]["alert_id"] is None
    assert send(api, reading("P001", 2, heart_rate=81))[0]["alert_id"] is None


def test_watch_patient_is_never_called_critical_without_bp_and_temperature(api):
    result = send(api, reading("P002", 0, heart_rate=138, spo2=86))[0]
    assert result["status"] == "Warning" and result["p_critical"] is None   # judged by the watch score, not the model


def test_each_patient_has_a_device(api):
    devices = {p["id"]: p["device"] for p in api.get("/patients", headers=login(api, "community1")).json()}
    assert set(devices.values()) <= {"smartwatch", "fitness band"}
    ward = {p["device"] for p in api.get("/patients", headers=login(api, "ward1")).json()}
    assert ward == {"hospital monitor"}


def test_clinician_list_shows_names_and_latest_values(api):
    send(api, reading("P003", 0, heart_rate=81, spo2=94))
    p = next(p for p in api.get("/patients", headers=login(api, "community1")).json() if p["id"] == "P003")
    assert p["name"] == "Patient C"
    assert p["latest_heart_rate"] == 81 and p["latest_spo2"] == 94 and p["latest_score"] is not None


def test_old_log_ins_are_renamed_in_place_and_patients_have_no_names(tmp_path):
    """30 Nov 2026: clinicians renamed (dr.khan -> community1 ...) and patient names replaced by letters. An existing
    database keeps every patient, alert and limit with the same clinician."""
    from app import db
    con = db.connect(tmp_path / "old.db")
    con.execute("INSERT INTO clinicians (username, display_name, password_hash) VALUES ('dr.khan', 'Dr A. Khan', 'x$1$00$00')")
    old_id = con.execute("SELECT id FROM clinicians WHERE username = 'dr.khan'").fetchone()[0]
    con.execute("INSERT INTO patients (id, name, clinician_id, risk_group, conditions, diabetic, age_band, device) "
                "VALUES ('P003', 'An old name', ?, 'High', 'copd', 0, '70-79', 'smartwatch')", (old_id,))
    seed(con, PASSWORD)
    row = con.execute("SELECT id, display_name FROM clinicians WHERE username = 'community1'").fetchone()
    assert tuple(row) == (old_id, "Community clinician 1")
    assert con.execute("SELECT COUNT(*) FROM clinicians WHERE username LIKE 'dr.%'").fetchone()[0] == 0
    assert con.execute("SELECT clinician_id, name FROM patients WHERE id = 'P003'").fetchone()[:] == (old_id, "Patient C")
    names = [r[0] for r in con.execute("SELECT name FROM patients ORDER BY id")]
    assert names[0] == "Patient A" and names[-1] == "Patient M" and all(n.startswith("Patient ") for n in names)
