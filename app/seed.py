"""Create the demo clinicians and patients (all made up: no real people).

    python -m app.seed            # password from the SEED_PASSWORD environment variable (.env)

Most MedLink patients live their normal lives - at home, at work, out and about - wearing only a
smartwatch or a fitness band. A few are on a hospital ward with a bedside monitor.
  * Dr Khan and Dr Patel: 5 community patients each (watch or band)
  * Dr Ahmed: 3 hospital ward patients (bedside monitor)
Every clinician has a mix of Low, Medium and High risk (R1) and sees only their own patients (R5).
"""
import os

from app import db
from app.security import hash_password
from src.devices import DEVICES
from src.risk import risk_group

CLINICIANS = [("dr.khan", "Dr A. Khan"), ("dr.patel", "Dr S. Patel"), ("dr.ahmed", "Dr R. Ahmed")]

# Made-up names (no real people), so a clinician can say who they are calling. The demo patients
# log in to the patient view as p001, p002, ... with the same demo password.
NAMES = {"P001": "Daniel Okafor", "P002": "Aisha Rahman", "P003": "Margaret Hughes", "P004": "Tom Kowalski",
         "P005": "Priya Shah", "P006": "George Bennett", "P007": "Chloe Martin", "P008": "Kwame Mensah",
         "P009": "Eileen Murphy", "P010": "Jamie Li", "P011": "Arthur Wilson", "P012": "Fatima Begum",
         "P013": "Hamid Karimi"}

# patient ID, clinician, conditions, recent admission, age band, device, daily routine
PATIENTS = [
    ("P001", 0, ["hypertension"], False, "50-59", "fitness band", "worker"),                     # Low
    ("P002", 0, ["diabetes", "hypertension"], False, "40-49", "smartwatch", "worker"),           # Medium
    ("P003", 0, ["copd"], False, "70-79", "smartwatch", "retired"),                              # High
    ("P004", 0, [], False, "30-39", "fitness band", "worker"),                                   # Low
    ("P005", 0, ["arrhythmia"], False, "60-69", "smartwatch", "retired"),                        # Medium
    ("P006", 1, ["heart failure", "hypertension"], True, "70-79", "smartwatch", "retired"),      # High
    ("P007", 1, ["diabetes"], False, "30-39", "fitness band", "worker"),                         # Medium
    ("P008", 1, ["hypertension"], False, "50-59", "fitness band", "worker"),                     # Low
    ("P009", 1, ["copd", "hypertension"], False, "60-69", "smartwatch", "retired"),              # High
    ("P010", 1, [], False, "20-29", "smartwatch", "worker"),                                     # Low
    ("P011", 2, ["heart failure"], False, "80-89", "hospital monitor", "inpatient"),             # High
    ("P012", 2, ["copd", "diabetes"], False, "60-69", "hospital monitor", "inpatient"),          # High
    ("P013", 2, ["arrhythmia", "hypertension"], False, "70-79", "hospital monitor", "inpatient"),  # Medium
]


def seed(con, password):
    ids = []
    for username, name in CLINICIANS:
        con.execute("INSERT OR IGNORE INTO clinicians (username, display_name, password_hash) VALUES (?, ?, ?)",
                    (username, name, hash_password(password)))
        ids.append(con.execute("SELECT id FROM clinicians WHERE username = ?", (username,)).fetchone()["id"])
    for pid, who, conditions, admitted, age, device, _ in PATIENTS:
        con.execute("INSERT OR IGNORE INTO patients (id, clinician_id, risk_group, conditions, diabetic, age_band, device) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (pid, ids[who], risk_group(conditions, admitted), ", ".join(conditions) or "none",
                     int("diabetes" in conditions), age, device))
        con.execute("UPDATE patients SET name = ? WHERE id = ? AND name IS NULL", (NAMES[pid], pid))
        con.execute("INSERT OR IGNORE INTO patient_accounts (username, patient_id, password_hash) VALUES (?, ?, ?)",
                    (pid.lower(), pid, hash_password(password)))
        limits = starting_limits(conditions, device)
        if limits:
            con.execute(f"INSERT OR IGNORE INTO thresholds (patient_id, {', '.join(limits)}, updated_by, updated_at) "
                        f"VALUES (?, {', '.join('?' * len(limits))}, ?, datetime('now'))", (pid, *limits.values(), ids[who]))
    con.commit()


def starting_limits(conditions, device="hospital monitor"):
    """Limits the clinician sets when a patient is enrolled (they can change them later, R10).
    COPD: SpO2 target 88% (NEWS2 Scale 2). Diabetes: alert below 70 mg/dL (ADA level 1
    hypoglycaemia), but only where glucose is actually measured (not by a watch or band)."""
    limits = {}
    if "diabetes" in conditions and DEVICES[device]["glucose"]:
        limits["glucose_low"] = 70
    if "copd" in conditions:
        limits["spo2_low"] = 88
    return limits


if __name__ == "__main__":
    password = os.environ.get("SEED_PASSWORD")
    if not password:
        raise SystemExit("Set SEED_PASSWORD first (see .env.example)")
    seed(db.connect(), password)
    print("Seeded", len(CLINICIANS), "clinicians and", len(PATIENTS), "patients (with patient log-ins) into", db.DB_PATH)
