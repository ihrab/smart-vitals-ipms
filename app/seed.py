"""Create the demo clinicians and patients (all invented: no real people, and no names at all).

    python -m app.seed            # password from the SEED_PASSWORD environment variable (.env)

Most MedLink patients live their normal lives - at home, at work, out and about - wearing only a
smartwatch or a fitness band. A few are on a hospital ward with a bedside monitor.
  * Community clinicians 1 and 2: 5 community patients each (watch or band)
  * Ward clinician 1: 3 hospital ward patients (bedside monitor)
Patients are labelled Patient A to Patient M (with their pseudonymous ID, P001 to P013): no names (R7).
Every clinician has a mix of Low, Medium and High risk (R1) and sees only their own patients (R5).
"""
import os

from app import db
from app.security import hash_password
from src.devices import addons_for, kit
from src.risk import risk_group

# (username, shown as, earlier username: renamed in place so their patients, alerts and history stay with them)
CLINICIANS = [("community1", "Community clinician 1", "dr.khan"), ("community2", "Community clinician 2", "dr.patel"),
              ("ward1", "Ward clinician 1", "dr.ahmed")]


def label(pid):
    """P001 -> 'Patient A' ... P013 -> 'Patient M': a label to talk about, not a name (data minimisation, R7)."""
    return "Patient " + chr(ord("A") + int(pid[1:]) - 1)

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
    for username, name, earlier in CLINICIANS:
        con.execute("UPDATE clinicians SET username = ?, display_name = ? WHERE username = ?", (username, name, earlier))
        con.execute("UPDATE clinicians SET display_name = ? WHERE username = ?", (name, username))
        con.execute("INSERT OR IGNORE INTO clinicians (username, display_name, password_hash) VALUES (?, ?, ?)",
                    (username, name, hash_password(password)))
        ids.append(con.execute("SELECT id FROM clinicians WHERE username = ?", (username,)).fetchone()["id"])
    for pid, who, conditions, admitted, age, device, _ in PATIENTS:
        con.execute("INSERT OR IGNORE INTO patients (id, clinician_id, risk_group, conditions, diabetic, age_band, device) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (pid, ids[who], risk_group(conditions, admitted), ", ".join(conditions) or "none",
                     int("diabetes" in conditions), age, device))
        addons = addons_for(conditions, device)
        con.execute("UPDATE patients SET name = ?, addons = ? WHERE id = ?", (label(pid), ",".join(addons), pid))
        limits = starting_limits(conditions, device, addons)
        if limits:
            con.execute(f"INSERT OR IGNORE INTO thresholds (patient_id, {', '.join(limits)}, updated_by, updated_at) "
                        f"VALUES (?, {', '.join('?' * len(limits))}, ?, datetime('now'))", (pid, *limits.values(), ids[who]))
    con.commit()


def starting_limits(conditions, device="hospital monitor", addons=()):
    """Limits the clinician sets when a patient is enrolled (they can change them later, R10).
    COPD: SpO2 target 88% (NEWS2 Scale 2). Diabetes: alert below 70 mg/dL (ADA level 1
    hypoglycaemia), only where glucose is actually measured (a bedside monitor or a glucose sensor)."""
    limits = {}
    if "diabetes" in conditions and kit(device, addons)["glucose"]:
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
