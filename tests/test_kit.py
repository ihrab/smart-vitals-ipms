"""The modern community kit: watch (+ BP bracelet, + glucose sensor) and how it is judged (src/devices.py)."""
from datetime import datetime, timezone

from app import main
from simulator.wearable import Patient
from src.devices import addons_for, kit
from tests.test_api import api, login, reading, send  # noqa: F401  (api is a fixture)

BRACELET = "P002"            # diabetes + hypertension: smartwatch + BP bracelet + glucose sensor
WATCH_ONLY = "P004"          # no long-term condition: fitness band only


def test_each_patient_gets_the_add_ons_their_conditions_need(api):
    rows = {r["id"]: r["addons"] for r in main.con.execute("SELECT id, addons FROM patients")}
    assert rows["P002"] == "bp bracelet,glucose sensor"
    assert rows["P001"] == "bp bracelet" and rows["P007"] == "glucose sensor"
    assert rows["P003"] == "" and rows["P011"] == ""            # COPD only; a ward monitor needs no add-ons
    assert addons_for(["diabetes"], "hospital monitor") == []
    assert kit("fitness band", ["glucose sensor"])["glucose"] == 5


def test_bracelet_patient_is_scored_with_blood_pressure_and_flags_at_5(api):
    worrying = dict(heart_rate=112, spo2=93, systolic_bp=105)             # +2 +2 +1 = 5
    first = send(api, reading(BRACELET, 0, **worrying))[0]
    second = send(api, reading(BRACELET, 1, **worrying))[0]
    assert first["alert_id"] is None and second["alert_id"]
    reason = main.con.execute("SELECT reason FROM alerts").fetchone()[0]
    assert "watch + BP bracelet" in reason and "SBP 105" in reason


def test_bracelet_blood_pressure_stays_in_the_score_for_4_hours(api):
    send(api, reading(BRACELET, 0, heart_rate=80, spo2=97, systolic_bp=99))     # a bracelet reading (+2)
    later = dict(heart_rate=112, spo2=94)                                         # +2 +1, plus BP from 3 h ago
    send(api, reading(BRACELET, 180, **later))
    assert send(api, reading(BRACELET, 181, **later))[0]["alert_id"]             # 2 + 1 + 2 = 5, twice


def test_watch_only_patient_keeps_the_watch_threshold_of_4(api):
    worrying = dict(heart_rate=112, spo2=93)                                      # +2 +2 = 4
    send(api, reading(WATCH_ONLY, 0, **worrying))
    assert send(api, reading(WATCH_ONLY, 1, **worrying))[0]["alert_id"]
    assert "watch only" in main.con.execute("SELECT reason FROM alerts").fetchone()[0]


def test_breathing_rate_skin_and_rhythm_are_stored_and_named_but_not_scored(api):
    calm_but_fast_breathing = dict(heart_rate=75, spo2=97, resp_rate=28, skin_temp_change=0.9, irregular_rhythm=True)
    results = send(api, reading(WATCH_ONLY, 0, **calm_but_fast_breathing),
                   reading(WATCH_ONLY, 1, **calm_but_fast_breathing))
    assert all(r["alert_id"] is None and r["status"] == "Normal" for r in results)
    row = main.con.execute("SELECT resp_rate, skin_temp_change, irregular_rhythm FROM readings LIMIT 1").fetchone()
    assert tuple(row) == (28, 0.9, 1)
    worrying = dict(heart_rate=112, spo2=93, resp_rate=26)
    send(api, reading(WATCH_ONLY, 10, **worrying))
    send(api, reading(WATCH_ONLY, 11, **worrying))
    assert "breathing 26/min" in main.con.execute("SELECT reason FROM alerts").fetchone()[0]


def test_impossible_breathing_rate_is_a_sensor_error(api):
    result = send(api, reading(WATCH_ONLY, 0, heart_rate=70, spo2=97, resp_rate=95))[0]
    assert result["sensor_error"] == ["resp_rate=95.0"] and result["alert_id"] is None


def test_kit_devices_report_what_they_measure():
    when = datetime(2026, 11, 20, 13, 10, tzinfo=timezone.utc)          # a Friday, 13:10
    p2 = Patient("P002", ["diabetes", "hypertension"], seed=1, device="smartwatch", routine="worker",
                 addons=("bp bracelet", "glucose sensor"))
    r = p2.reading(when)
    assert r["glucose"] is not None                                     # glucose sensor: every 5 minutes
    assert r["systolic_bp"] is None and r["temperature"] is None       # bracelet only every 2 h; no core temp
    assert p2.reading(datetime(2026, 11, 20, 14, 0, tzinfo=timezone.utc))["systolic_bp"] is not None
    p5 = Patient("P005", ["arrhythmia"], seed=1, device="smartwatch", routine="retired")
    assert p5.reading(datetime(2026, 11, 20, 13, 15, tzinfo=timezone.utc))["irregular_rhythm"] is True
    assert p5.reading(datetime(2026, 11, 20, 16, 15, tzinfo=timezone.utc))["irregular_rhythm"] is False
    band = Patient("P004", [], seed=1, device="fitness band", routine="worker")
    assert band.reading(datetime(2026, 11, 20, 12, 0, tzinfo=timezone.utc))["irregular_rhythm"] is None
