"""Clinician dashboard (R5, R8, R10).   Run:  streamlit run dashboard/app.py

Everything comes from the API, using the clinician's own log-in token: the dashboard has no
database access of its own, so it can never show a patient the API would refuse (R5).

Pages:
  Patients      my patients on the left; the chosen patient's vitals, charts and limits on the right
  Alerts        every alert for my patients, newest first, with Acknowledge
  Accuracy      how well the early-warning check did on test patients, and on today's live readings
  Activity log  the audit trail of what I did (log-ins, views, limit changes)
"""
import html
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import src.settings  # noqa: E402,F401  (reads .env)
from src.devices import DEVICES, LABELS, WEARABLES  # noqa: E402
from src.features import FRESH_FOR  # noqa: E402
from src.news2 import BANDS, label, points  # noqa: E402

import altair as alt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import requests  # noqa: E402
import streamlit as st  # noqa: E402

API = os.environ.get("API_URL", "http://127.0.0.1:8000")
TZ = "Europe/London"
VITALS = {"heart_rate": ("Heart rate", "bpm"), "spo2": ("Oxygen (SpO2)", "%"), "systolic_bp": ("Blood pressure", "mmHg"),
          "temperature": ("Temperature", "°C"), "glucose": ("Glucose", "mg/dL")}
LIMITS = [("hr_low", "heart_rate", "Heart rate below"), ("hr_high", "heart_rate", "Heart rate above"),
          ("spo2_low", "spo2", "SpO2 below"), ("sbp_low", "systolic_bp", "Systolic BP below"),
          ("sbp_high", "systolic_bp", "Systolic BP above"), ("temp_high", "temperature", "Temperature above"),
          ("glucose_low", "glucose", "Glucose below"), ("glucose_high", "glucose", "Glucose above")]
STATE_COLOUR = {"Alert": "#c62828", "Check": "#b26a00", "Stable": "#2e7d32", "No signal": "#8a94a6",
                "No oxygen data": "#6a3fb5"}
STATE_DOT = {"Alert": "🔴", "Check": "🟡", "Stable": "🟢", "No signal": "⚪", "No oxygen data": "🟣"}
STATUS_COLOUR = {"Normal": "#2e7d32", "Warning": "#e08a00", "Critical": "#c62828"}
SOURCE = {"model": "Early-warning score", "watch score": "Watch early-warning score",
          "clinician threshold": "Patient's own limit", "phone (edge)": "Patient's phone"}
DEVICE_ICON = {"smartwatch": "⌚", "fitness band": "📿", "hospital monitor": "🏥"}
ACTIVITY_WORDS = {"sleeping": "asleep", "resting": "resting", "working": "at work", "walking": "walking or commuting",
                  "exercise": "exercising"}
ORDER = ["Normal", "Warning", "Critical"]
NO_SIGNAL = pd.Timedelta(minutes=5)       # nothing measured for this long: the phone is probably offline

st.set_page_config(page_title="Smart Vitals", page_icon="🩺", layout="wide")

st.markdown("""<style>
.block-container {padding-top: 1.2rem; max-width: 1400px}
[data-testid="stSidebarCollapsedControl"] {display: none}
.sv-brand {font-size: 1.6rem; font-weight: 750; color: #0b2545; line-height: 1.2}
.sv-sub {color: #6b7785; font-size: .88rem}
.sv-live {text-align: right; font-size: .85rem; color: #6b7785; line-height: 1.5}
.sv-dot {display: inline-block; width: 9px; height: 9px; border-radius: 50%; background: #2e7d32; margin-right: 6px;
         animation: sv-pulse 2s infinite}
.sv-dot.off {background: #8a94a6; animation: none}
@keyframes sv-pulse {0% {box-shadow: 0 0 0 0 rgba(46,125,50,.5)} 70% {box-shadow: 0 0 0 8px rgba(46,125,50,0)}
                     100% {box-shadow: 0 0 0 0 rgba(46,125,50,0)}}
.sv-label {font-size: .72rem; font-weight: 700; color: #6b7785; text-transform: uppercase; letter-spacing: .06em;
           margin: 4px 0 8px}
.sv-under {font-size: .75rem; color: #8a94a6; margin: -10px 0 10px 4px}
[class*="st-key-pick_"] button {padding: 10px 14px}
[class*="st-key-pick_"] button > div {justify-content: flex-start; width: 100%}
.sv-pid {font-size: 1.6rem; font-weight: 750; color: #0b2545; margin-right: 8px; vertical-align: middle}
.sv-pill {display: inline-block; padding: 2px 10px; border-radius: 999px; font-size: .75rem; font-weight: 650;
          margin-right: 6px; vertical-align: middle}
.sv-pill.High {background: #fde8e8; color: #9b1c1c} .sv-pill.Medium {background: #fff1dc; color: #8a4f06}
.sv-pill.Low {background: #e8f0fb; color: #0b4a8f}
.sv-cards {display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 12px; margin: 14px 0 6px}
.sv-card {background: #fff; border: 1px solid #e2e7ee; border-radius: 12px; padding: 12px 14px}
.sv-card-lab {font-size: .78rem; color: #6b7785}
.sv-card-val {font-size: 1.9rem; font-weight: 700; font-variant-numeric: tabular-nums; line-height: 1.25}
.sv-unit {font-size: .8rem; color: #8a94a6; font-weight: 500; margin-left: 4px}
.sv-card-foot {font-size: .72rem; color: #8a94a6}
.ok {color: #1f2933} .warn {color: #b26a00} .crit {color: #c62828} .muted {color: #b0b7c1}
.sv-alert {background: #fff5f5; border: 1px solid #f3c5c5; border-left: 5px solid #c62828; border-radius: 10px;
           padding: 10px 14px; margin: 10px 0 4px}
.sv-alert.done {background: #fff; border-color: #e2e7ee; border-left-color: #8a94a6}
.sv-alert-title {font-weight: 650; color: #1f2933}
.sv-alert-why {font-size: .9rem; color: #374151; margin-top: 2px}
.sv-alert-meta {font-size: .78rem; color: #6b7785; margin-top: 4px}
.sv-stat {background: #fff; border: 1px solid #e2e7ee; border-radius: 12px; padding: 16px 18px; height: 100%}
.sv-stat-big {font-size: 2.3rem; font-weight: 750; color: #0b2545; line-height: 1.1}
.sv-stat-row {display: flex; justify-content: space-between; font-size: .85rem; color: #4a5563;
              border-top: 1px solid #f0f2f5; padding-top: 5px; margin-top: 5px}
.sv-key {font-size: .8rem; color: #6b7785; margin: 2px 0 6px}
</style>""", unsafe_allow_html=True)


# ---------- helpers ----------
def call(method, path, **kwargs):
    headers = {"Authorization": "Bearer " + st.session_state.get("token", "")}
    r = requests.request(method, API + path, headers=headers, timeout=15, **kwargs)
    if r.status_code == 401:
        st.session_state.pop("token", None)
        st.rerun()
    r.raise_for_status()
    return r.json()


def readings(pid, hours):
    data = pd.DataFrame(call("GET", f"/patients/{pid}/readings", params={"hours": hours}))
    if not data.empty:
        data["time"] = pd.to_datetime(data.measured_at, utc=True)
    return data


def latest(data, vital):
    """Most recent known value of one vital sign, and when it was measured."""
    if data.empty or vital not in data:
        return None, None
    known = data.dropna(subset=[vital])
    return (None, None) if known.empty else (known[vital].iloc[-1], known.time.iloc[-1])


def normal_range(vital):
    """The band where NEWS2 gives 0 points (shaded on the charts)."""
    lower = -np.inf
    for upper, score in BANDS[vital]:
        if score == 0:
            return lower, upper
        lower = upper


def tone(vital, value):
    """Colour for a value: normal, amber (1-2 NEWS2 points) or red (3 points)."""
    if value is None or pd.isna(value):
        return "muted"
    score = int(points([value], vital).iloc[0])
    return "ok" if score == 0 else "warn" if score < 3 else "crit"


def ago(when):
    seconds = max((pd.Timestamp.now(tz="UTC") - pd.Timestamp(when)).total_seconds(), 0)
    if seconds < 90:
        return f"{seconds:.0f} s ago"
    if seconds < 5400:
        return f"{seconds / 60:.0f} min ago"
    return f"{seconds / 3600:.1f} h ago"


def local(when, fmt="%d %b %H:%M"):
    return pd.Timestamp(when).tz_convert(TZ).strftime(fmt)


def when_for_chart(when):
    """A time in the form Vega-Lite expects for a time-axis range."""
    t = pd.Timestamp(when).tz_convert("UTC")
    return alt.DateTime(year=t.year, month=t.month, date=t.day, hours=t.hour, minutes=t.minute,
                        seconds=t.second, utc=True)


def oxygen_overdue(p):
    """Readings still arrive but oxygen has not, for 3 of the device's oxygen intervals (at least 15 min).
    Silence is a signal: a status of Stable with no oxygen behind it would be a lie by omission (R9)."""
    every = DEVICES[p["device"]]["spo2"]
    if not every:
        return None
    allowed = pd.Timedelta(minutes=max(15, 3 * every))
    since = pd.Timestamp.now(tz="UTC") - (pd.Timestamp(p["last_spo2"]) if p.get("last_spo2") else pd.Timestamp(0, tz="UTC"))
    return since if since > allowed else None


def state(p):
    """One word for how the patient is: Alert, Check, Stable, No signal or No oxygen data."""
    if p["open_alerts"]:
        return "Alert"
    if not p["last_reading"] or pd.Timestamp.now(tz="UTC") - pd.Timestamp(p["last_reading"]) > NO_SIGNAL:
        return "No signal"
    if p["last_status"] in ("Warning", "Critical"):
        return "Check"
    return "No oxygen data" if oxygen_overdue(p) is not None else "Stable"


def conditions(p):
    if p["conditions"] == "none":
        return "No long-term condition"
    text = ", ".join(c.upper() if c == "copd" else c for c in p["conditions"].split(", "))
    return html.escape(text[:1].upper() + text[1:])


def state_pill(word):
    colour = STATE_COLOUR[word]
    return f'<span class="sv-pill" style="background:{colour}1a;color:{colour}">● {word}</span>'


# ---------- log in ----------
if "token" not in st.session_state:
    _, middle, _ = st.columns([1, 1.1, 1])
    with middle:
        st.markdown('<div style="height:9vh"></div><div class="sv-brand">🩺 Smart Vitals</div>'
                    '<div class="sv-sub" style="margin-bottom:18px">Remote patient monitoring · '
                    'MedLink Community Health Trust</div>', unsafe_allow_html=True)
        with st.form("login"):
            user = st.text_input("Username")
            password = st.text_input("Password", type="password")
            if st.form_submit_button("Log in", type="primary", use_container_width=True):
                r = requests.post(API + "/auth/login", json={"username": user, "password": password}, timeout=15)
                if r.ok:
                    st.session_state.update(token=r.json()["token"], name=r.json()["display_name"])
                    st.rerun()
                st.error("Wrong username or password.")
        st.caption("Prototype for CMS22301. Simulated patients only: not a medical device.")
    st.stop()


# ---------- header ----------
brand, live, out = st.columns([5, 3, 1], vertical_alignment="center")
brand.markdown('<div class="sv-brand">🩺 Smart Vitals</div>'
               '<div class="sv-sub">Remote patient monitoring · MedLink Community Health Trust</div>',
               unsafe_allow_html=True)


@st.fragment(run_every="10s")
def live_badge():
    times = [pd.Timestamp(p["last_reading"]) for p in call("GET", "/patients") if p["last_reading"]]
    if times and pd.Timestamp.now(tz="UTC") - max(times) < pd.Timedelta(minutes=2):
        line = f'<span class="sv-dot"></span><b>Live</b> · last reading {ago(max(times))}'
    else:
        line = '<span class="sv-dot off"></span><b>No live data</b>' + (f" · last {ago(max(times))}" if times else "")
    st.markdown(f'<div class="sv-live">{line}<br>{html.escape(st.session_state["name"])}</div>', unsafe_allow_html=True)


with live:
    live_badge()
if out.button("Log out", use_container_width=True):
    st.session_state.clear(); st.rerun()

tab_patients, tab_alerts, tab_accuracy, tab_log = st.tabs(["Patients", "Alerts", "Accuracy", "Activity log"])


# ---------- patients: list on the left, one patient on the right ----------
def measured(p):
    """The vital signs this patient's device actually measures (glucose only for diabetic patients)."""
    return [v for v in VITALS if DEVICES[p["device"]][v] and (v != "glucose" or p["diabetic"])]


def vital_cards(p, data):
    cards = []
    for vital, (name, unit) in VITALS.items():
        if vital not in measured(p):
            continue
        value, when = latest(data, vital)
        text = "–" if value is None else f"{value:.1f}" if vital == "temperature" else f"{value:.0f}"
        if vital == "systolic_bp" and value is not None:
            diastolic, _ = latest(data, "diastolic_bp")
            text += f"/{diastolic:.0f}" if diastolic is not None else ""
        every = DEVICES[p["device"]][vital]
        foot = (f"measured {ago(when)}" if when is not None else "no recent reading") + \
               (f" · every {every} min" if every > 1 else "")
        cards.append(f'<div class="sv-card"><div class="sv-card-lab">{name}</div>'
                     f'<div class="sv-card-val {tone(vital, value)}">{text}<span class="sv-unit">{unit}</span></div>'
                     f'<div class="sv-card-foot">{foot}</div></div>')
    return f'<div class="sv-cards">{"".join(cards)}</div>'


def vital_chart(data, vital, limits, x_scale, smooth, every):
    """Line = average over each `smooth` period (calmer to read); dots = the actual readings that need attention.
    A gap in the data stays a gap: the line is never joined across a time with no readings (R8, R9)."""
    part = data.dropna(subset=[vital])
    if part.empty:
        return None
    trend = part.set_index("time")[vital].resample(smooth).mean().dropna().reset_index()
    longest = max(3 * pd.Timedelta(smooth), pd.Timedelta(minutes=3 * every))
    trend["segment"] = (trend.time.diff() > longest).cumsum()
    own = [limits[key] for key, v, _ in LIMITS if v == vital and limits.get(key) is not None]
    values = part[vital].tolist() + own
    pad = (max(values) - min(values)) * 0.15 or 2
    domain = [min(values) - pad, max(values) + pad]
    y = alt.Scale(domain=domain, nice=False, clamp=True)
    x = alt.X("time:T", title=None, scale=x_scale, axis=alt.Axis(format="%H:%M", grid=False, labelColor="#8a94a6",
                                                                 tickColor="#e2e7ee", domainColor="#e2e7ee"))
    low, high = normal_range(vital)
    band_low, band_high = max(low, domain[0]), min(high, domain[1])
    layers = []
    if band_low < band_high:
        layers.append(alt.Chart(pd.DataFrame({"lo": [band_low], "hi": [band_high]})).mark_rect(
            color="#2e7d32", opacity=0.07).encode(y=alt.Y("lo:Q", scale=y), y2="hi:Q"))
    sparse = len(trend) < 30                         # e.g. blood pressure: a few cuff readings a day
    layers.append(alt.Chart(trend).mark_line(color="#0b5cad", strokeWidth=1.8, interpolate="monotone",
                                             point=alt.OverlayMarkDef(color="#0b5cad", size=30) if sparse else False).encode(
        x=x, y=alt.Y(f"{vital}:Q", title=None, scale=y,
                     axis=alt.Axis(labelColor="#8a94a6", gridColor="#f0f2f5", domain=False, ticks=False, tickCount=4)),
        detail="segment:N"))
    flagged = part[part.status.isin(["Warning", "Critical"])]
    if not flagged.empty:
        layers.append(alt.Chart(flagged).mark_circle(size=40, opacity=0.9).encode(
            x="time:T", y=alt.Y(f"{vital}:Q", scale=y),
            color=alt.Color("status:N", legend=None,
                            scale=alt.Scale(domain=list(STATUS_COLOUR), range=list(STATUS_COLOUR.values()))),
            tooltip=[alt.Tooltip("time:T", title="Measured", format="%H:%M:%S"),
                     alt.Tooltip(f"{vital}:Q", title=VITALS[vital][0]), alt.Tooltip("status:N", title="Status")]))
    if own:
        layers.append(alt.Chart(pd.DataFrame({"limit": own})).mark_rule(color="#c62828", strokeDash=[5, 4]).encode(
            y=alt.Y("limit:Q", scale=y), tooltip=alt.Tooltip("limit:Q", title="This patient's limit")))
    return alt.layer(*layers).properties(height=170).configure_view(strokeWidth=0)


def alert_banner(a):
    done = a["status"] != "open"
    title = ("Acknowledged" if done else "Escalated: not acknowledged for 10 minutes" if a["escalated"]
             else "Needs review")
    where = f" · location shared (emergency only): {html.escape(a['location'])}" if a.get("location") else ""
    return (f'<div class="sv-alert {"done" if done else ""}"><div class="sv-alert-title">{a["patient_id"]} · {title}</div>'
            f'<div class="sv-alert-why">{html.escape(a["reason"])}</div>'
            f'<div class="sv-alert-meta">Measured {local(a["measured_at"])} ({ago(a["measured_at"])}) · raised by '
            f'{SOURCE.get(a["source"], a["source"])} · {a["readings_in_episode"]} reading(s) in this episode{where}</div></div>')


def limits_form(pid):
    current = call("GET", f"/patients/{pid}/thresholds")
    st.caption("For this patient only (R10). Leave a box empty for no limit. A lower SpO2 limit also sets this "
               "patient's oxygen target (e.g. COPD). Every change is recorded in the activity log.")
    with st.form(f"limits_{pid}", border=False):
        cols = st.columns(4)
        values = {}
        for i, (key, vital, text) in enumerate(LIMITS):
            entry = cols[i % 4].text_input(f"{text} ({VITALS[vital][1]})",
                                           value="" if current.get(key) is None else f"{current[key]:g}")
            try:
                values[key] = float(entry) if entry.strip() else None
            except ValueError:
                values[key] = "not a number"
        reason = st.text_input("Reason for the change (required, saved in the activity log)",
                               placeholder="e.g. COPD: prescribed oxygen target 88 to 92%")
        if st.form_submit_button("Save limits", type="primary"):
            if "not a number" in values.values():
                st.error("Enter numbers only.")
            else:
                r = requests.put(API + f"/patients/{pid}/thresholds", json={**values, "reason": reason}, timeout=15,
                                 headers={"Authorization": "Bearer " + st.session_state.get("token", "")})
                if r.status_code == 422:
                    st.error("Not saved: " + "; ".join(r.json()["detail"]["problems"]))
                else:
                    r.raise_for_status()
                    st.success("Saved.")


def patient_detail(p):
    pid = p["id"]
    where = "in the community: home, work, out and about" if p["device"] in WEARABLES else "hospital ward"
    st.markdown(f'<span class="sv-pid">{pid}</span><span class="sv-pill {p["risk_group"]}">{p["risk_group"]} risk</span>'
                f'{state_pill(state(p))}<div class="sv-sub" style="margin-top:4px">{conditions(p)}'
                f' · age {p["age_band"]} · {DEVICE_ICON[p["device"]]} {LABELS[p["device"]]} · {where}</div>',
                unsafe_allow_html=True)
    for a in [a for a in call("GET", f"/patients/{pid}/alerts") if a["status"] == "open"]:
        st.markdown(alert_banner(a), unsafe_allow_html=True)
        if st.button("Acknowledge", key=f"ack_detail_{a['id']}", type="primary"):
            call("POST", f"/alerts/{a['id']}/acknowledge"); st.rerun(scope="fragment")
    overdue = oxygen_overdue(p)
    if overdue is not None and state(p) != "No signal":
        st.markdown(f'<div class="sv-alert"><div class="sv-alert-title">{pid} · No oxygen data for '
                    f'{overdue.total_seconds() / 60:.0f} min</div><div class="sv-alert-why">Readings are arriving, but '
                    f'without oxygen (expected every {DEVICES[p["device"]]["spo2"]} min). The status cannot be trusted '
                    'until oxygen is measured again: check the device or call the patient.</div></div>',
                    unsafe_allow_html=True)

    span = st.segmented_control("Time range", ["1 h", "6 h", "24 h"], default="6 h", key="range",
                                label_visibility="collapsed") or "6 h"
    hours = int(span.split()[0])
    data = readings(pid, hours)
    if data.empty:
        st.info("No readings in this period yet.")
        return
    st.markdown(vital_cards(p, data), unsafe_allow_html=True)
    now_doing = data.activity.dropna().iloc[-1] if data.activity.notna().any() else None
    missing = [VITALS[v][0].lower() for v in ("systolic_bp", "temperature") if v not in measured(p)]
    note = (f"Now {ACTIVITY_WORDS.get(now_doing, now_doing)}. " if now_doing else "") + \
           (f"A {p['device']} does not measure {' or '.join(missing)}, so alerts use heart rate and oxygen; "
            "oxygen is re-checked every minute when it looks low." if missing else "")
    if note:
        st.markdown(f'<div class="sv-key">{note}</div>', unsafe_allow_html=True)
    end = pd.Timestamp.now(tz="UTC")
    x_scale = alt.Scale(domain=[when_for_chart(end - pd.Timedelta(hours=hours)), when_for_chart(end)])
    st.markdown('<div class="sv-key">Shaded band = normal range · coloured dots = readings that need attention '
                '(hover for details) · dashed red line = this patient\'s own limit</div>', unsafe_allow_html=True)
    limits = call("GET", f"/patients/{pid}/thresholds")
    shown = measured(p)
    grid = st.columns(2)
    for i, vital in enumerate(shown):
        chart = vital_chart(data, vital, limits, x_scale, {1: "1min", 6: "5min", 24: "15min"}[hours],
                            DEVICES[p["device"]][vital])
        with grid[i % 2].container(border=True):
            st.markdown(f"**{VITALS[vital][0]}** <span class='sv-sub'>({VITALS[vital][1]})</span>", unsafe_allow_html=True)
            if chart is None:
                st.caption("No readings in this period.")
            else:
                st.altair_chart(chart, use_container_width=True)
    with st.expander("Alert limits for this patient"):
        limits_form(pid)


with tab_patients:
    @st.fragment(run_every="10s")
    def patients_page():
        mine = sorted(call("GET", "/patients"), key=lambda p: p["id"])
        if st.session_state.get("chosen") not in {p["id"] for p in mine}:
            st.session_state.chosen = mine[0]["id"]
        left, right = st.columns([1, 3.2], gap="large")
        with left:
            st.markdown('<div class="sv-label">My patients</div>', unsafe_allow_html=True)
            for p in mine:
                word = state(p)
                chosen = p["id"] == st.session_state.chosen
                if st.button(f"{STATE_DOT[word]}  {p['id']}  ·  {word}", key=f"pick_{p['id']}",
                             type="primary" if chosen else "secondary", use_container_width=True):
                    st.session_state.chosen = p["id"]; st.rerun(scope="fragment")
                st.markdown(f'<div class="sv-under">{DEVICE_ICON[p["device"]]} {LABELS[p["device"]]} · '
                            f'{p["risk_group"]} risk · {conditions(p)}</div>', unsafe_allow_html=True)
            st.caption("Only patients assigned to you are shown.")
        with right:
            patient_detail(next(p for p in mine if p["id"] == st.session_state.chosen))
    patients_page()


# ---------- alerts ----------
with tab_alerts:
    @st.fragment(run_every="10s")
    def alerts_page():
        which = st.segmented_control("Show", ["Open", "All"], default="Open", key="alerts_filter",
                                     label_visibility="collapsed") or "Open"
        alerts = call("GET", "/alerts", params={"status": "open" if which == "Open" else "all"})
        if not alerts:
            st.success("No open alerts. All your patients are being monitored." if which == "Open" else "No alerts yet.")
        for a in alerts:
            st.markdown(alert_banner(a), unsafe_allow_html=True)
            if a["status"] == "open" and st.button("Acknowledge", key=f"ack_{a['id']}", type="primary"):
                call("POST", f"/alerts/{a['id']}/acknowledge"); st.rerun(scope="fragment")
        st.caption("One alert per episode: further worrying readings within 30 minutes are added to the same alert.")
    alerts_page()


# ---------- accuracy ----------
def matrix_chart(matrix, columns=ORDER, x_title="What the system said"):
    """Confusion matrix: rows = the reference label, columns = what the system said."""
    rows = [{"truth": t, "said": s, "count": int(matrix[i][j]),
             "share": matrix[i][j] / max(sum(matrix[i]), 1)} for i, t in enumerate(ORDER) for j, s in enumerate(columns)]
    table = pd.DataFrame(rows)
    base = alt.Chart(table).encode(x=alt.X("said:N", sort=list(columns), title=x_title, axis=alt.Axis(labelAngle=0)),
                                   y=alt.Y("truth:N", sort=ORDER, title="Reference label"))
    cells = base.mark_rect(cornerRadius=4).encode(
        color=alt.Color("share:Q", scale=alt.Scale(range=["#f4f6f9", "#0b5cad"], domain=[0, 1]), legend=None),
        tooltip=[alt.Tooltip("truth:N", title="Reference"), alt.Tooltip("said:N", title="System"),
                 alt.Tooltip("count:Q", format=","), alt.Tooltip("share:Q", title="Share of row", format=".1%")])
    text = base.mark_text(fontSize=14, fontWeight=600).encode(
        text=alt.Text("count:Q", format=","), color=alt.condition("datum.share > 0.5", alt.value("white"), alt.value("#1f2933")))
    return (cells + text).properties(height=230).configure_view(strokeWidth=0)


def stat_card(name, big, what, rows):
    lines = "".join(f'<div class="sv-stat-row"><span>{k}</span><b>{v}</b></div>' for k, v in rows)
    return (f'<div class="sv-stat"><div class="sv-sub">{name}</div><div class="sv-stat-big">{big}</div>'
            f'<div class="sv-sub" style="margin-bottom:8px">{what}</div>{lines}</div>')


def reference_labels(data, limits):
    """The labelling rule used for the training data (NEWS2-based), on the same values the system saw:
    each vital carried forward while still fresh, and the patient's own SpO2 target respected."""
    ref = pd.DataFrame(index=data.index)
    for vital in BANDS:
        if vital not in data:
            continue
        seen = data.time.where(data[vital].notna()).ffill()
        ref[vital] = data[vital].ffill().where(data.time - seen <= FRESH_FOR[vital])
    if "spo2_low" in limits:
        ref.loc[ref.spo2 >= limits["spo2_low"], "spo2"] = 96.0
    return label(ref)


with tab_accuracy:
    results = json.loads((ROOT / "models" / "test_results.json").read_text())
    st.markdown('<div class="sv-sub">Tested on real, anonymous ICU records (PhysioNet Challenge 2019 and eICU) from '
                'patients the system never saw during training. The labels come from every vital sign, so the '
                'results show how much each kind of device can really tell about the patient.</div>',
                unsafe_allow_html=True)
    st.write("")
    device_view = st.segmented_control("Device", ["⌚ Smartwatch or fitness band", "🏥 Hospital bedside monitor"],
                                       default="⌚ Smartwatch or fitness band", key="acc_device",
                                       label_visibility="collapsed") or "⌚ Smartwatch or fitness band"

    if device_view.startswith("⌚"):
        watch = results["smartwatch"]
        st.markdown(f"#### Community patients: heart rate and oxygen only")
        for col, (name, r) in zip(st.columns(3), watch["tests"].items()):
            col.markdown(stat_card(name, f'{r["recall_critical"]:.0%}', "of Critical hours flagged",
                                   [("Flags that needed attention", f'{r["flagged_warning_or_critical"]:.0%}'),
                                    ("Hours flagged (alarm load)", f'{r["hours_flagged"]:.1%}'),
                                    ("Patients · hours", f'{r["patients"]:,} · {r["readings"]:,}')]),
                         unsafe_allow_html=True)
        st.write("")
        pick, explain = st.columns([3, 2], gap="large")
        with pick:
            which = st.selectbox("Confusion matrix for", list(watch["tests"]), key="watch_matrix")
            st.altair_chart(matrix_chart(watch["tests"][which]["confusion"], ["Not flagged", "Flagged"],
                                         f"Watch score of {watch['alert_score']} or more"), use_container_width=True)
        with explain:
            st.markdown("**What this shows**")
            st.markdown(f"A watch cannot measure blood pressure or temperature, so it cannot confirm *Critical*. "
                        f"The system flags **possible deterioration** when heart rate and oxygen together score "
                        f"{watch['alert_score']} or more NEWS2 points on two readings in a row, and asks the clinician "
                        "to confirm. It catches about two thirds of Critical hours, and almost every flag is a patient "
                        "who really needs attention. The rest show mainly in blood pressure or temperature.")
        with st.expander("Why a score and not a model for watch patients? (measured comparison)"):
            table = pd.DataFrame(watch["comparison"])
            table = table[table["test set"] == which].drop(columns="test set")
            st.dataframe(table, hide_index=True, use_container_width=True, column_config={
                "recall: Critical": st.column_config.NumberColumn("Critical caught", format="percent"),
                "precision: Critical": st.column_config.NumberColumn("Flags that were Critical", format="percent"),
                "flagged Warning or Critical": st.column_config.NumberColumn("Flags needing attention", format="percent"),
                "hours flagged": st.column_config.NumberColumn("Hours flagged", format="percent")})
            st.caption("The hospital model given watch values only catches nothing: it relies on blood pressure and "
                       "temperature. A model trained on watch values was no better than the simple score at the same "
                       "alarm load, so the simpler, explainable score is used. Source: experiments/watch_model.py.")
    else:
        st.markdown("#### Hospital patients: every vital sign")
        for col, (name, r) in zip(st.columns(3), results["tests"].items()):
            col.markdown(stat_card(name, f'{r["recall_critical"]:.0%}', "of Critical readings caught",
                                   [("Alerts that were right", f'{r["precision_critical"]:.0%}'),
                                    ("Overall accuracy", f'{r["accuracy"]:.1%}'),
                                    ("Patients · readings", f'{r["patients"]:,} · {r["readings"]:,}')]),
                         unsafe_allow_html=True)
        st.write("")
        pick, explain = st.columns([3, 2], gap="large")
        with pick:
            which = st.selectbox("Confusion matrix for", list(results["tests"]), key="full_matrix")
            st.altair_chart(matrix_chart(results["tests"][which]["confusion"]), use_container_width=True)
        with explain:
            st.markdown("**How to read it**")
            st.markdown("Each row is what the reading really was; each column is what the system said. Numbers on the "
                        "diagonal are correct. A **Critical reading called Normal** (bottom-left) would be the dangerous "
                        "mistake. Overall accuracy is high partly because most readings are Normal, which is why the main "
                        f"measure is the share of Critical readings caught. Alerts fire at a deterioration risk of "
                        f"{results['critical_threshold']:.0%} or more, chosen on separate validation patients.")

    st.divider()
    st.markdown("#### Live check: what your patients' devices sent")
    span = st.segmented_control("Period", ["1 h", "6 h", "24 h"], default="6 h", key="check_range",
                                label_visibility="collapsed") or "6 h"
    received, checked = [], []
    for p in call("GET", "/patients"):
        data = readings(p["id"], int(span.split()[0]))
        row = {"Patient": p["id"], "Device": f'{DEVICE_ICON[p["device"]]} {LABELS[p["device"]]}'}
        row.update({VITALS[v][0]: int(data[v].notna().sum()) if not data.empty else 0 for v in VITALS})
        row["Flags (score 4+)"] = int((data.score.fillna(0) >= 4).sum()) if not data.empty else 0
        received.append(row)
        if not data.empty and p["device"] not in WEARABLES:
            data = data[data.status.isin(ORDER)].reset_index(drop=True)
            data["reference"] = reference_labels(data, call("GET", f"/patients/{p['id']}/thresholds"))
            checked.append(data)
    st.dataframe(pd.DataFrame(received), hide_index=True, use_container_width=True)
    st.caption("Number of measurements received for each vital sign. A watch sends heart rate every minute but oxygen "
               "only every 10-30 minutes (more often when it re-checks a low value), and nothing else.")
    if checked:
        live_data = pd.concat(checked)
        truth, said = live_data.reference, live_data.status
        critical = truth == "Critical"
        st.markdown("**Hospital patients: the model against the labelling rule**")
        boxes = st.columns(4)
        boxes[0].metric("Readings checked", f"{len(live_data):,}")
        boxes[1].metric("Agreement with the rule", f"{(truth == said).mean():.1%}")
        boxes[2].metric("Critical readings caught", f"{int((critical & (said == 'Critical')).sum())} of {int(critical.sum())}")
        boxes[3].metric("Extra Critical calls", int(((said == "Critical") & ~critical).sum()),
                        help="The system said Critical but the rule did not: the price of catching more emergencies")
        left, right = st.columns([3, 2], gap="large")
        live_matrix = [[int(((truth == t) & (said == s)).sum()) for s in ORDER] for t in ORDER]
        left.altair_chart(matrix_chart(live_matrix), use_container_width=True)
        right.markdown("**Why they can differ**")
        right.markdown("The model also looks at the trend over the last hours, not just one reading, and uses a "
                       "lower alert level for Critical on purpose (safety first).")



# ---------- activity log ----------
with tab_log:
    log = pd.DataFrame(call("GET", "/audit"))
    if log.empty:
        st.info("Nothing recorded yet.")
    else:
        log["at"] = pd.to_datetime(log["at"], utc=True).dt.tz_convert(TZ).dt.strftime("%d %b %H:%M:%S")
        actions = sorted(log.action.unique())
        chosen = st.multiselect("Show", actions, default=actions)
        st.dataframe(log[log.action.isin(chosen)][["at", "action", "patient_id", "detail"]], hide_index=True,
                     use_container_width=True, column_config={"at": "When", "action": "Action",
                                                              "patient_id": "Patient", "detail": "Detail"})
        st.caption("Every log-in, patient view, refused access, limit change and acknowledgement is recorded (audit trail).")
