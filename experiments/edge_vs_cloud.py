"""Output 1, comparison 2: where should decisions happen? Cloud only, edge only, or split (ours).

The same 6-hour day for the demo patients is played through three designs. Two emergencies:
  * P003 (COPD): oxygen falls from minute 120, and P003 has NO SIGNAL from minute 125 to 155
    (e.g. on the Underground)
  * P006: a sepsis-like deterioration from minute 200, with signal
Every design uses the same cloud code (app/monitor.py) and model, on its own fresh database.

    python experiments/edge_vs_cloud.py      -> docs/results/edge_vs_cloud.md
"""
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402

from app import db, monitor  # noqa: E402
from app.seed import PATIENTS, seed  # noqa: E402
from edge.gateway import PhoneGateway  # noqa: E402
from simulator.wearable import Patient  # noqa: E402
from src.news2 import label  # noqa: E402

START = datetime(2026, 11, 20, 8, 0, tzinfo=timezone.utc)
MINUTES = 360
EMERGENCIES = {"P003": 120, "P006": 200}
OFFLINE = {"P003": (125, 155)}


def people():
    out = []
    for i, (pid, _, conditions, _, _, device, routine) in enumerate(PATIENTS):
        p = Patient(pid, conditions, seed=100 + i, device=device, routine=routine)
        if pid == "P003":
            p.episodes.append((START + timedelta(minutes=120), START + timedelta(minutes=240), "copd exacerbation"))
        if pid == "P006":
            p.episodes.append((START + timedelta(minutes=200), START + timedelta(minutes=320), "sepsis-like"))
        out.append(p)
    return out


def online(pid, minute):
    lo, hi = OFFLINE.get(pid, (-1, -1))
    return not (lo <= minute < hi)


def fresh_db():
    con = db.connect(Path(tempfile.mkdtemp()) / "exp.db")
    seed(con, "experiment-only")
    return con


def run(design):
    con = fresh_db()
    clock = {"minute": 0}
    log = {"messages": 0, "lost": 0, "raw_in_cloud": 0, "clinician": {}, "patient": {}, "alerts": []}

    def to_cloud(batch):
        log["messages"] += 1
        for r in batch:
            res = monitor.ingest(con, r)
            log["raw_in_cloud"] += 1
            if res.get("alert_id"):
                log["alerts"].append((r["patient_id"], clock["minute"]))
        return True

    gateways = {p.pid: PhoneGateway(to_cloud, location=lambda: "approx.") for p in people()} if design == "split" else {}
    pending = {p.pid: [] for p in people()}            # edge-only: alert messages waiting for signal
    team = people()
    for minute in range(MINUTES):
        clock["minute"] = minute
        when = START + timedelta(minutes=minute)
        for p in team:
            r = p.reading(when)
            if r is None:                               # a watch off charging sends nothing
                continue
            up = online(p.pid, minute)
            if design == "cloud":                       # every reading straight to the cloud; nothing kept
                if up:
                    to_cloud([r])
                else:
                    log["lost"] += 1
            elif design == "edge":                      # the phone decides alone; only alerts leave the phone
                status = label(pd.DataFrame([r]))[0]
                if status == "Critical" or (r.get("spo2") or 100) < 85:
                    log["patient"].setdefault(p.pid, minute)
                    if not pending[p.pid] and p.pid not in [a[0] for a in log["alerts"] if minute - a[1] < 30]:
                        pending[p.pid].append(minute)
                if minute % 15 == 0:
                    log["messages"] += 1 if up else 0   # a 15-minute summary
                if up and pending[p.pid]:
                    log["messages"] += 1
                    log["alerts"].append((p.pid, minute)); pending[p.pid].clear()
            else:                                       # split: our phone gateway + cloud model
                gw = gateways[p.pid]
                gw.set_online(up)
                gw.receive(r)
                if gw.local_alarms:
                    log["patient"].setdefault(p.pid, minute)
        con.commit()
    for gw in gateways.values():
        gw.flush()

    rows = {}
    for pid, start in EMERGENCIES.items():
        told = [m for who, m in log["alerts"] if who == pid and m >= start]
        rows[pid] = {"patient warned (min after start)": (log["patient"].get(pid) - start) if pid in log["patient"] else None,
                     "clinician alerted (min after start)": (told[0] - start) if told else None}
    false_alarms = sum(1 for who, m in log["alerts"] if who not in EMERGENCIES or m < EMERGENCIES[who])
    return {"design": design, **{f"{pid}: {k}": v for pid, d in rows.items() for k, v in d.items()},
            "alerts outside the emergencies": false_alarms, "readings lost": log["lost"],
            "radio messages from phones": log["messages"], "raw readings stored in cloud": log["raw_in_cloud"]}


def main():
    names = {"cloud": "Cloud only", "edge": "Edge only", "split": "Split (my design)"}
    table = pd.DataFrame([run(d) for d in names]).set_index("design").rename(index=names).T
    print(table.to_string())
    out = ROOT / "docs" / "results" / "edge_vs_cloud.md"
    out.write_text("# Edge vs cloud vs split (measured)\n\n"
                   f"Same 6-hour day, {len(PATIENTS)} patients ({len(PATIENTS) * MINUTES:,} readings). P003's COPD emergency starts at minute 120 and P003 "
                   "has no signal from minute 125 to 155; P006 deteriorates at minute 200 with signal. "
                   "Produced by `experiments/edge_vs_cloud.py`.\n\n" + table.to_markdown() + "\n")
    print("\nWritten", out.relative_to(ROOT))


if __name__ == "__main__":
    main()
