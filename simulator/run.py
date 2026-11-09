"""Run the IoT-style feed: 12 patients, each with a wearable kit and a phone gateway (R2, R9).

    python -m simulator.run                      # 6 hours of history, then live: 1 reading/min per patient
    python -m simulator.run --speed 10 --demo    # live 10x faster, with the scripted demo emergencies
    python -m simulator.run --hours 6 --no-live  # history only

History mode replays the last few hours quickly so the dashboard has trends. Live mode then sends one
reading per patient per tick. Every patient also loses signal once (e.g. on the Underground): the
phone buffers and sends the readings late, which tests R9 end to end.
"""
import argparse
import os
import random
import time
from datetime import datetime, timedelta, timezone

import requests

import src.settings  # noqa: F401  (reads .env)
from app.seed import PATIENTS
from edge.gateway import PhoneGateway
from simulator.wearable import Patient
from src.risk import risk_group

API = os.environ.get("API_URL", "http://127.0.0.1:8000")
KEY = os.environ.get("GATEWAY_KEY", "dev-gateway-key")
RISK_EPISODE_CHANCE = {"High": 0.6, "Medium": 0.3, "Low": 0.1}
KINDS = {"copd": "copd exacerbation", "diabetes": "hypoglycaemia", "arrhythmia": "fast arrhythmia"}


def make_sender(stats, retry_chance=0.02):
    def send(batch):
        try:
            for _ in range(2 if random.random() < retry_chance else 1):   # a lost acknowledgement: sent twice
                r = requests.post(f"{API}/ingest", json=batch, headers={"X-Device-Key": KEY}, timeout=30)
                r.raise_for_status()
                for result in r.json()["results"]:
                    stats[result.get("result")] = stats.get(result.get("result"), 0) + 1
                    if result.get("alert_id"):
                        stats["alerts"] = stats.get("alerts", 0) + 1
            return True
        except requests.RequestException as problem:
            print("  API not reachable, the phone keeps the readings:", problem)
            return False
    return send


def build_patients(start, hours, seed):
    """Patients with their routine; in history of 2 h or more, some deteriorate and everyone loses signal once."""
    rng = random.Random(seed)
    minutes = int(hours * 60)
    people = []
    for i, (pid, _, conditions, admitted, _) in enumerate(PATIENTS):
        p = Patient(pid, conditions, seed=seed + i)
        p.offline = p.offline_end = start - timedelta(days=1)          # no signal loss unless set below
        if minutes >= 120:
            if rng.random() < RISK_EPISODE_CHANCE[risk_group(conditions, admitted)]:
                kind = next((KINDS[c] for c in conditions if c in KINDS), "sepsis-like")
                begin = start + timedelta(minutes=rng.randint(30, minutes - 60))
                p.episodes.append((begin, begin + timedelta(minutes=rng.randint(30, 50)), kind))
            if pid == "P011":
                p.frozen = (start + timedelta(minutes=90), start + timedelta(minutes=115))
            p.offline = start + timedelta(minutes=rng.randint(20, minutes - 40))
            p.offline_end = p.offline + timedelta(minutes=rng.randint(15, 30))
        people.append(p)
    return people


def history(people, gateways, start, minutes):
    for m in range(minutes):
        when = start + timedelta(minutes=m)
        for p in people:
            gw = gateways[p.pid]
            gw.set_online(not (p.offline <= when < p.offline_end))
            gw.receive(p.reading(when))
    for gw in gateways.values():
        gw.set_online(True); gw.flush()


def live(people, gateways, speed, demo, ticks):
    sim = datetime.now(timezone.utc)
    if demo:
        by_id = {p.pid: p for p in people}
        by_id["P003"].episodes.append((sim + timedelta(minutes=1), sim + timedelta(hours=2), "copd exacerbation"))
        by_id["P008"].episodes.append((sim + timedelta(minutes=4), sim + timedelta(hours=2), "sepsis-like"))
        by_id["P006"].episodes.append((sim + timedelta(minutes=6), sim + timedelta(hours=2), "hypoglycaemia"))
    tick = 0
    while ticks is None or tick < ticks:
        tick += 1; sim += timedelta(minutes=1)
        real = datetime.now(timezone.utc).replace(microsecond=0)
        for p in people:
            gw = gateways[p.pid]
            if demo and p.pid == "P003":
                gw.set_online(not (8 <= tick < 14))         # P003 loses signal during the emergency
            r = p.reading(sim)
            r["measured_at"] = real.isoformat()
            r["message_id"] = f"{p.pid}-live-{real:%Y%m%d%H%M%S}"
            gw.receive(r)
            if gw.local_alarms and gw.local_alarms[-1][0] == r["measured_at"]:
                print(f"  PHONE ALARM {p.pid}: {gw.local_alarms[-1][1]}{'' if gw.online else '  (no signal: buffered)'}")
        print(f"live minute {tick}: {len(people)} readings")
        time.sleep(60 / speed)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hours", type=float, default=6, help="hours of history to replay first")
    ap.add_argument("--speed", type=float, default=1, help="live ticks per real minute")
    ap.add_argument("--demo", action="store_true", help="scripted live emergencies for the presentation")
    ap.add_argument("--no-live", action="store_true")
    ap.add_argument("--ticks", type=int, default=None, help="stop live mode after this many ticks")
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()

    random.seed(args.seed)
    stats = {}
    start = datetime.now(timezone.utc).replace(second=0, microsecond=0) - timedelta(hours=args.hours)
    people = build_patients(start, args.hours, args.seed)
    gateways = {p.pid: PhoneGateway(make_sender(stats), location=lambda: "51.5072,-0.1276 (approx.)") for p in people}

    print(f"Replaying {args.hours:g} h of history for {len(people)} patients ...")
    t = time.time()
    history(people, gateways, start, int(args.hours * 60))
    total = {k: sum(g.stats[k] for g in gateways.values()) for k in next(iter(gateways.values())).stats}
    print(f"Done in {time.time() - t:.0f}s. Phones: {total}. API: {stats}")
    if not args.no_live:
        print("Live monitoring (Ctrl+C to stop) ...")
        try:
            live(people, gateways, args.speed, args.demo, args.ticks)
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
