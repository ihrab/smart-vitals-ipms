"""Run the IoT-style feed: 13 patients, each with a device and a phone or ward gateway (R2, R9).

    python -m simulator.run                      # the last 24 h of history, then live: 1 reading/min per patient
    python -m simulator.run --demo               # ... and P003's scripted emergency starts 2 minutes into live
    python -m simulator.run --hours 6 --no-live  # history only

In live mode it also follows the portal's Demo switch (when the API has DEMO_CONTROLS=1): switched on, two of
the clinician's patients deteriorate two minutes apart and their readings take the normal path to an alert;
switched off, they recover.

One clock: every reading describes the real minute it is stamped with, so "every minute" on the dashboard
really is every minute and a patient's day (asleep, at work, watch charging) matches the time of day.
Every reading's ID is the patient plus that minute (P003-202611171432), in history and live alike, so the
feed is safe to restart: a minute that is already stored is ignored by the API, never stored twice.

History mode replays the last day quickly so the dashboard has trends. It is a calm day: nobody
deteriorates, but every community patient loses signal once (e.g. on the Underground), so the phone buffers and
sends the readings late (R9), and the usual sensor problems still happen. Live mode then sends one
reading per patient per minute. With --demo, one scripted emergency shows the whole alert path in real
time: the illness develops faster than a real one, the clock does not.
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
from app.security import device_key
from simulator.wearable import Patient
from src.devices import addons_for

API = os.environ.get("API_URL", "http://127.0.0.1:8000")
KEY = os.environ.get("GATEWAY_KEY", "dev-gateway-key")


def make_sender(stats, patient_id, retry_chance=0.02):
    headers = {"X-Device-Id": patient_id, "X-Device-Key": device_key(KEY, patient_id)}   # this phone's own key

    def send(batch):
        try:
            for _ in range(2 if random.random() < retry_chance else 1):   # a lost acknowledgement: sent twice
                r = requests.post(f"{API}/ingest", json=batch, headers=headers, timeout=30)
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
        p = Patient(pid, conditions, seed=seed + i, device=device, routine=routine,
                    addons=tuple(addons_for(conditions, device)))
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


def this_minute():
    return datetime.now(timezone.utc).replace(second=0, microsecond=0)


def schedule_demo(people, start):
    """P003 (COPD) deteriorates from `start`, reaching full strength within 6 minutes, and loses signal
    from 7 to 10 minutes in: the phone alarms her and buffers, the clinician gets the readings when it returns."""
    p003 = next(p for p in people if p.pid == "P003")
    p003.episodes.append((start, start + timedelta(hours=2), "copd exacerbation", timedelta(minutes=6)))
    return start + timedelta(minutes=7), start + timedelta(minutes=10)


DEMO_GAP = timedelta(minutes=2)           # the second demo emergency starts this long after the first


def apply_demo(people, state, applied, now):
    """The portal's demo switch: when it is turned on, the chosen patients' bodies deteriorate (one after another);
    when it is turned off, they recover. Returns the switch moment now played out, so it is applied once."""
    key = state.get("since") if state.get("on") else None
    if key == applied:
        return applied
    for p in people:                                           # end whatever an earlier switch-on started
        p.episodes = [(s, min(e, now), *rest) if rest[-1:] == ["demo"] else (s, e, *rest)
                      for s, e, *rest in p.episodes]
    if key:
        start = datetime.fromisoformat(key).replace(second=0, microsecond=0) - timedelta(minutes=1)
        by_id = {p.pid: p for p in people}
        for i, (pid, kind) in enumerate(state.get("patients", [])):
            p = by_id.get(pid)
            if p is None:
                continue
            begin = start + i * DEMO_GAP
            p.episodes.append((begin, begin + timedelta(hours=1), kind, timedelta(minutes=1), "demo"))
            p.recheck_until = begin + timedelta(minutes=30)    # the watch re-checks oxygen every minute while unwell
        print(f"  DEMO on: {', '.join(f'{pid} ({kind})' for pid, kind in state.get('patients', []))}")
    else:
        print("  DEMO off: demo patients recover")
    return key


def demo_state():
    """Ask the API whether the demo switch is on: {} when the API has no demo controls (404),
    None when the API cannot be reached (then nothing changes: a dropped connection must not end a demo)."""
    try:
        r = requests.get(f"{API}/demo/state", timeout=5,
                         headers={"X-Device-Id": "P001", "X-Device-Key": device_key(KEY, "P001")})
        return r.json() if r.status_code == 200 else {}
    except (requests.RequestException, ValueError):
        return None


def live(people, gateways, demo, ticks):
    """One reading per patient per real minute, stamped with that minute (the same ID scheme as history)."""
    no_signal = schedule_demo(people, this_minute() + timedelta(minutes=demo)) if demo is not None else None
    tick, last, applied = 0, None, None
    while ticks is None or tick < ticks:
        now = this_minute()
        if now == last:                                        # wait for the next minute
            time.sleep(max(1.0, 60 - datetime.now(timezone.utc).second))
            continue
        last, tick = now, tick + 1
        state = demo_state()
        if state is not None:
            applied = apply_demo(people, state, applied, now)
        for p in people:
            gw = gateways[p.pid]
            if no_signal and p.pid == "P003":
                gw.set_online(not (no_signal[0] <= now < no_signal[1]))
            r = p.reading(now)
            if r is None:                                      # watch off charging
                continue
            gw.receive(r)
            if gw.local_alarms and gw.local_alarms[-1][0] == r["measured_at"]:
                print(f"  PHONE ALARM {p.pid}: {gw.local_alarms[-1][1]}{'' if gw.online else '  (no signal: buffered)'}")
        print(f"live {now:%H:%M}: readings from {len(people)} patients")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hours", type=float, default=24, help="hours of history to replay first")
    ap.add_argument("--demo", type=int, nargs="?", const=2, default=None, metavar="MINUTES",
                    help="scripted emergency for P003 this many minutes into live mode (default 2)")
    ap.add_argument("--no-live", action="store_true")
    ap.add_argument("--ticks", type=int, default=None, help="stop live mode after this many minutes")
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()

    random.seed(args.seed)
    stats = {}
    start = this_minute() - timedelta(hours=args.hours)
    people = build_patients(start, args.hours, args.seed)
    gateways = {p.pid: PhoneGateway(make_sender(stats, p.pid), location=lambda: "51.5072,-0.1276 (approx.)") for p in people}

    print(f"Replaying {args.hours:g} h of history for {len(people)} patients ...")
    t = time.time()
    history(people, gateways, start, int(args.hours * 60))
    total = {k: sum(g.stats[k] for g in gateways.values()) for k in next(iter(gateways.values())).stats}
    print(f"Done in {time.time() - t:.0f}s. Phones: {total}. API: {stats}")
    if not args.no_live:
        print("Live monitoring (Ctrl+C to stop) ...")
        try:
            live(people, gateways, args.demo, args.ticks)
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
