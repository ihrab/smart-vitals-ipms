"""Create the demo clinicians and patients (all made up: no real people).

    python -m app.seed            # password from the SEED_PASSWORD environment variable (.env)

Two clinicians with three patients each - one Low, one Medium and one High risk (R1) - so access
control can be shown (R5) without filling the screen.
"""
import os

from app import db
from app.security import hash_password
from src.risk import risk_group

CLINICIANS = [("dr.khan", "Dr A. Khan"), ("dr.patel", "Dr S. Patel")]

# patient ID, clinician (0 or 1), conditions, recent admission, age band
PATIENTS = [
    ("P001", 0, ["hypertension"], False, "60-69"),                      # Low
    ("P002", 0, ["diabetes", "hypertension"], False, "50-59"),          # Medium
    ("P003", 0, ["copd"], False, "70-79"),                              # High
    ("P004", 1, [], False, "30-39"),                                    # Low
    ("P005", 1, ["arrhythmia"], False, "60-69"),                        # Medium
    ("P006", 1, ["heart failure", "hypertension"], True, "80-89"),      # High
]


def seed(con, password):
    ids = []
    for username, name in CLINICIANS:
        con.execute("INSERT OR IGNORE INTO clinicians (username, display_name, password_hash) VALUES (?, ?, ?)",
                    (username, name, hash_password(password)))
        ids.append(con.execute("SELECT id FROM clinicians WHERE username = ?", (username,)).fetchone()["id"])
    for pid, who, conditions, admitted, age in PATIENTS:
        con.execute("INSERT OR IGNORE INTO patients VALUES (?, ?, ?, ?, ?, ?)",
                    (pid, ids[who], risk_group(conditions, admitted), ", ".join(conditions) or "none",
                     int("diabetes" in conditions), age))
        limits = starting_limits(conditions)
        if limits:
            con.execute(f"INSERT OR IGNORE INTO thresholds (patient_id, {', '.join(limits)}, updated_by, updated_at) "
                        f"VALUES (?, {', '.join('?' * len(limits))}, ?, datetime('now'))", (pid, *limits.values(), ids[who]))
    con.commit()


def starting_limits(conditions):
    """Limits the clinician sets when a patient is enrolled (they can change them later, R10).
    Diabetes: alert below 70 mg/dL (ADA level 1 hypoglycaemia). COPD: SpO2 target 88% (NEWS2 Scale 2)."""
    limits = {}
    if "diabetes" in conditions:
        limits["glucose_low"] = 70
    if "copd" in conditions:
        limits["spo2_low"] = 88
    return limits


if __name__ == "__main__":
    password = os.environ.get("SEED_PASSWORD")
    if not password:
        raise SystemExit("Set SEED_PASSWORD first (see .env.example)")
    seed(db.connect(), password)
    print("Seeded", len(CLINICIANS), "clinicians and", len(PATIENTS), "patients into", db.DB_PATH)
