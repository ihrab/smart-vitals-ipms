"""The simulated feed tells the truth about time (found by an audit on 17 Nov 2026).

Bug: live mode ran the patients' bodies on a clock 6x faster than real time but stamped readings with the
real time, and gave live readings a different ID scheme from history. Readings per hour jumped from 60 to
334, and a restart replayed history over minutes that were already stored (594 duplicate minutes for one
patient). Now there is one clock and one ID per patient-minute.
"""
from datetime import datetime, timedelta, timezone

from edge.gateway import PhoneGateway
from simulator.run import build_patients, history, schedule_demo
from tests.test_api import KEY, api, login  # noqa: F401  (api is a fixture)
from app import main

START = datetime(2026, 11, 20, 9, 0, tzinfo=timezone.utc)


def replay(api, people, minutes):
    gateways = {p.pid: PhoneGateway(lambda b: api.post("/ingest", json=b, headers=KEY).status_code == 200)
                for p in people}
    history(people, gateways, START, minutes)


def test_a_restart_never_stores_a_minute_twice(api):
    replay(api, build_patients(START, 1, seed=7), 60)
    first = main.con.execute("SELECT COUNT(*) FROM readings").fetchone()[0]
    replay(api, build_patients(START, 1, seed=99), 60)          # restart, different random values
    duplicates = main.con.execute("SELECT COUNT(*) FROM (SELECT patient_id, measured_at FROM readings "
                                  "GROUP BY patient_id, measured_at HAVING COUNT(*) > 1)").fetchone()[0]
    assert duplicates == 0
    assert main.con.execute("SELECT COUNT(*) FROM readings").fetchone()[0] == first


def test_one_reading_per_patient_per_minute_stamped_with_its_minute(api):
    people = build_patients(START, 1, seed=7)
    replay(api, people, 60)
    rows = main.con.execute("SELECT measured_at FROM readings WHERE patient_id = 'P011' ORDER BY measured_at").fetchall()
    times = [datetime.fromisoformat(r[0]) for r in rows]
    assert len(times) == 60                                      # a ward monitor: every minute, never more
    assert all(b - a == timedelta(minutes=1) for a, b in zip(times, times[1:]))
    reading = next(p for p in people if p.pid == "P011").reading(START)
    assert reading["message_id"] == "P011-202611200900" and reading["measured_at"] == START.isoformat()


def test_demo_emergency_develops_within_minutes_in_real_time():
    people = build_patients(START, 1, seed=7)
    lost, back = schedule_demo(people, START)
    p003 = next(p for p in people if p.pid == "P003")
    assert p003.strength(START + timedelta(minutes=3), "copd exacerbation") == 0.5
    assert p003.strength(START + timedelta(minutes=6), "copd exacerbation") == 1.0
    assert (lost - START, back - START) == (timedelta(minutes=7), timedelta(minutes=10))
