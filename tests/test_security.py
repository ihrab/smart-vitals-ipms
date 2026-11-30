"""Week 10 security (STRIDE): one key per phone, a fingerprinted model, slow salted password hashes."""
import json
import shutil

import pytest

from app import main, monitor
from app.security import ROUNDS, check_password, device_key, hash_password
from tests.test_api import HEALTHY, api, phone, reading  # noqa: F401  (api is a fixture)


def test_a_phone_can_only_send_its_own_patients_readings(api):
    """Spoofing / tampering: P003's lost phone cannot claim P012's readings."""
    r = api.post("/ingest", json=[reading("P012", 0, **HEALTHY)], headers=phone("P003"))
    assert r.status_code == 200 and r.json()["results"][0]["result"] == "rejected"
    assert "this phone may only send readings for P003" in r.json()["results"][0]["problems"]
    assert main.con.execute("SELECT COUNT(*) FROM readings").fetchone()[0] == 0
    ok = api.post("/ingest", json=[reading("P003", 0, **HEALTHY)], headers=phone("P003")).json()
    assert ok["results"][0]["result"] == "stored"


def test_a_made_up_or_borrowed_key_is_refused(api):
    stolen = {"X-Device-Id": "P012", "X-Device-Key": device_key(main.GATEWAY_KEY, "P003")}    # P003's key, says P012
    assert api.post("/ingest", json=[reading("P012", 0, **HEALTHY)], headers=stolen).status_code == 401
    assert api.post("/ingest", json=[], headers={"X-Device-Id": "P003", "X-Device-Key": "guess"}).status_code == 401
    assert main.con.execute("SELECT COUNT(*) FROM audit WHERE action = 'refused device'").fetchone()[0] == 2
    assert device_key("secret", "P003") != device_key("secret", "P004")


def test_a_swapped_or_changed_model_file_is_refused(tmp_path):
    """Tampering: one changed byte and the API will not start, instead of silently missing emergencies."""
    info = json.loads((monitor.ROOT / "models" / "smart_vitals_model.json").read_text())
    good = tmp_path / "model.joblib"
    shutil.copy(monitor.ROOT / "models" / "smart_vitals_model.joblib", good)
    assert monitor.load_model(good, info) is not None
    data = bytearray(good.read_bytes()); data[-1] ^= 1
    bad = tmp_path / "changed.joblib"; bad.write_bytes(bytes(data))
    with pytest.raises(RuntimeError, match="does not match its fingerprint"):
        monitor.load_model(bad, info)


def test_passwords_are_salted_and_slow():
    a, b = hash_password("Password1"), hash_password("Password1")
    assert a != b                                              # a salt per person: shared passwords do not show
    assert ROUNDS >= 600_000 and a.split("$")[1] == str(ROUNDS)    # OWASP minimum for PBKDF2-HMAC-SHA256
    assert check_password("Password1", a) and not check_password("password1", a)


def test_safety_net_when_blood_pressure_is_missing(api):
    """Trust scorecard (experiments/trust_scorecard.py): with no blood pressure the model catches 2% of Critical
    hours. The NEWS2 safety net on the vitals still there alerts instead (here 2 + 2 + 2 = 6 points)."""
    from tests.test_api import send
    no_bp = dict(heart_rate=118, spo2=93, temperature=39.2)
    result = send(api, reading("P011", 0, **no_bp))[0]
    assert result["status"] in ("Warning", "Critical") and result["alert_id"]
    reason = main.con.execute("SELECT reason FROM alerts").fetchone()[0]
    assert "Safety net" in reason or result["status"] == "Critical"


def test_no_safety_net_alert_when_every_sensor_works(api):
    from tests.test_api import send
    calm = dict(heart_rate=72, spo2=97, systolic_bp=122, diastolic_bp=78, temperature=36.8)
    assert send(api, reading("P011", 0, **calm))[0]["alert_id"] is None
    assert send(api, reading("P011", 1, heart_rate=75, spo2=96, temperature=36.9))[0]["alert_id"] is None   # BP missing, calm
