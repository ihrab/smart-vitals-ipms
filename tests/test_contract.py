"""Tests for the seams (Week 9): the phone-to-API contract, the adapter, safe limit changes,
the missing-data signal, and one end-to-end test from the phone to the clinician's history.

The test pyramid: many fast unit tests (adapter, contract), contract tests at the API seam,
and a few end-to-end tests that follow one reading the whole way.
"""
from app import contract, main
from edge.gateway import PhoneGateway
from tests.test_api import HEALTHY, KEY, api, login, reading, send  # noqa: F401  (api is a fixture)

APP_2 = {"heart_rate": 88, "SpO2": 86.7}                 # app 2.0 renamed spo2 to SpO2


# ---------- unit: the adapter and the contract ----------
def test_adapter_renames_spo2_and_says_so():
    adapted, notes = contract.adapt(reading("P001", 0, **APP_2))
    assert adapted["spo2"] == 86.7 and "SpO2" not in adapted
    assert notes == ["SpO2 -> spo2"]


def test_adapter_converts_uk_glucose_units():
    adapted, notes = contract.adapt(reading("P001", 0, glucose=2.8, glucose_unit="mmol/L"))
    assert adapted["glucose"] == 50.4 and "glucose_unit" not in adapted     # 2.8 mmol/L is a dangerously low 50 mg/dL
    assert contract.to_mg_dl(20.4, "mmol/L") == 367.5 and contract.to_mg_dl(110, "mg/dL") == 110


def test_contract_names_every_problem():
    bad = {"message_id": "x", "patient_id": "P001", "heart_rate": "fast", "pulse": 80}
    problems = contract.schema_problems(bad)
    assert "unknown field: pulse" in problems
    assert "missing field: measured_at" in problems
    assert "wrong type: heart_rate = 'fast'" in problems
    assert contract.schema_problems(contract.adapt(reading("P001", 0, **APP_2))[0]) == []


# ---------- contract tests at the API seam ----------
def test_app_2_reading_keeps_its_oxygen_value(api):
    """Without the adapter this reading was stored with SpO2 missing and judged on heart rate alone: silent."""
    result = send(api, reading("P001", 0, **APP_2))[0]
    assert result["result"] == "stored" and result["adapted"] == ["SpO2 -> spo2"]
    stored = main.con.execute("SELECT spo2 FROM readings WHERE patient_id = 'P001'").fetchone()[0]
    assert stored == 86.7


def test_unknown_field_is_rejected_loudly_not_dropped(api):
    result = send(api, reading("P001", 0, heart_rate=80, oxygen=97))[0]
    assert result["result"] == "rejected" and result["problems"] == ["unknown field: oxygen"]
    assert main.con.execute("SELECT COUNT(*) FROM readings").fetchone()[0] == 0           # nothing half-stored
    logged = main.con.execute("SELECT detail FROM audit WHERE action = 'rejected reading'").fetchone()[0]
    assert "unknown field: oxygen" in logged                                              # visible in the log


def test_unknown_glucose_unit_is_rejected(api):
    result = send(api, reading("P001", 0, glucose=5.0, glucose_unit="g/L"))[0]
    assert result["result"] == "rejected" and "unknown field: glucose_unit" in result["problems"]


def test_one_bad_reading_does_not_block_the_rest_of_a_batch(api):
    results = send(api, reading("P001", 0, **HEALTHY), reading("P001", 1, pulse=80), reading("P001", 2, **HEALTHY))
    assert [r["result"] for r in results] == ["stored", "rejected", "stored"]


# ---------- end to end: phone -> API -> clinician's history ----------
def test_end_to_end_app_2_reading_reaches_the_clinicians_history(api):
    phone = PhoneGateway(send=lambda batch: api.post("/ingest", json=batch, headers=KEY).status_code == 200,
                         batch_every=1)
    phone.receive(reading("P001", 0, msg="P001-e2e", **APP_2))
    history = api.get("/patients/P001/readings", params={"hours": 24 * 3650}, headers=login(api, "dr.khan")).json()
    assert [(r["message_id"], r["spo2"], r["heart_rate"]) for r in history] == [("P001-e2e", 86.7, 88)]


# ---------- safe limit changes (R10) ----------
def test_changing_a_limit_needs_a_reason_and_a_possible_value(api):
    khan = login(api, "dr.khan")
    no_reason = api.put("/patients/P003/thresholds", json={"spo2_low": 88}, headers=khan)
    assert no_reason.status_code == 422 and "a reason is required" in no_reason.json()["detail"]["problems"][0]
    impossible = api.put("/patients/P003/thresholds", json={"spo2_low": 40, "reason": "typo"}, headers=khan)
    assert impossible.status_code == 422 and "spo2_low: 40" in impossible.json()["detail"]["problems"][0]
    upside_down = api.put("/patients/P003/thresholds", json={"hr_low": 90, "hr_high": 80, "reason": "x"}, headers=khan)
    assert upside_down.status_code == 422
    ok = api.put("/patients/P003/thresholds", json={"spo2_low": 88, "reason": "COPD: target 88-92%"}, headers=khan)
    assert ok.status_code == 200
    logged = main.con.execute("SELECT detail FROM audit WHERE action = 'changed thresholds'").fetchone()[0]
    assert "because: COPD: target 88-92%" in logged


# ---------- the missing-data signal ----------
def test_patient_list_says_when_oxygen_was_last_measured(api):
    send(api, reading("P001", 0, **HEALTHY), reading("P001", 5, heart_rate=75))          # second one: no oxygen
    me = next(p for p in api.get("/patients", headers=login(api, "dr.khan")).json() if p["id"] == "P001")
    assert me["last_reading"].startswith("2026-11-20T09:05") and me["last_spo2"].startswith("2026-11-20T09:00")
