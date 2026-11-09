"""The phone app (edge): works with no signal, alarms by itself, saves battery (R9, R11)."""
from edge.gateway import PhoneGateway


def make(online=True):
    sent = []
    gw = PhoneGateway(lambda batch: sent.append(batch) or True, location=lambda: "51.5,-0.1")
    gw.set_online(online)
    return gw, sent


def r(i, **v):
    base = dict(heart_rate=72, spo2=97)
    base.update(v)
    return {"message_id": f"m{i}", "patient_id": "P001", "measured_at": f"2026-11-20T09:{i:02d}:00+00:00", **base}


def flat(sent):
    return [x for batch in sent for x in batch]


def test_stable_readings_are_batched_to_save_battery():
    gw, sent = make()
    for i in range(10):
        gw.receive(r(i, heart_rate=70 + i % 3))
    assert len(sent) == 2 and len(flat(sent)) == 10          # 10 readings, 2 radio messages


def test_no_signal_readings_are_kept_and_sent_later():
    gw, sent = make()
    gw.set_online(False)
    for i in range(12):
        gw.receive(r(i, heart_rate=70 + i % 3))
    assert sent == []                                        # nothing lost, nothing sent yet
    gw.set_online(True)
    assert [x["message_id"] for x in flat(sent)] == [f"m{i}" for i in range(12)]


def test_phone_alarms_with_no_signal():
    gw, sent = make(online=False)
    for i in range(3):
        gw.receive(r(i, spo2=85))
    assert gw.local_alarms and "SpO2 below 88%" in gw.local_alarms[0][1]   # patient warned at once
    gw.set_online(True)
    urgent = [x for x in flat(sent) if x.get("edge_alert")]
    assert len(urgent) == 1 and urgent[0]["location"] == "51.5,-0.1"       # clinician told when signal returns


def test_phone_alarms_once_per_episode():
    gw, _ = make()
    for i in range(10):
        gw.receive(r(i, spo2=85))                    # stays low: one alarm, not ten
    assert len(gw.local_alarms) == 1
    gw.receive(r(10, spo2=95))                       # recovers
    for i in range(11, 14):
        gw.receive(r(i, spo2=84))                    # falls again: a new episode
    assert len(gw.local_alarms) == 2


def test_location_only_on_urgent_readings():
    gw, sent = make()
    for i in range(5):
        gw.receive(r(i, heart_rate=70 + i))
    assert all(x.get("location") is None for x in flat(sent))


def test_red_reading_is_sent_immediately():
    gw, sent = make()
    gw.receive(r(0, systolic_bp=85))                         # SBP 85 scores 3 NEWS2 points
    assert len(sent) == 1


def test_duplicate_and_impossible_values():
    gw, sent = make()
    gw.receive(r(0, heart_rate=300))
    gw.receive(r(0, heart_rate=300))                         # Bluetooth retry: same message again
    assert gw.stats["duplicates"] == 1 and gw.stats["sensor_errors"] == 1
    gw.flush()
    assert flat(sent)[0]["heart_rate"] is None


def test_frozen_sensor_is_reported_once():
    gw, sent = make()
    for i in range(15):
        gw.receive(r(i, heart_rate=80, spo2=95))
    frozen = [a for a in gw.local_alarms if "frozen" in a[1]]
    assert len(frozen) == 1
