"""The portal's demo switch: off unless the operator enables it; when on, two of my patients' simulated bodies
deteriorate and their readings take the normal path to an alert (nothing is written to the alerts table by hand)."""
from datetime import datetime, timedelta, timezone

from app import main
from simulator.run import apply_demo, build_patients
from tests.test_api import api, login, phone  # noqa: F401  (api is a fixture)


def test_demo_controls_are_off_unless_enabled(api):
    me = login(api, "community1")
    assert api.get("/demo", headers=me).json()["enabled"] is False
    assert api.post("/demo", json={"on": True}, headers=me).status_code == 404
    assert api.get("/demo/state", headers=phone("P001")).status_code == 404


def test_switching_on_picks_two_of_my_patients_and_is_audited(api, monkeypatch):
    monkeypatch.setattr(main, "DEMO_CONTROLS", True)
    me = login(api, "community1")
    state = api.post("/demo", json={"on": True}, headers=me).json()
    assert state["on"] and state["patients"] == [["P003", "copd exacerbation"], ["P001", "sepsis-like"]]  # COPD first
    assert api.get("/demo/state", headers=phone("P002")).json()["patients"] == state["patients"]
    assert api.get("/demo/state", headers={"X-Device-Id": "P002", "X-Device-Key": "wrong"}).status_code == 401
    actions = [r[0] for r in main.con.execute("SELECT action FROM audit ORDER BY id")]
    assert "demo mode on" in actions
    assert api.post("/demo", json={"on": False}, headers=me).json()["on"] is False
    assert main.con.execute("SELECT COUNT(*) FROM alerts").fetchone()[0] == 0        # the switch itself raises nothing


def test_a_recently_alerted_patient_is_skipped(api, monkeypatch):
    monkeypatch.setattr(main, "DEMO_CONTROLS", True)
    now = datetime.now(timezone.utc).isoformat()
    main.con.execute("INSERT INTO alerts (patient_id, clinician_id, measured_at, created_at, vitals, reason, source, last_reading_at) "
                     "SELECT 'P003', clinician_id, ?, ?, '{}', 'test', 'kit', ? FROM patients WHERE id = 'P003'", (now, now, now))
    state = api.post("/demo", json={"on": True}, headers=login(api, "community1")).json()
    assert [pid for pid, _ in state["patients"]] == ["P001", "P002"]    # P003's readings would only join its episode


def test_the_simulator_plays_the_switch_once_and_recovers_when_off():
    now = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    people = build_patients(now - timedelta(hours=1), 1, seed=7)
    p003 = next(p for p in people if p.pid == "P003")
    on = {"on": True, "since": now.isoformat(), "patients": [["P003", "copd exacerbation"], ["P001", "sepsis-like"]]}
    applied = apply_demo(people, on, None, now)
    assert applied == on["since"] and apply_demo(people, on, applied, now) == applied       # applied once only
    assert p003.strength(now + timedelta(minutes=2), "copd exacerbation") == 1.0
    p001 = next(p for p in people if p.pid == "P001")
    assert p001.strength(now, "sepsis-like") == 0 and p001.strength(now + timedelta(minutes=3), "sepsis-like") == 1.0
    later = now + timedelta(minutes=5)
    assert apply_demo(people, {"on": False}, applied, later) is None
    assert p003.strength(later + timedelta(minutes=1), "copd exacerbation") == 0          # switched off: recovered
