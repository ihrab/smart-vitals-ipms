"""SQLite storage for Smart Vitals (R5, R6).

One file, no server to run: right for a prototype (ADR 3). Every reading and alert is kept per
patient with the time it was measured AND the time it arrived, so late readings stay in order.
"""
import os
import sqlite3
from pathlib import Path

import src.settings  # noqa: F401  (reads .env)

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = Path(os.environ.get("SMART_VITALS_DB", "data/smart_vitals.db"))
DB_PATH = DB_PATH if DB_PATH.is_absolute() else ROOT / DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS clinicians (
    id            INTEGER PRIMARY KEY,
    username      TEXT UNIQUE NOT NULL,
    display_name  TEXT NOT NULL,
    password_hash TEXT NOT NULL,           -- PBKDF2-SHA256, never the password itself
    role          TEXT NOT NULL DEFAULT 'clinician'
);
CREATE TABLE IF NOT EXISTS sessions (
    token        TEXT PRIMARY KEY,
    clinician_id INTEGER NOT NULL REFERENCES clinicians(id),
    expires_at   TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS patients (
    id           TEXT PRIMARY KEY,         -- pseudonymous ID, e.g. P001: no addresses or dates of birth (R7)
    name         TEXT,                     -- a label, not a name: 'Patient A' (R7)
    clinician_id INTEGER NOT NULL REFERENCES clinicians(id),
    risk_group   TEXT NOT NULL CHECK (risk_group IN ('Low', 'Medium', 'High')),   -- R1
    conditions   TEXT NOT NULL,
    diabetic     INTEGER NOT NULL,
    age_band     TEXT NOT NULL,
    device       TEXT NOT NULL DEFAULT 'smartwatch',  -- smartwatch / fitness band / hospital monitor
    addons       TEXT NOT NULL DEFAULT ''             -- e.g. 'bp bracelet,glucose sensor' (src/devices.py)
);
CREATE TABLE IF NOT EXISTS readings (
    id           INTEGER PRIMARY KEY,
    message_id   TEXT UNIQUE NOT NULL,     -- the same message twice is stored once (T10)
    patient_id   TEXT NOT NULL REFERENCES patients(id),
    measured_at  TEXT NOT NULL,
    received_at  TEXT NOT NULL,
    heart_rate REAL, spo2 REAL, systolic_bp REAL, diastolic_bp REAL, temperature REAL, glucose REAL,
    resp_rate REAL, skin_temp_change REAL, irregular_rhythm INTEGER,   -- modern wearable kit
    buffered     INTEGER NOT NULL DEFAULT 0,  -- the phone kept it (no signal) and sent it later (R9)
    activity     TEXT,
    status       TEXT,                     -- Normal / Warning / Critical / Unknown
    p_critical   REAL,
    score        INTEGER,                  -- NEWS2 points of the values in this reading (watch alerts)
    sensor_error TEXT                      -- which vitals were impossible and set aside (T9)
);
CREATE INDEX IF NOT EXISTS readings_by_patient ON readings (patient_id, measured_at);
CREATE TABLE IF NOT EXISTS alerts (
    id              INTEGER PRIMARY KEY,
    patient_id      TEXT NOT NULL REFERENCES patients(id),
    clinician_id    INTEGER NOT NULL REFERENCES clinicians(id),
    reading_id      INTEGER REFERENCES readings(id),
    measured_at     TEXT NOT NULL,
    created_at      TEXT NOT NULL,
    vitals          TEXT NOT NULL,         -- JSON: the vitals that were recorded (R4)
    reason          TEXT NOT NULL,         -- why it fired (explain each alert)
    source          TEXT NOT NULL,         -- model / clinician threshold / phone (edge)
    status          TEXT NOT NULL DEFAULT 'open',
    readings_in_episode INTEGER NOT NULL DEFAULT 1,
    acknowledged_by INTEGER REFERENCES clinicians(id),
    acknowledged_at TEXT,
    location        TEXT,                  -- only ever stored with a Critical alert (R7)
    last_reading_at TEXT                   -- the episode's latest worrying reading (episode = alert + its readings)
);
CREATE TABLE IF NOT EXISTS thresholds (
    patient_id  TEXT PRIMARY KEY REFERENCES patients(id),   -- R10: per patient
    hr_low REAL, hr_high REAL, spo2_low REAL, sbp_low REAL, sbp_high REAL,
    temp_high REAL, glucose_low REAL, glucose_high REAL,
    updated_by  INTEGER REFERENCES clinicians(id),
    updated_at  TEXT
);
CREATE TABLE IF NOT EXISTS audit (
    id           INTEGER PRIMARY KEY,
    at           TEXT NOT NULL,
    clinician_id INTEGER,
    action       TEXT NOT NULL,
    patient_id   TEXT,
    detail       TEXT
);
CREATE TABLE IF NOT EXISTS demo (            -- the presentation's demo switch (one row; only used with DEMO_CONTROLS=1)
    id         INTEGER PRIMARY KEY CHECK (id = 1),
    active     INTEGER NOT NULL DEFAULT 0,
    since      TEXT,
    patients   TEXT,                         -- JSON: [[patient_id, episode kind], ...] for the simulator to play out
    changed_by INTEGER
);
"""


def connect(path=None):
    path = Path(path or DB_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    con.execute("PRAGMA journal_mode = WAL")       # readers (dashboard) do not block the writer (API)
    con.execute("PRAGMA synchronous = NORMAL")     # safe with WAL, far fewer slow disk flushes
    con.executescript(SCHEMA)
    for table, column, kind in [("patients", "device", "TEXT NOT NULL DEFAULT 'smartwatch'"), ("readings", "score", "INTEGER"),
                                ("patients", "name", "TEXT"), ("patients", "addons", "TEXT NOT NULL DEFAULT ''"),
                                ("readings", "resp_rate", "REAL"), ("readings", "skin_temp_change", "REAL"),
                                ("readings", "irregular_rhythm", "INTEGER"), ("alerts", "last_reading_at", "TEXT"),
                                ("readings", "buffered", "INTEGER NOT NULL DEFAULT 0")]:
        if column not in [r["name"] for r in con.execute(f"PRAGMA table_info({table})")]:
            con.execute(f"ALTER TABLE {table} ADD COLUMN {column} {kind}")     # databases made before this column
    return con
