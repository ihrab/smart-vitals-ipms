"""Run the IoT-style feed: 13 patients, each with a device and a phone or ward gateway (R2, R9).

    python -m simulator.run                      # 6 hours of history, then live: 1 reading/min per patient
    python -m simulator.run --speed 6 --demo     # live 6x faster; P003's emergency starts after 30 ticks
    python -m simulator.run --hours 6 --no-live  # history only

History mode replays the last few hours quickly so the dashboard has trends. It is a calm day: nobody
deteriorates, but every community patient loses signal once (e.g. on the Underground), so the phone buffers and
sends the readings late (R9), and the usual sensor problems still happen. Live mode then sends one
reading per patient per tick. With --demo, one scripted emergency shows the whole alert path.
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

API = os.environ.get("API_URL", "http://127.0.0.1:8000")
KEY = os.environ.get("GATEWAY_KEY", "dev-gateway-key")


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
    """Patients with their device and routine; in history of 2 h or more, community patients lose signal once."""
    rng = random.Random(seed)
    minutes = int(hours * 60)
    people = []
    for i, (pid, _, conditions, _, _, device, routine) in enumerate(PATIENTS):
        p = Patient(pid, conditions, seed=seed + i, device=device, routine=routine)
        p.offline = p.offline_end = start - timedelta(days=1)          # no signal loss unless set below
        if minutes >= 120 and p.watch:                                 # the ward network does not drop out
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
            r = p.reading(when)
            if r:                                                      # None: the watch is off charging
                gw.receive(r)
    for gw in gateways.values():
        gw.set_online(True); gw.flush()


def live(people, gateways, speed, demo, ticks):
    """With demo set to N: P003 (COPD) deteriorates from tick N and has no signal from tick N+8 to N+14."""
    sim = datetime.now(timezone.utc)
    if demo is not None:
        p003 = next(p for p in people if p.pid == "P003")
        p003.episodes.append((sim + timedelta(minutes=demo), sim + timedelta(minutes=demo + 120), "copd exacerbation"))
    tick = 0
    while ticks is None or tick < ticks:
        tick += 1; sim += timedelta(minutes=1)
        real = datetime.now(timezone.utc).replace(microsecond=0)
        for p in people:
            gw = gateways[p.pid]
            if demo is not None and p.pid == "P003":
                gw.set_online(not (demo + 8 <= tick < demo + 14))     # no signal during the emergency
            r = p.reading(sim)
            if r is None:
                continue
            r["measured_at"] = real.isoformat()
            r["message_id"] = f"{p.pid}-live-{real:%Y%m%d%H%M%S}"
            gw.receive(r)
            if gw.local_alarms and gw.local_alarms[-1][0] == r["measured_at"]:
                print(f"  PHONE ALARM {p.pid}: {gw.local_alarms[-1][1]}{'' if gw.online else '  (no signal: buffered)'}")
        print(f"live minute {tick}: readings from {len(people)} patients")
        time.sleep(60 / speed)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hours", type=float, default=6, help="hours of history to replay first")
    ap.add_argument("--speed", type=float, default=1, help="live ticks per real minute")
    ap.add_argument("--demo", type=int, nargs="?", const=30, default=None, metavar="TICKS",
                    help="scripted emergency for P003 after this many live ticks (default 30)")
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
