"""The doctor's portal: the server-side logic it draws (app/insights.py) and its endpoints."""
from datetime import datetime, timedelta, timezone

import pandas as pd

from app import insights, main
from tests.test_api import HEALTHY, api, login, reading, send  # noqa: F401  (api is a fixture)

NOW = pd.Timestamp("2026-11-20T12:00:00Z")
PATIENT = {"id": "P004", "device": "fitness band", "addons": ""}


def frame(rows):
    return insights.readings_frame([{"patient_id": "P004", "status": "Normal", "score": 0, "activity": "resting",
                                     **{m: None for m in insights.MEASURES}, **r} for r in rows])


def minutes_ago(n):
    return (NOW - timedelta(minutes=n)).isoformat()


def test_state_words():
    calm = frame([{"measured_at": minutes_ago(1), "heart_rate": 70, "spo2": 97}])
    assert insights.state(PATIENT, calm, insights.latest_values(calm, NOW), [], NOW)[0] == "Stable"
    old = frame([{"measured_at": minutes_ago(30), "heart_rate": 70, "spo2": 97}])
    assert insights.state(PATIENT, old, {}, [], NOW)[0] == "No signal"
    no_o2 = frame([{"measured_at": minutes_ago(m), "heart_rate": 70} for m in range(100, 0, -1)])
    assert insights.state(PATIENT, no_o2, insights.latest_values(no_o2, NOW), [], NOW)[0] == "No oxygen data"
    rhythm = frame([{"measured_at": minutes_ago(1), "heart_rate": 90, "spo2": 97, "irregular_rhythm": 1}])
    assert insights.state(PATIENT, rhythm, insights.latest_values(rhythm, NOW), [], NOW)[0] == "Keep an eye"
    assert insights.state(PATIENT, calm, {}, [{"reason": "x"}], NOW) == ("Alert", "x")


def test_changes_compare_with_the_patients_own_usual():
    past = [{"measured_at": minutes_ago(m), "heart_rate": 70, "resp_rate": 16} for m in range(1500, 130, -10)]
    data = frame(past + [{"measured_at": minutes_ago(1), "heart_rate": 72, "resp_rate": 24}])
    found = insights.changes(insights.latest_values(data, NOW), insights.usual(data, NOW))
    assert [c["text"] for c in found] == ["Breathing 24/min (up from usual 16)"]      # heart rate barely moved


def test_a_gap_stays_a_gap_in_the_sparkline():
    data = frame([{"measured_at": minutes_ago(m), "heart_rate": 70} for m in list(range(360, 240, -1)) + list(range(60, 0, -1))])
    line = insights.spark(data, NOW, "heart_rate")
    assert len(line) == 24 and line[0] is not None and None in line and line[-1] is not None


def test_exercise_does_not_make_a_patient_keep_an_eye():
    run = frame([{"measured_at": minutes_ago(m), "heart_rate": 150, "spo2": 97, "status": "Warning", "activity": "exercise"}
                 for m in range(10, 0, -1)])
    assert insights.state(PATIENT, run, insights.latest_values(run, NOW), [], NOW)[0] == "Stable"


def test_events_name_charging_and_signal_gaps():
    start = pd.Timestamp("2026-11-20T06:50:00Z")
    rows = [{"measured_at": (start + timedelta(minutes=m)).isoformat(), "heart_rate": 70} for m in range(10)]
    rows += [{"measured_at": (start + timedelta(minutes=m)).isoformat(), "heart_rate": 70} for m in range(40, 50)]
    rows += [{"measured_at": (start + timedelta(minutes=m)).isoformat(), "heart_rate": 70} for m in range(80, 90)]
    texts = [e["text"] for e in insights.events({"device": "smartwatch"}, frame(rows), [], [])]
    assert "Watch off charging for 31 min" in texts and "No signal for 31 min" in texts


def test_readings_the_phone_kept_during_no_signal_become_one_event(api):
    from edge.gateway import PhoneGateway
    from tests.test_api import KEY
    phone = PhoneGateway(send=lambda batch: api.post("/ingest", json=batch, headers=KEY).status_code == 200, batch_every=1)
    now = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    for m in range(10, 0, -1):
        phone.set_online(not (7 >= m >= 5))                                 # no signal for 3 minutes
        t = now - timedelta(minutes=m)
        phone.receive({"message_id": f"P004-{t:%H%M}", "patient_id": "P004", "measured_at": t.isoformat(),
                       "heart_rate": 70, "spo2": 97})
    kept = main.con.execute("SELECT COUNT(*) FROM readings WHERE buffered = 1").fetchone()[0]
    assert kept == 3
    story = api.get("/patients/P004/story", params={"hours": 1}, headers=login(api, "dr.khan")).json()
    texts = [e["text"] for e in story["events"] if e["kind"] == "gap"]
    assert len(texts) == 1 and "the phone kept 3 readings" in texts[0]


def test_overview_is_my_patients_only_with_states_and_changes(api):
    send(api, reading("P001", 0, **HEALTHY), reading("P006", 0, **HEALTHY))
    board = api.get("/overview", headers=login(api, "dr.khan")).json()
    assert [p["id"] for p in board["patients"]] == ["P001", "P002", "P003", "P004", "P005"]
    p1 = board["patients"][0]
    assert p1["name"] == "Daniel Okafor" and p1["kit"] == ["Fitness band", "BP bracelet"]
    assert {"state", "why", "latest", "changes", "spark", "alert"} <= set(p1)


def test_story_has_one_timeline_and_is_audited(api):
    now = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    for m in range(30, 0, -1):
        t = now - timedelta(minutes=m)
        send(api, {"message_id": f"P002-{t:%H%M}", "patient_id": "P002", "measured_at": t.isoformat(),
                   "heart_rate": 80, "spo2": 97, "resp_rate": 15, "activity": "resting"})
    khan = login(api, "dr.khan")
    story = api.get("/patients/P002/story", params={"hours": 6}, headers=khan).json()
    assert len(story["series"]["t"]) == 30 and story["series"]["resp_rate"][0] == 15
    assert story["every"]["glucose"] == 5 and story["every"]["systolic_bp"] == 120     # P002's kit
    assert story["patient"]["state"] == "Stable" and story["activity"][0]["activity"] == "resting"
    assert story["score"]["threshold"] == 4                                             # no bracelet BP yet
    assert api.get("/patients/P006/story", headers=khan).status_code == 403
    api.get("/patients/P002/story", headers=khan)                  # the page refreshing itself
    viewed = main.con.execute("SELECT COUNT(*) FROM audit WHERE action = 'viewed patient'").fetchone()[0]
    assert viewed == 1                                             # one view, not one per refresh


def test_portal_is_served_with_a_strict_security_policy(api):
    page = api.get("/portal/")
    assert page.status_code == 200 and "Doctor's portal" in page.text
    policy = page.headers["content-security-policy"]
    assert "default-src 'self'" in policy and "unsafe-inline" not in policy
    assert api.get("/", follow_redirects=False).headers["location"] == "/portal/"
    assert api.get("/overview").status_code in (401, 422)                   # no token, no data
    assert api.get("/accuracy", headers=login(api, "dr.khan")).json()["smartwatch"]["bp_bracelet_alert_score"] == 5
