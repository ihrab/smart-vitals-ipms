"""Carbon per patient-day: Software Carbon Intensity (SCI, Green Software Foundation; ISO/IEC 21031:2024).

    SCI = (E x I + M) / R     E energy used (kWh), I grid carbon intensity (g CO2e/kWh), M embodied carbon of
                              the hardware (share of it), R the functional unit: one patient monitored for one day

MEASURED here: how long the API takes to process one reading end to end (contract check, storage, features,
model or kit score, alert logic) and how long the model alone takes; how many radio messages the phone sends
per patient-day with and without the edge rules (edge/gateway.py, same simulator as the live system).
ILLUSTRATIVE (stated, not measured): server watts, phone radio energy per message, embodied carbon, patients per
server. Boundary: the API server and the phones' radio for Smart Vitals; not the wearables themselves, the
clinicians' PCs or the network in between.

    python experiments/carbon.py   -> docs/results/carbon.md
"""
import os
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("SMART_VITALS_DB", str(Path(tempfile.mkdtemp()) / "carbon.db"))

from app import db, monitor  # noqa: E402
from app.seed import seed  # noqa: E402
from edge.gateway import PhoneGateway  # noqa: E402
from simulator.run import build_patients, history  # noqa: E402
from src.features import feature_row  # noqa: E402

I_GRID = 126              # g CO2e per kWh: GB electricity, 2025 average (NESO; Carbon Brief, 2026)
SERVER_W = 30             # ILLUSTRATIVE: a small cloud server's share, average watts
PATIENTS_PER_SERVER = 1000   # ILLUSTRATIVE: one such server for MedLink's 1,000 monitored patients
EMBODIED_KG = 1000        # ILLUSTRATIVE: making the server, kg CO2e, spread over 4 years
RADIO_WH = 0.01           # ILLUSTRATIVE: phone energy to wake the radio and send one small message, Wh
START = datetime(2026, 11, 20, 0, 0, tzinfo=timezone.utc)


def time_processing(con, n_minutes=240):
    """Seconds per reading for the whole API path, and for the model alone (4 hours of 13 patients)."""
    people = build_patients(START, n_minutes / 60, seed=7)
    readings = []
    gateways = {p.pid: PhoneGateway(lambda batch: readings.extend(batch) or True, batch_every=1) for p in people}
    history(people, gateways, START, n_minutes)
    t = time.perf_counter()
    for r in readings:
        monitor.ingest(con, r)
    con.commit()
    per_reading = (time.perf_counter() - t) / len(readings)
    rows = monitor.history(con, "P011", START + timedelta(minutes=n_minutes), hours=4)
    feats = feature_row(rows)
    t = time.perf_counter()
    for _ in range(1000):
        monitor.MODEL.predict_proba(feats)
    per_model = (time.perf_counter() - t) / 1000
    return per_reading, per_model, len(readings)


def messages_per_patient_day():
    """Radio messages one community patient's phone sends in a day: every reading at once vs the edge rules."""
    people = [p for p in build_patients(START, 24, seed=7) if p.watch][:1]
    counts = {}
    for name, batch in [("send every reading at once (cloud only)", 1), ("edge rules: batch of 5, urgent at once", 5)]:
        sent = []
        gw = {people[0].pid: PhoneGateway(lambda b: sent.append(len(b)) or True, batch_every=batch)}
        people = [p for p in build_patients(START, 24, seed=7) if p.watch][:1]
        history(people, gw, START, 24 * 60)
        counts[name] = len(sent)
    return counts


def main():
    con = db.connect()
    seed(con, "carbon-experiment-only")
    per_reading, per_model, n = time_processing(con)
    msgs = messages_per_patient_day()
    readings_per_day = 1440
    rows = []
    for name, m in msgs.items():
        e_cpu = per_reading * readings_per_day * SERVER_W / 3600 / 1000          # kWh: processing this patient's readings
        e_idle = SERVER_W * 24 / 1000 / PATIENTS_PER_SERVER                         # kWh: their share of an always-on server
        e_radio = m * RADIO_WH / 1000                                               # kWh: the phone's radio
        embodied = EMBODIED_KG * 1000 / (4 * 365) / PATIENTS_PER_SERVER            # g: their share of making the server
        parts = {"processing (incl. model)": e_cpu * I_GRID, "server always on": e_idle * I_GRID,
                 "phone radio": e_radio * I_GRID, "server embodied": embodied}
        rows.append((name, m, parts))
    model_share = per_model / per_reading

    lines = ["# Carbon per patient-day (SCI)", "",
             "Produced by `experiments/carbon.py`. SCI = (E x I + M) / R, R = one patient monitored for one day. "
             f"**Measured:** the API processes one reading end to end in **{per_reading * 1000:.2f} ms** "
             f"({n:,} readings timed), of which the model is **{per_model * 1000:.2f} ms** ({model_share:.0%}); "
             "radio messages per patient-day from the phone simulation. **Illustrative (stated assumptions):** "
             f"server {SERVER_W} W shared by {PATIENTS_PER_SERVER:,} patients, phone radio {RADIO_WH} Wh per message, "
             f"embodied {EMBODIED_KG} kg CO2e over 4 years. Grid: {I_GRID} g CO2e/kWh (GB 2025 average). "
             "Boundary: API server and phone radio; not the wearables, clinicians' PCs or the network.", "",
             "| Phone design | Messages per patient-day | Processing | Server always on | Phone radio | Server embodied | **SCI, g CO2e per patient-day** |",
             "|---|---|---|---|---|---|---|"]
    for name, m, parts in rows:
        lines.append(f"| {name} | {m:,} | " + " | ".join(f"{v:.3f}" for v in parts.values()) + f" | **{sum(parts.values()):.2f}** |")
    best = rows[1][2]
    lines += ["", "**Reading it.** The model is the smallest part: processing a whole day's readings, model included, "
              f"is {best['processing (incl. model)']:.4f} g, while an always-on server share is {best['server always on']:.2f} g "
              f"and making the server {best['server embodied']:.2f} g. The edge rules cut the phone's radio messages "
              f"from {rows[0][1]:,} to {rows[1][1]:,} a day: under these assumptions the radio is the largest share, so the edge "
              f"rules cut the whole SCI by {1 - sum(rows[1][2].values()) / sum(rows[0][2].values()):.0%} and save phone battery. "
              "So the greener moves are "
              "the ones that cost no safety: share servers across many patients, keep hardware longer, switch off idle "
              "services, send less from the phone (done), and poll the portal only while it is open (done). Swapping "
              "the model for a smaller, less accurate one would save almost nothing and miss more emergencies.", ""]
    (ROOT / "docs" / "results" / "carbon.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
