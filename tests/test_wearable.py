"""The simulated devices send only what the real devices can measure (src/devices.py)."""
from datetime import datetime, timedelta, timezone

from simulator.wearable import Patient

MONDAY = datetime(2026, 11, 23, 0, 0, tzinfo=timezone.utc)


def day(p, start_hour=8, minutes=120):
    start = MONDAY + timedelta(hours=start_hour)
    return [p.reading(start + timedelta(minutes=m)) for m in range(minutes)]


def test_smartwatch_sends_heart_rate_and_some_spo2_only():
    readings = [r for r in day(Patient("P010", [], seed=1, device="smartwatch", routine="worker")) if r]
    assert all(r["systolic_bp"] is None and r["temperature"] is None and r["glucose"] is None for r in readings)
    spo2 = sum(r["spo2"] is not None for r in readings)
    assert 8 <= spo2 <= 14                                     # about every 10 minutes over 2 hours


def test_fitness_band_measures_spo2_less_often():
    readings = day(Patient("P004", [], seed=2, device="fitness band", routine="worker"))
    assert sum(r["spo2"] is not None for r in readings) <= 5   # about every 30 minutes


def test_hospital_monitor_sends_every_vital_sign():
    readings = day(Patient("P011", ["heart failure"], seed=3, device="hospital monitor", routine="inpatient"))
    assert sum(r["systolic_bp"] is not None for r in readings) == 2          # hourly
    assert sum(r["temperature"] is not None for r in readings) == 2
    assert sum(r["spo2"] is not None for r in readings) > 100                # every minute


def test_watch_rechecks_spo2_every_minute_when_it_looks_low():
    p = Patient("P003", ["copd"], seed=4, device="smartwatch", routine="retired")
    start = MONDAY + timedelta(hours=12)
    p.episodes.append((start, start + timedelta(hours=2), "copd exacerbation"))
    readings = [p.reading(start + timedelta(minutes=m)) for m in range(60)]
    late = readings[30:]                                       # the episode is at full strength
    assert sum(r["spo2"] is not None for r in late) >= 25      # re-checked every minute, not every 10


def test_smartwatch_is_off_charging_each_morning():
    p = Patient("P002", ["diabetes"], seed=5, device="smartwatch", routine="worker")
    assert p.reading(MONDAY + timedelta(hours=7, minutes=10)) is None
    assert p.reading(MONDAY + timedelta(hours=7, minutes=40)) is not None


def test_daily_routine_home_and_work():
    worker = Patient("P001", ["hypertension"], device="fitness band", routine="worker")
    assert worker.activity(MONDAY + timedelta(hours=11)) == "working"
    assert worker.activity(MONDAY + timedelta(hours=8, minutes=30)) == "walking"       # commuting
    assert worker.activity(MONDAY + timedelta(days=5, hours=11)) == "resting"          # Saturday at home
    assert Patient("P011", [], routine="inpatient").activity(MONDAY + timedelta(hours=11)) == "resting"
