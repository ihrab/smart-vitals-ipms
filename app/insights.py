"""What the doctor's portal shows, worked out here (tested) rather than in the browser.

  * state        one word per patient: Alert / Keep an eye / No oxygen data / No signal / Stable
  * changes      each vital compared with the patient's OWN usual (median of the previous day), in plain words:
                 "Breathing 24/min (usual 16)". Explanation only: it never raises or silences an alert.
  * story        one patient's day: readings, what they were doing, alerts, signal gaps, rhythm episodes,
                 limit changes, and why the latest score is what it is
"""
from datetime import timedelta

import pandas as pd

from app import monitor
from src.devices import DEVICES, LABELS, WEARABLES, kit, parse_addons
from src.news2 import score_table

MEASURES = ["heart_rate", "spo2", "resp_rate", "systolic_bp", "diastolic_bp", "temperature", "glucose",
            "skin_temp_change", "irregular_rhythm"]
NAMES = {"heart_rate": "Heart rate", "spo2": "Oxygen", "resp_rate": "Breathing", "systolic_bp": "Blood pressure",
         "temperature": "Temperature", "glucose": "Glucose", "skin_temp_change": "Skin temperature"}
UNITS = {"heart_rate": "bpm", "spo2": "%", "resp_rate": "/min", "systolic_bp": "mmHg", "temperature": "°C",
         "glucose": "mg/dL", "skin_temp_change": "°C"}
# How long a value counts as "now" (a watch sends SpO2 every 10-30 min, a bracelet BP every 2 h)
FRESH = {"heart_rate": 15, "spo2": 45, "resp_rate": 45, "systolic_bp": 240, "diastolic_bp": 240, "temperature": 120,
         "glucose": 30, "skin_temp_change": 120, "irregular_rhythm": 45}
# A change from the patient's usual worth mentioning
NOTABLE = {"heart_rate": 15, "spo2": 3, "resp_rate": 5, "systolic_bp": 20, "glucose": 60, "skin_temp_change": 0.5}
NO_SIGNAL = timedelta(minutes=12)          # longer than two of the phone's 5-minute batches
BASELINE = (timedelta(hours=26), timedelta(hours=2))   # the usual: from 26 h to 2 h ago


def readings_frame(rows):
    data = pd.DataFrame([dict(r) for r in rows])
    if data.empty:
        return pd.DataFrame(columns=["patient_id", "measured_at", "time", "status", "score", "activity"] + MEASURES)
    data["time"] = pd.to_datetime(data.measured_at, utc=True, format="ISO8601")
    return data.sort_values("time")


def latest_values(data, now):
    """Newest fresh value of each measurement, with when it was measured."""
    out = {}
    for m in MEASURES:
        known = data[data[m].notna()] if m in data else data.iloc[0:0]
        if len(known):
            row = known.iloc[-1]
            if now - row.time <= timedelta(minutes=FRESH[m]):
                out[m] = {"value": float(row[m]) if m != "irregular_rhythm" else bool(row[m]),
                          "at": row.measured_at}
    return out


MIN_FOR_USUAL = {"systolic_bp": 4, "skin_temp_change": 8}      # sparse: a bracelet measures ~10 times a day


def usual(data, now):
    """The patient's own usual for each measurement: median from 26 h to 2 h ago (12+ values, fewer if sparse)."""
    past = data[(data.time >= now - BASELINE[0]) & (data.time <= now - BASELINE[1])]
    return {m: float(past[m].median()) for m in NOTABLE
            if m in past and past[m].notna().sum() >= MIN_FOR_USUAL.get(m, 12)}


def fmt(m, v):
    if m == "skin_temp_change":
        return f"{v:+.1f}"
    return f"{v:.0f}"


def changes(latest, base):
    """Plain-language differences from the patient's usual, biggest first."""
    found = []
    for m, step in NOTABLE.items():
        if m in latest and m in base and abs(latest[m]["value"] - base[m]) >= step:
            now_v, was = latest[m]["value"], base[m]
            word = "up" if now_v > was else "down"
            if m == "skin_temp_change":
                text = f"Skin temperature {fmt(m, now_v)} °C from usual"
            else:
                gap = "" if UNITS[m] in ("%", "/min") else " "
                text = f"{NAMES[m]} {fmt(m, now_v)}{gap}{UNITS[m]} ({word} from usual {fmt(m, was)})"
            found.append((abs(now_v - was) / step, {"measure": m, "text": text}))
    return [f for _, f in sorted(found, key=lambda x: -x[0])]


def state(patient, data, latest, open_alerts, now):
    """One word, and the reason, for the board."""
    last = data.time.max() if len(data) else None
    if open_alerts:
        return "Alert", open_alerts[0]["reason"]
    if last is None or now - last > NO_SIGNAL:
        return "No signal", "No readings for " + (minutes_text(now - last) if last is not None else "a while") + \
               ": the phone may be off or out of signal (readings are kept and sent later)"
    recent = data[(data.time >= now - timedelta(minutes=15)) & (data.activity != "exercise")]
    if recent.status.isin(["Warning", "Critical"]).any():      # a fast heart while exercising is expected
        return "Keep an eye", "Early-warning score raised in the last 15 minutes"
    if latest.get("irregular_rhythm", {}).get("value"):
        return "Keep an eye", "Irregular heart rhythm: review, not urgent on its own"
    every = kit(patient["device"], parse_addons(patient["addons"]))["spo2"]
    oxygen = data[data.spo2.notna()].time.max() if data.spo2.notna().any() else None
    if every and (oxygen is None or now - oxygen > timedelta(minutes=max(15, 3 * every))):
        return "No oxygen data", "Readings arrive without oxygen: the status cannot be trusted until it is measured"
    return "Stable", ""


def minutes_text(delta):
    minutes = int(delta.total_seconds() // 60)
    return f"{minutes} min" if minutes < 120 else f"{minutes // 60} h"


def spark(data, now, measure, hours=6, step="15min"):
    """15-minute averages over the last hours, None where there were no readings (a gap stays a gap)."""
    part = data[(data.time >= now - timedelta(hours=hours)) & data[measure].notna()]
    grid = pd.date_range(end=(now - pd.Timedelta(seconds=1)).floor(step), periods=hours * 4, freq=step, tz="UTC")
    if part.empty:
        return [None] * len(grid)
    means = part.set_index("time")[measure].resample(step).mean().reindex(grid)
    return [None if pd.isna(v) else round(float(v), 1) for v in means]


def kit_text(patient):
    return [LABELS[patient["device"]]] + [LABELS[a] for a in parse_addons(patient["addons"])]


def score_breakdown(patient, latest, limits):
    """Why the latest score is what it is: NEWS2 points of each scored vital (the same rule as the alerts)."""
    watch = patient["device"] in WEARABLES
    scored = ["heart_rate", "spo2"] + (["systolic_bp"] if not watch or "bp bracelet" in parse_addons(patient["addons"]) else [])
    if not watch:
        scored += ["temperature", "glucose"]
    values = {m: latest[m]["value"] for m in scored if m in latest}
    if not values:
        return {"total": None, "parts": []}
    row = monitor.on_target(pd.DataFrame([values], dtype=float), limits)
    pts = score_table(row, vitals=list(values)).iloc[0]
    parts = [{"measure": m, "name": NAMES[m], "value": values[m], "points": int(pts[m])} for m in values]
    return {"total": int(pts["total"]), "parts": parts,
            "threshold": None if not watch else (5 if "systolic_bp" in values and "bp bracelet" in
                                                 parse_addons(patient["addons"]) else 4)}


def activity_segments(data):
    """Runs of the same activity (asleep, resting, at work, walking...), for the patient's timeline."""
    known = data[data.activity.notna()][["time", "activity"]]
    if known.empty:
        return []
    run = (known.activity != known.activity.shift()).cumsum()
    return [{"activity": g.activity.iloc[0], "start": g.time.iloc[0].isoformat(), "end": g.time.iloc[-1].isoformat()}
            for _, g in known.groupby(run)]


def events(patient, data, alerts, audit_rows):
    """What happened, newest first: alerts, acknowledgements, signal gaps, rhythm episodes, limit changes."""
    out = []
    for a in alerts:
        out.append({"at": a["created_at"], "kind": "alert", "text": a["reason"]})
        if a.get("acknowledged_at"):
            out.append({"at": a["acknowledged_at"], "kind": "ack", "text": "Alert acknowledged"})
    times = data.time
    gaps = times.diff()
    for i in gaps[gaps > NO_SIGNAL].index:
        start, end = times.shift().loc[i], times.loc[i]
        charging = patient["device"] == "smartwatch" and start.hour == 6 and start.minute >= 59 and end.hour == 7
        out.append({"at": start.isoformat(), "kind": "gap",
                    "text": ("Watch off charging" if charging else "No signal") + f" for {minutes_text(end - start)}"})
    if "buffered" in data and data.buffered.fillna(0).astype(bool).any():   # the phone kept them: no signal
        kept = data.buffered.fillna(0).astype(bool)
        run = (kept != kept.shift()).cumsum()
        for _, part in data[kept].groupby(run[kept]):
            first, last = part.time.iloc[0], part.time.iloc[-1]
            out.append({"at": first.isoformat(), "kind": "gap",
                        "text": f"No signal {first:%H:%M}-{last:%H:%M}: the phone kept {len(part)} readings and sent them "
                                "when the signal came back"})
    if "irregular_rhythm" in data and data.irregular_rhythm.notna().any():
        rhythm = data[data.irregular_rhythm.notna()]
        starts = rhythm[(rhythm.irregular_rhythm == 1) & (rhythm.irregular_rhythm.shift() != 1)]
        for _, r in starts.iterrows():
            out.append({"at": r.measured_at, "kind": "rhythm", "text": "Irregular heart rhythm detected"})
    for row in audit_rows:
        out.append({"at": row["at"], "kind": "limits", "text": "Alert limits changed: " + (row["detail"] or "")})
    return sorted(out, key=lambda e: e["at"], reverse=True)


def device_every(patient):
    every = kit(patient["device"], parse_addons(patient["addons"]))
    return {m: every.get(m) for m in DEVICES["hospital monitor"]}
