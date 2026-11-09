"""Create the demo clinicians and patients (all made up: no real people).

    python -m app.seed            # password from the SEED_PASSWORD environment variable (.env)

Two clinicians with six patients each, so access control can be shown (R5).
"""
import os

from app import db
from app.security import hash_password
from src.risk import risk_group

CLINICIANS = [("dr.khan", "Dr A. Khan"), ("dr.patel", "Dr S. Patel")]

# patient ID, clinician (0 or 1), conditions, recent admission, age band
PATIENTS = [
    ("P001", 0, ["hypertension"], False, "60-69"),
    ("P002", 0, ["diabetes", "hypertension"], False, "50-59"),
    ("P003", 0, ["copd"], False, "70-79"),
    ("P004", 0, ["arrhythmia"], False, "60-69"),
    ("P005", 0, ["heart failure", "hypertension"], True, "80-89"),
    ("P006", 0, ["diabetes"], False, "40-49"),
    ("P007", 1, ["hypertension"], False, "50-59"),
    ("P008", 1, ["diabetes", "arrhythmia", "hypertension"], False, "70-79"),
    ("P009", 1, ["hypertension", "arrhythmia"], False, "60-69"),
    ("P010", 1, ["copd", "hypertension"], False, "70-79"),
    ("P011", 1, [], False, "30-39"),
    ("P012", 1, ["diabetes"], False, "60-69"),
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
