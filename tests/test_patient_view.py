"""The patient-facing view (R5: a patient sees only their own data)."""
from tests.test_api import HEALTHY, PASSWORD, WATCH_WORRYING, api, login, reading, send  # noqa: F401  (api is a fixture)


def patient_login(api, username, password=PASSWORD):
    return api.post("/auth/patient-login", json={"username": username, "password": password})


def as_patient(api, username):
    r = patient_login(api, username)
    assert r.status_code == 200
    return {"Authorization": "Bearer " + r.json()["token"]}


def test_patient_sees_only_their_own_readings(api):
    send(api, reading("P003", 0, **HEALTHY), reading("P001", 0, heart_rate=99, spo2=95))
    me = as_patient(api, "p003")
    mine = api.get("/me/readings", params={"hours": 24 * 3650}, headers=me).json()
    assert [r["heart_rate"] for r in mine] == [72]                     # P003's reading only, never P001's
    profile = api.get("/me", headers=me).json()
    assert profile["id"] == "P003" and profile["name"] == "Margaret Hughes" and profile["clinician"] == "Dr A. Khan"


def test_patient_token_cannot_open_clinician_endpoints(api):
    me = as_patient(api, "p003")
    for path in ["/patients", "/patients/P003", "/patients/P003/readings", "/alerts", "/audit"]:
        assert api.get(path, headers=me).status_code == 401
    assert api.get("/me", headers=login(api, "dr.khan")).status_code == 401     # and the other way round


def test_patient_is_told_when_the_care_team_has_been_alerted(api):
    me = as_patient(api, "p002")                       # not P003: 89% oxygen is on target for her COPD
    assert api.get("/me", headers=me).json()["care_team_alerted"] is False
    send(api, reading("P002", 0, **WATCH_WORRYING), reading("P002", 1, **WATCH_WORRYING))
    assert api.get("/me", headers=me).json()["care_team_alerted"] is True


def test_wrong_patient_password_is_refused_and_audited(api):
    assert patient_login(api, "p003", "wrong").status_code == 401
    from app import main
    assert main.con.execute("SELECT COUNT(*) FROM audit WHERE action = 'failed patient log-in'").fetchone()[0] == 1


def test_clinician_list_shows_names_and_latest_values(api):
    send(api, reading("P003", 0, heart_rate=81, spo2=94))
    p = next(p for p in api.get("/patients", headers=login(api, "dr.khan")).json() if p["id"] == "P003")
    assert p["name"] == "Margaret Hughes"
    assert p["latest_heart_rate"] == 81 and p["latest_spo2"] == 94 and p["latest_score"] is not None
