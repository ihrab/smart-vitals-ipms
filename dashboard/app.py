"""Clinician dashboard and patient view (R5, R8, R10).   Run:  streamlit run dashboard/app.py

Everything comes from the API, using the person's own log-in token: the dashboard has no
database access of its own, so it can never show a patient the API would refuse (R5).

Clinician pages:
  Overview      who needs me now (big card, score ring, reason, Acknowledge), then everyone else as calm
                cards; open a patient for their vitals, trend charts and own alert limits
  Alerts        every alert for my patients, newest first, with Acknowledge
  Accuracy      how well the early-warning check did on test patients, and on today's live readings
  Activity log  the audit trail of what I did (log-ins, views, limit changes)
Patient view:   a patient logs in and sees only their own readings, and whether their care team has
                been alerted (R5: "a patient-facing view must show only that patient's own data").

Look: dark and calm, in the style of wearable health apps (Whoop / Oura): one thing that needs attention
at the top, everything else quiet. No colour is used without a word next to it.
"""
import html
import json
import math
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
VITALS = {"heart_rate": ("Heart rate", "bpm"), "spo2": ("Oxygen", "%"), "systolic_bp": ("Blood pressure", "mmHg"),
          "temperature": ("Temperature", "°C"), "glucose": ("Glucose", "mg/dL")}
LIMITS = [("hr_low", "heart_rate", "Heart rate below"), ("hr_high", "heart_rate", "Heart rate above"),
          ("spo2_low", "spo2", "Oxygen below"), ("sbp_low", "systolic_bp", "Systolic BP below"),
          ("sbp_high", "systolic_bp", "Systolic BP above"), ("temp_high", "temperature", "Temperature above"),
          ("glucose_low", "glucose", "Glucose below"), ("glucose_high", "glucose", "Glucose above")]
INK, MUTED, FAINT, CARD, LINE = "#F2F4F8", "#A9B1C2", "#7D8597", "#111318", "#1E2128"
STATE_COLOUR = {"Alert": "#FF7A66", "Check": "#FFB547", "Stable": "#3EE6C1", "No signal": FAINT,
                "No oxygen data": "#B39DFF"}
STATE_WORD = {"Alert": "Alert", "Check": "Keep an eye", "Stable": "Stable", "No signal": "No signal",
              "No oxygen data": "No oxygen data"}
STATUS_COLOUR = {"Normal": "#3EE6C1", "Warning": "#FFB547", "Critical": "#FF7A66"}
TONE_COLOUR = {"ok": INK, "warn": "#FFB547", "crit": "#FF7A66", "muted": "#4A505D"}
SOURCE = {"model": "Early-warning score", "watch score": "Watch early-warning score",
          "clinician threshold": "Patient's own limit", "phone (edge)": "Patient's phone"}
ACTIVITY_WORDS = {"sleeping": "Asleep", "resting": "Resting", "working": "At work", "walking": "Walking or commuting",
                  "exercise": "Exercising"}
ORDER = ["Normal", "Warning", "Critical"]
NO_SIGNAL = pd.Timedelta(minutes=5)       # nothing measured for this long: the phone is probably offline
SCORE_FULL = 7                            # a score ring is full at 7 NEWS2 points
MIN_SPAN = {"heart_rate": 30, "spo2": 10, "systolic_bp": 40, "temperature": 2, "glucose": 60}   # chart y-axis

st.set_page_config(page_title="Smart Vitals", page_icon="🩺", layout="wide")

st.markdown("""<style>
@import url('https://fonts.googleapis.com/css2?family=Manrope:wght@300;400;500;600;700&display=swap');
.stApp, .stApp p, .stApp label, .stApp button, .stApp input, .stApp textarea, .stApp li, .stApp td, .stApp th,
.stApp h1, .stApp h2, .stApp h3, .stApp h4, .stApp div {font-family: 'Manrope', system-ui, sans-serif}
.stApp {background: #08090C}
header[data-testid="stHeader"] {background: transparent}
.block-container {padding-top: 1.6rem; max-width: 1240px}
[data-testid="stSidebarCollapsedControl"] {display: none}
.sv-brand {font-size: 17px; font-weight: 700; letter-spacing: 3px; color: #F2F4F8}
.sv-sub {color: #A9B1C2; font-size: .9rem}
.sv-faint {color: #7D8597; font-size: .8rem}
.sv-live {text-align: right; font-size: .85rem; color: #A9B1C2; line-height: 1.5}
.sv-dot {display: inline-block; width: 7px; height: 7px; border-radius: 50%; background: #3EE6C1; margin-right: 8px;
         vertical-align: middle; animation: sv-pulse 2.4s infinite}
.sv-dot.off {background: #7D8597; animation: none}
@keyframes sv-pulse {0% {box-shadow: 0 0 0 0 rgba(62,230,193,.45)} 70% {box-shadow: 0 0 0 9px rgba(62,230,193,0)}
                     100% {box-shadow: 0 0 0 0 rgba(62,230,193,0)}}
.sv-label {font-size: 12px; letter-spacing: 2px; font-weight: 600; color: #7D8597; text-transform: uppercase;
           margin: 30px 0 6px}
.sv-label.hot {color: #FF7A66}
.sv-name {font-size: 40px; font-weight: 300; letter-spacing: -1px; line-height: 1.1; color: #F2F4F8}
.sv-cap {font-size: 11px; letter-spacing: 2px; color: #7D8597; font-weight: 600; text-transform: uppercase}
.sv-big {font-size: 52px; font-weight: 300; letter-spacing: -1.5px; line-height: 1.05}
.sv-mid {font-size: 26px; font-weight: 300; line-height: 1.1}
.sv-unit {font-size: 13px; color: #7D8597; font-weight: 400; margin-left: 4px; letter-spacing: 0}
.sv-why {background: #1A1416; color: #FFD2C5; border-radius: 14px; padding: 12px 16px; font-size: .9rem; margin: 6px 0 4px}
.sv-why.calm {background: #13161C; color: #C9D0DC}
.sv-pill {display: inline-block; padding: 3px 12px; border-radius: 999px; font-size: 12px; font-weight: 600;
          margin-right: 6px; vertical-align: middle}
[class*="st-key-hero_"] {background: #111318; border-radius: 28px; padding: 30px 34px 22px}
[class*="st-key-card_"] {background: #111318; border-radius: 22px; padding: 22px 22px 10px}
[class*="st-key-card_"].sv-quiet {background: #0D0F13}
[class*="st-key-tile_"] {background: #111318; border-radius: 20px; padding: 18px 20px 14px}
.sv-tiles {display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 14px; margin: 14px 0 8px}
.sv-tile {background: #111318; border-radius: 20px; padding: 18px 20px 14px}
.sv-tile-foot {font-size: .75rem; color: #7D8597; margin-top: 4px}
.sv-alert {background: #1A1416; border-radius: 18px; padding: 16px 20px; margin: 10px 0 6px}
.sv-alert.done {background: #111318}
.sv-alert.info {background: #17142A}
.sv-alert-title {font-weight: 600; color: #F2F4F8}
.sv-alert-why {font-size: .92rem; color: #E8D2CC; margin-top: 4px}
.sv-alert.done .sv-alert-why, .sv-alert.info .sv-alert-why {color: #C9D0DC}
.sv-alert-meta {font-size: .78rem; color: #7D8597; margin-top: 6px}
.sv-stat {background: #111318; border-radius: 22px; padding: 20px 22px; height: 100%}
.sv-stat-big {font-size: 44px; font-weight: 300; letter-spacing: -1px; color: #F2F4F8; line-height: 1.1}
.sv-stat-row {display: flex; justify-content: space-between; font-size: .85rem; color: #A9B1C2;
              border-top: 1px solid #1E2128; padding-top: 6px; margin-top: 6px}
.sv-key {font-size: .8rem; color: #7D8597; margin: 4px 0 8px}
[data-testid="stBaseButton-primary"] {background: #F2F4F8 !important; color: #08090C !important; border: none !important;
                                      border-radius: 999px !important; font-weight: 700 !important}
[data-testid="stBaseButton-primary"] p {color: #08090C !important; font-weight: 700}
[data-testid="stBaseButton-secondary"], [data-testid="stBaseButton-secondaryFormSubmit"] {
    background: transparent !important; border: 1px solid #2A2E37 !important; border-radius: 999px !important;
    color: #F2F4F8 !important}
[data-testid="stBaseButton-primaryFormSubmit"] {background: #F2F4F8 !important; border: none !important;
                                               border-radius: 999px !important}
[data-testid="stBaseButton-primaryFormSubmit"] p {color: #08090C !important; font-weight: 700}
[data-baseweb="tab-list"] {gap: 30px; border-bottom: 1px solid #1E2128; background: transparent}
[data-baseweb="tab"] {background: transparent !important; padding-left: 0; padding-right: 0}
[data-baseweb="tab"] p {color: #A9B1C2; font-size: 14px}
[data-baseweb="tab"][aria-selected="true"] p {color: #F2F4F8; font-weight: 600}
[data-baseweb="tab-highlight"] {background: #F2F4F8 !important}
[data-testid="stExpander"] details {background: #111318; border: none; border-radius: 18px}
[data-testid="stVerticalBlockBorderWrapper"] {border-color: #1E2128 !important; border-radius: 20px !important}
[data-testid="stForm"] {border: none; padding: 0}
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


def readings(pid, hours, path=None):
    data = pd.DataFrame(call("GET", path or f"/patients/{pid}/readings", params={"hours": hours}))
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


def tone(vital, value, spo2_target=None):
    """Colour for a value: normal, amber (1-2 NEWS2 points) or coral (3 points). Oxygen at or above the
    patient's own target (e.g. 88% for COPD, like NEWS2 Scale 2) is normal for them."""
    if value is None or pd.isna(value):
        return "muted"
    if vital == "spo2" and spo2_target is not None and value >= spo2_target:
        return "ok"
    score = int(points([value], vital).iloc[0])
    return "ok" if score == 0 else "warn" if score < 3 else "crit"


def fmt(vital, value):
    return "–" if value is None or pd.isna(value) else f"{value:.1f}" if vital == "temperature" else f"{value:.0f}"


def ago(when):
    seconds = max((pd.Timestamp.now(tz="UTC") - pd.Timestamp(when)).total_seconds(), 0)
    if seconds < 90:
        return f"{seconds:.0f} s ago"
    if seconds < 5400:
        return f"{seconds / 60:.0f} min ago"
    return f"{seconds / 3600:.1f} h ago"


def local(when, fmt_="%d %b %H:%M"):
    return pd.Timestamp(when).tz_convert(TZ).strftime(fmt_)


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


def name_of(p):
    return html.escape(p.get("name") or p["id"])


def pill(word, colour):
    return f'<span class="sv-pill" style="background:{colour}22;color:{colour}">{word}</span>'


def ring(value_text, caption, colour, fraction, size=200, stroke=12, dashed=False):
    """A score ring (Whoop / Oura style): the arc shows how far the score is towards the alert zone."""
    r = size / 2 - stroke / 2 - 2
    c = 2 * math.pi * r
    arc = "" if dashed else (f'<circle cx="{size/2}" cy="{size/2}" r="{r}" fill="none" stroke="{colour}" '
                             f'stroke-width="{stroke}" stroke-linecap="round" stroke-dasharray="{max(fraction, .02) * c:.0f} {c:.0f}" '
                             f'transform="rotate(-90 {size/2} {size/2})"/>')
    track = f'stroke-dasharray="4 7"' if dashed else ""
    big = size * 0.34
    return (f'<div style="position:relative;width:{size}px;height:{size}px;margin:auto">'
            f'<svg viewBox="0 0 {size} {size}" width="{size}" height="{size}" role="img" aria-label="{caption}">'
            f'<circle cx="{size/2}" cy="{size/2}" r="{r}" fill="none" stroke="#1E2128" stroke-width="{stroke}" {track}/>{arc}</svg>'
            f'<div style="position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center">'
            f'<div style="font-size:{big:.0f}px;font-weight:300;line-height:1;letter-spacing:-1px">{value_text}</div>'
            + (f'<div class="sv-cap" style="color:{colour};margin-top:6px;font-size:{size * 0.055:.0f}px">{caption}</div>'
               if size >= 120 else "")       # small rings: the state word is written next to the ring instead
            + '</div></div>')


def score_ring(p, size):
    word = state(p)
    score = p.get("latest_score")
    if word == "No signal" or score is None:
        return ring("–", STATE_WORD[word], STATE_COLOUR[word], 0, size, dashed=True)
    return ring(str(int(score)), STATE_WORD[word], STATE_COLOUR[word], min(score / SCORE_FULL, 1), size)


def number(vital, value, size_class="sv-big", note="", spo2_target=None):
    colour = TONE_COLOUR[tone(vital, value, spo2_target)]
    unit = VITALS[vital][1]
    return (f'<div class="sv-cap">{VITALS[vital][0]}</div><div class="{size_class}" style="color:{colour}">'
            f'{fmt(vital, value)}<span class="sv-unit">{unit}</span></div>'
            + (f'<div class="sv-faint">{note}</div>' if note else ""))


def where(p):
    if p["device"] not in WEARABLES:
        return "Hospital ward"
    return ACTIVITY_WORDS.get(p.get("latest_activity"), "In the community")


# ---------- log in ----------
if "token" not in st.session_state:
    _, middle, _ = st.columns([1, 1.05, 1])
    with middle:
        st.markdown('<div style="height:10vh"></div><div class="sv-brand">SMART VITALS</div>'
                    '<div class="sv-sub" style="margin:6px 0 26px">Remote patient monitoring · '
                    'MedLink Community Health Trust</div>', unsafe_allow_html=True)
        who = st.segmented_control("I am", ["Clinician", "Patient"], default="Clinician", key="who",
                                   label_visibility="collapsed") or "Clinician"
        with st.form("login", border=False):
            user = st.text_input("Username", placeholder="dr.khan" if who == "Clinician" else "p003")
            password = st.text_input("Password", type="password")
            if st.form_submit_button("Log in", type="primary", use_container_width=True):
                path = "/auth/login" if who == "Clinician" else "/auth/patient-login"
                r = requests.post(API + path, json={"username": user, "password": password}, timeout=15)
                if r.ok:
                    st.session_state.update(token=r.json()["token"], name=r.json()["display_name"], role=who)
                    st.rerun()
                st.error("Wrong username or password.")
        st.markdown('<div class="sv-faint" style="margin-top:14px">Prototype for CMS22301. Simulated patients with '
                    'made-up names only: not a medical device.</div>', unsafe_allow_html=True)
    st.stop()


# ---------- header ----------
brand, live, out = st.columns([5, 3, 1], vertical_alignment="center")
brand.markdown('<div class="sv-brand">SMART VITALS</div>', unsafe_allow_html=True)
if out.button("Log out", use_container_width=True):
    st.session_state.clear(); st.rerun()


# ---------- trend charts (shared by the clinician and the patient view) ----------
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
    widen = MIN_SPAN[vital] - (domain[1] - domain[0])        # never zoom in so far that tiny changes look dramatic
    if widen > 0:
        domain = [domain[0] - widen / 2, domain[1] + widen / 2]
    if vital == "spo2" and domain[1] > 100:
        domain = [domain[0] - (domain[1] - 100), 100]
    y = alt.Scale(domain=domain, nice=False, clamp=True)
    x = alt.X("time:T", title=None, scale=x_scale, axis=alt.Axis(format="%H:%M", grid=False, labelColor=FAINT,
                                                                 tickColor=LINE, domainColor=LINE))
    low, high = normal_range(vital)
    band_low, band_high = max(low, domain[0]), min(high, domain[1])
    layers = []
    if band_low < band_high:
        layers.append(alt.Chart(pd.DataFrame({"lo": [band_low], "hi": [band_high]})).mark_rect(
            color="#3EE6C1", opacity=0.06).encode(y=alt.Y("lo:Q", scale=y), y2="hi:Q"))
    sparse = len(trend) < 30                         # e.g. blood pressure: a few cuff readings a day
    layers.append(alt.Chart(trend).mark_line(color="#8EC5FF", strokeWidth=2, interpolate="monotone",
                                             point=alt.OverlayMarkDef(color="#8EC5FF", size=30) if sparse else False).encode(
        x=x, y=alt.Y(f"{vital}:Q", title=None, scale=y,
                     axis=alt.Axis(labelColor=FAINT, gridColor=LINE, domain=False, ticks=False, tickCount=4)),
        detail="segment:N"))
    flagged = part[part.status.isin(["Warning", "Critical"])]
    if not flagged.empty:
        layers.append(alt.Chart(flagged).mark_circle(size=46, opacity=0.95).encode(
            x="time:T", y=alt.Y(f"{vital}:Q", scale=y),
            color=alt.Color("status:N", legend=None,
                            scale=alt.Scale(domain=list(STATUS_COLOUR), range=list(STATUS_COLOUR.values()))),
            tooltip=[alt.Tooltip("time:T", title="Measured", format="%H:%M:%S"),
                     alt.Tooltip(f"{vital}:Q", title=VITALS[vital][0]), alt.Tooltip("status:N", title="Status")]))
    if own:
        layers.append(alt.Chart(pd.DataFrame({"limit": own})).mark_rule(color="#FF7A66", strokeDash=[5, 4]).encode(
            y=alt.Y("limit:Q", scale=y), tooltip=alt.Tooltip("limit:Q", title="This patient's limit")))
    return (alt.layer(*layers).properties(height=170, background="transparent")
            .configure_view(strokeWidth=0).configure_axis(labelFont="Manrope"))


def charts(data, device, limits, hours, shown):
    end = pd.Timestamp.now(tz="UTC")
    x_scale = alt.Scale(domain=[when_for_chart(end - pd.Timedelta(hours=hours)), when_for_chart(end)])
    grid = st.columns(2)
    for i, vital in enumerate(shown):
        chart = vital_chart(data, vital, limits, x_scale, {1: "1min", 6: "5min", 24: "15min"}[hours],
                            DEVICES[device][vital])
        with grid[i % 2].container(key=f"tile_chart_{vital}"):
            st.markdown(f'<div class="sv-cap">{VITALS[vital][0]} · {VITALS[vital][1]}</div>', unsafe_allow_html=True)
            if chart is None:
                st.markdown('<div class="sv-faint">No readings in this period.</div>', unsafe_allow_html=True)
            else:
                st.altair_chart(chart, use_container_width=True, theme=None)


# =====================================================================================================
# PATIENT VIEW: one patient, only their own data
# =====================================================================================================
if st.session_state.get("role") == "Patient":
    @st.fragment(run_every="10s")
    def patient_home():
        me = call("GET", "/me")
        first = html.escape((me["name"] or "").split(" ")[0])
        st.markdown(f'<div class="sv-name" style="margin-top:18px">Hello, {first}</div>'
                    f'<div class="sv-sub" style="margin-top:6px">Your {LABELS[me["device"]].lower()} is looking after '
                    f'you. Your clinician is {html.escape(me["clinician"])}.</div>', unsafe_allow_html=True)
        data = readings(None, 24, path="/me/readings")
        recent = me["last_reading"] and pd.Timestamp.now(tz="UTC") - pd.Timestamp(me["last_reading"]) <= NO_SIGNAL
        if me["care_team_alerted"]:
            colour, title, text = ("#FF7A66", "Your care team has been alerted",
                                   f"{html.escape(me['clinician'])}'s team has seen your latest readings and will "
                                   "contact you. If you feel very unwell, call 999.")
        elif not recent:
            colour, title, text = ("#7D8597", "No recent readings",
                                   "Check your watch is on your wrist and charged, and your phone has signal. "
                                   "Readings are kept on your phone and sent when the signal comes back.")
        else:
            colour, title, text = ("#3EE6C1", "All looks normal", "Nothing needs your attention right now.")
        st.markdown(f'<div class="sv-label" style="color:{colour}">{title}</div>'
                    f'<div class="sv-why calm">{text}</div>', unsafe_allow_html=True)
        tiles = []
        for vital in [v for v in VITALS if DEVICES[me["device"]][v]]:
            value, when = latest(data, vital)
            foot = f"measured {ago(when)}" if when is not None else "no reading today"
            tiles.append(f'<div class="sv-tile">{number(vital, value, "sv-big", spo2_target=me.get("spo2_target"))}'
                         f'<div class="sv-tile-foot">{foot}</div></div>')
        st.markdown(f'<div class="sv-tiles">{"".join(tiles)}</div>', unsafe_allow_html=True)
        if not data.empty:
            st.markdown('<div class="sv-label">Your last 24 hours</div>', unsafe_allow_html=True)
            charts(data, me["device"], {}, 24, [v for v in ("heart_rate", "spo2") if DEVICES[me["device"]][v]])
        st.markdown('<div class="sv-faint" style="margin-top:18px">Only you and your care team can see this. Your '
                    'location is never shared, except with your care team in an emergency.</div>',
                    unsafe_allow_html=True)
    patient_home()
    st.stop()


# =====================================================================================================
# CLINICIAN VIEW
# =====================================================================================================
@st.fragment(run_every="10s")
def live_badge():
    times = [pd.Timestamp(p["last_reading"]) for p in call("GET", "/patients") if p["last_reading"]]
    if times and pd.Timestamp.now(tz="UTC") - max(times) < NO_SIGNAL:
        line = '<span class="sv-dot"></span>Live'
    else:
        line = '<span class="sv-dot off"></span>No live data'
    st.markdown(f'<div class="sv-live">{line} &nbsp;·&nbsp; {html.escape(st.session_state["name"])}</div>',
                unsafe_allow_html=True)


with live:
    live_badge()

tab_overview, tab_alerts, tab_accuracy, tab_log = st.tabs(["Overview", "Alerts", "Accuracy", "Activity log"])


def measured(p):
    """The vital signs this patient's device actually measures (glucose only for diabetic patients)."""
    return [v for v in VITALS if DEVICES[p["device"]][v] and (v != "glucose" or p["diabetic"])]


def alert_banner(a, name=None):
    done = a["status"] != "open"
    title = ("Acknowledged" if done else "Escalated: not acknowledged for 10 minutes" if a["escalated"]
             else "Needs review")
    loc = f" · location shared (emergency only): {html.escape(a['location'])}" if a.get("location") else ""
    who = html.escape(name or a["patient_id"])
    return (f'<div class="sv-alert {"done" if done else ""}"><div class="sv-alert-title">{who} · {title}</div>'
            f'<div class="sv-alert-why">{html.escape(a["reason"])}</div>'
            f'<div class="sv-alert-meta">{a["patient_id"]} · measured {local(a["measured_at"])} ({ago(a["measured_at"])}) · '
            f'raised by {SOURCE.get(a["source"], a["source"])} · {a["readings_in_episode"]} reading(s) in this episode'
            f'{loc}</div></div>')


def limits_form(pid):
    current = call("GET", f"/patients/{pid}/thresholds")
    st.markdown('<div class="sv-key">For this patient only (R10). Leave a box empty for no limit. A lower oxygen '
                'limit also sets this patient\'s oxygen target (e.g. COPD). Every change is recorded in the '
                'activity log.</div>', unsafe_allow_html=True)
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


def open_patient(pid):
    st.session_state.chosen = pid
    st.rerun(scope="fragment")


def attention_card(p):
    """The big card for a patient who needs the clinician now: name, score ring, the two key numbers, the reason."""
    pid = p["id"]
    open_alerts = [a for a in call("GET", f"/patients/{pid}/alerts") if a["status"] == "open"]
    with st.container(key=f"hero_{pid}"):
        left, middle, right = st.columns([1.25, 1, 1.15], vertical_alignment="center", gap="large")
        with left:
            st.markdown(f'<div class="sv-name">{name_of(p)}</div><div class="sv-sub" style="margin-top:8px">{pid} · '
                        f'{p["age_band"]} · {conditions(p)}<br>{LABELS[p["device"]]} · {where(p)}</div>',
                        unsafe_allow_html=True)
            buttons = st.columns(2)
            if open_alerts and buttons[0].button("Acknowledge", key=f"ack_hero_{pid}", type="primary",
                                                 use_container_width=True):
                call("POST", f"/alerts/{open_alerts[0]['id']}/acknowledge"); st.rerun(scope="fragment")
            if buttons[1].button("View patient", key=f"view_hero_{pid}", use_container_width=True):
                open_patient(pid)
        middle.markdown(score_ring(p, 220), unsafe_allow_html=True)
        with right:
            st.markdown(number("spo2", p.get("latest_spo2"), spo2_target=p.get("spo2_target")) +
                        '<div style="height:18px"></div>' +
                        number("heart_rate", p.get("latest_heart_rate")), unsafe_allow_html=True)
        if open_alerts:
            st.markdown(f'<div class="sv-why">{html.escape(open_alerts[0]["reason"])}</div>', unsafe_allow_html=True)
        elif state(p) == "No oxygen data":
            st.markdown('<div class="sv-why">Readings are arriving, but without oxygen: the status cannot be trusted '
                        'until oxygen is measured again. Check the device or call the patient.</div>',
                        unsafe_allow_html=True)


def calm_card(p):
    pid = p["id"]
    word = state(p)
    with st.container(key=f"card_{pid}"):
        st.markdown(f'<div style="display:flex;justify-content:space-between;align-items:center">'
                    f'{score_ring(p, 74)}<span style="font-size:12px;font-weight:600;color:{STATE_COLOUR[word]}">'
                    f'{STATE_WORD[word]}</span></div>'
                    f'<div style="font-size:19px;font-weight:500;margin-top:14px">{name_of(p)}</div>'
                    f'<div class="sv-faint">{pid} · {where(p)}</div>'
                    f'<div style="display:flex;gap:22px;margin-top:14px">'
                    f'<span class="sv-mid" style="color:{TONE_COLOUR[tone("heart_rate", p.get("latest_heart_rate"))]}">'
                    f'{fmt("heart_rate", p.get("latest_heart_rate"))}<span class="sv-unit">bpm</span></span>'
                    f'<span class="sv-mid" style="color:{TONE_COLOUR[tone("spo2", p.get("latest_spo2"), p.get("spo2_target"))]}">'
                    f'{fmt("spo2", p.get("latest_spo2"))}<span class="sv-unit">%</span></span></div>',
                    unsafe_allow_html=True)
        if st.button("View", key=f"view_{pid}", use_container_width=True):
            open_patient(pid)


def overview(mine):
    hot = [p for p in mine if state(p) in ("Alert", "Check", "No oxygen data")]
    rest = [p for p in mine if p not in hot]
    if hot:
        st.markdown('<div class="sv-label hot">Needs your attention</div>', unsafe_allow_html=True)
        for p in sorted(hot, key=lambda p: ["Alert", "Check", "No oxygen data"].index(state(p))):
            attention_card(p)
    else:
        st.markdown('<div class="sv-label" style="color:#3EE6C1">All your patients are stable</div>'
                    '<div class="sv-why calm">Nothing needs your attention right now. New alerts appear here first.</div>',
                    unsafe_allow_html=True)
    if rest:
        st.markdown(f'<div style="display:flex;justify-content:space-between;align-items:baseline">'
                    f'<div class="sv-label">Everyone else</div><div class="sv-faint">{len(rest)} patients</div></div>',
                    unsafe_allow_html=True)
        for start in range(0, len(rest), 4):
            cols = st.columns(4)
            for col, p in zip(cols, rest[start:start + 4]):
                with col:
                    calm_card(p)
    st.markdown('<div class="sv-faint" style="margin-top:22px">Only patients assigned to you are shown. Ring = '
                'early-warning score of the latest reading (NEWS2 points; a watch alerts at 4 on two readings in a '
                'row).</div>', unsafe_allow_html=True)


def patient_detail(p):
    pid = p["id"]
    if st.button("← All patients", key="back"):
        st.session_state.pop("chosen", None); st.rerun(scope="fragment")
    word = state(p)
    st.markdown(f'<div class="sv-name" style="margin-top:6px">{name_of(p)}</div>'
                f'<div class="sv-sub" style="margin-top:8px">{pill(STATE_WORD[word], STATE_COLOUR[word])}'
                f'{pid} · {p["risk_group"]} risk · {conditions(p)} · age {p["age_band"]} · {LABELS[p["device"]]} · '
                f'{where(p)}</div>', unsafe_allow_html=True)
    for a in [a for a in call("GET", f"/patients/{pid}/alerts") if a["status"] == "open"]:
        st.markdown(alert_banner(a, p.get("name")), unsafe_allow_html=True)
        if st.button("Acknowledge", key=f"ack_detail_{a['id']}", type="primary"):
            call("POST", f"/alerts/{a['id']}/acknowledge"); st.rerun(scope="fragment")
    overdue = oxygen_overdue(p)
    if overdue is not None and word != "No signal":
        st.markdown(f'<div class="sv-alert info"><div class="sv-alert-title">No oxygen data for '
                    f'{overdue.total_seconds() / 60:.0f} min</div><div class="sv-alert-why">Readings are arriving, but '
                    f'without oxygen (expected every {DEVICES[p["device"]]["spo2"]} min). The status cannot be trusted '
                    'until oxygen is measured again: check the device or call the patient.</div></div>',
                    unsafe_allow_html=True)

    span = st.segmented_control("Time range", ["1 h", "6 h", "24 h"], default="6 h", key="range",
                                label_visibility="collapsed") or "6 h"
    hours = int(span.split()[0])
    data = readings(pid, hours)
    if data.empty:
        st.markdown('<div class="sv-why calm">No readings in this period yet.</div>', unsafe_allow_html=True)
        return
    tiles = []
    for vital in measured(p):
        value, when = latest(data, vital)
        text = fmt(vital, value)
        if vital == "systolic_bp" and value is not None:
            diastolic, _ = latest(data, "diastolic_bp")
            text += f"/{diastolic:.0f}" if diastolic is not None else ""
        every = DEVICES[p["device"]][vital]
        foot = (f"measured {ago(when)}" if when is not None else "no recent reading") + \
               (f" · every {every} min" if every > 1 else "")
        tiles.append(f'<div class="sv-tile"><div class="sv-cap">{VITALS[vital][0]}</div>'
                     f'<div class="sv-big" style="color:{TONE_COLOUR[tone(vital, value, p.get("spo2_target"))]}">{text}'
                     f'<span class="sv-unit">{VITALS[vital][1]}</span></div><div class="sv-tile-foot">{foot}</div></div>')
    st.markdown(f'<div class="sv-tiles">{"".join(tiles)}</div>', unsafe_allow_html=True)
    missing = [VITALS[v][0].lower() for v in ("systolic_bp", "temperature") if v not in measured(p)]
    if missing:
        st.markdown(f'<div class="sv-key">A {LABELS[p["device"]].lower()} does not measure {" or ".join(missing)}, so '
                    'alerts use heart rate and oxygen; oxygen is re-checked every minute when it looks low.</div>',
                    unsafe_allow_html=True)
    st.markdown('<div class="sv-key">Shaded band = normal range · coloured dots = readings that need attention '
                '(hover for details) · dashed line = this patient\'s own limit · a break in the line = no readings</div>',
                unsafe_allow_html=True)
    charts(data, p["device"], call("GET", f"/patients/{pid}/thresholds"), hours, measured(p))
    with st.expander("Alert limits for this patient"):
        limits_form(pid)


with tab_overview:
    @st.fragment(run_every="10s")
    def overview_page():
        mine = sorted(call("GET", "/patients"), key=lambda p: p["id"])
        chosen = st.session_state.get("chosen")
        if chosen in {p["id"] for p in mine}:
            patient_detail(next(p for p in mine if p["id"] == chosen))
        else:
            overview(mine)
    overview_page()


# ---------- alerts ----------
with tab_alerts:
    @st.fragment(run_every="10s")
    def alerts_page():
        names = {p["id"]: p.get("name") for p in call("GET", "/patients")}
        which = st.segmented_control("Show", ["Open", "All"], default="Open", key="alerts_filter",
                                     label_visibility="collapsed") or "Open"
        alerts = call("GET", "/alerts", params={"status": "open" if which == "Open" else "all"})
        if not alerts:
            st.markdown('<div class="sv-why calm">' + ("No open alerts. All your patients are being monitored."
                        if which == "Open" else "No alerts yet.") + '</div>', unsafe_allow_html=True)
        for a in alerts:
            st.markdown(alert_banner(a, names.get(a["patient_id"])), unsafe_allow_html=True)
            if a["status"] == "open" and st.button("Acknowledge", key=f"ack_{a['id']}", type="primary"):
                call("POST", f"/alerts/{a['id']}/acknowledge"); st.rerun(scope="fragment")
        st.markdown('<div class="sv-faint" style="margin-top:12px">One alert per episode: further worrying readings '
                    'within 30 minutes are added to the same alert.</div>', unsafe_allow_html=True)
    alerts_page()


# ---------- accuracy ----------
def matrix_chart(matrix, columns=ORDER, x_title="What the system said"):
    """Confusion matrix: rows = the reference label, columns = what the system said."""
    rows = [{"truth": t, "said": s, "count": int(matrix[i][j]),
             "share": matrix[i][j] / max(sum(matrix[i]), 1)} for i, t in enumerate(ORDER) for j, s in enumerate(columns)]
    table = pd.DataFrame(rows)
    base = alt.Chart(table).encode(
        x=alt.X("said:N", sort=list(columns), title=x_title,
                axis=alt.Axis(labelAngle=0, labelColor=MUTED, titleColor=FAINT, domain=False, ticks=False)),
        y=alt.Y("truth:N", sort=ORDER, title="Reference label",
                axis=alt.Axis(labelColor=MUTED, titleColor=FAINT, domain=False, ticks=False)))
    cells = base.mark_rect(cornerRadius=6).encode(
        color=alt.Color("share:Q", scale=alt.Scale(range=["#15181E", "#2BB89A"], domain=[0, 1]), legend=None),
        tooltip=[alt.Tooltip("truth:N", title="Reference"), alt.Tooltip("said:N", title="System"),
                 alt.Tooltip("count:Q", format=","), alt.Tooltip("share:Q", title="Share of row", format=".1%")])
    text = base.mark_text(fontSize=14, fontWeight=600).encode(
        text=alt.Text("count:Q", format=","), color=alt.condition("datum.share > 0.5", alt.value("#08090C"), alt.value(INK)))
    return (cells + text).properties(height=230, background="transparent").configure_view(strokeWidth=0)


def stat_card(name, big, what, rows):
    lines = "".join(f'<div class="sv-stat-row"><span>{k}</span><b>{v}</b></div>' for k, v in rows)
    return (f'<div class="sv-stat"><div class="sv-cap">{name}</div><div class="sv-stat-big">{big}</div>'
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
    st.markdown('<div class="sv-sub" style="margin-top:10px">Tested on real, anonymous ICU records (PhysioNet Challenge '
                '2019 and eICU) from patients the system never saw during training. The labels come from every vital '
                'sign, so the results show how much each kind of device can really tell about the patient.</div>',
                unsafe_allow_html=True)
    st.write("")
    device_view = st.segmented_control("Device", ["Smartwatch or fitness band", "Hospital bedside monitor"],
                                       default="Smartwatch or fitness band", key="acc_device",
                                       label_visibility="collapsed") or "Smartwatch or fitness band"

    if device_view.startswith("Smartwatch"):
        watch = results["smartwatch"]
        st.markdown('<div class="sv-label">Community patients: heart rate and oxygen only</div>', unsafe_allow_html=True)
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
                                         f"Watch score of {watch['alert_score']} or more"),
                            use_container_width=True, theme=None)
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
        st.markdown('<div class="sv-label">Hospital patients: every vital sign</div>', unsafe_allow_html=True)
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
            st.altair_chart(matrix_chart(results["tests"][which]["confusion"]), use_container_width=True, theme=None)
        with explain:
            st.markdown("**How to read it**")
            st.markdown("Each row is what the reading really was; each column is what the system said. Numbers on the "
                        "diagonal are correct. A **Critical reading called Normal** (bottom-left) would be the dangerous "
                        "mistake. Overall accuracy is high partly because most readings are Normal, which is why the main "
                        f"measure is the share of Critical readings caught. Alerts fire at a deterioration risk of "
                        f"{results['critical_threshold']:.0%} or more, chosen on separate validation patients.")

    st.markdown('<div class="sv-label">Live check: what your patients\' devices sent</div>', unsafe_allow_html=True)
    span = st.segmented_control("Period", ["1 h", "6 h", "24 h"], default="6 h", key="check_range",
                                label_visibility="collapsed") or "6 h"
    received, checked = [], []
    for p in call("GET", "/patients"):
        data = readings(p["id"], int(span.split()[0]))
        row = {"Patient": f'{p.get("name") or ""} ({p["id"]})', "Device": LABELS[p["device"]]}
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
        st.markdown('<div class="sv-label">Hospital patients: the model against the labelling rule</div>',
                    unsafe_allow_html=True)
        boxes = st.columns(4)
        boxes[0].markdown(stat_card("Readings checked", f"{len(live_data):,}", "", []), unsafe_allow_html=True)
        boxes[1].markdown(stat_card("Agreement with the rule", f"{(truth == said).mean():.1%}", "", []),
                          unsafe_allow_html=True)
        boxes[2].markdown(stat_card("Critical readings caught",
                                    f"{int((critical & (said == 'Critical')).sum())} of {int(critical.sum())}", "", []),
                          unsafe_allow_html=True)
        boxes[3].markdown(stat_card("Extra Critical calls", int(((said == "Critical") & ~critical).sum()),
                                    "the price of catching more emergencies", []), unsafe_allow_html=True)
        st.write("")
        left, right = st.columns([3, 2], gap="large")
        live_matrix = [[int(((truth == t) & (said == s)).sum()) for s in ORDER] for t in ORDER]
        left.altair_chart(matrix_chart(live_matrix), use_container_width=True, theme=None)
        right.markdown("**Why they can differ**")
        right.markdown("The model also looks at the trend over the last hours, not just one reading, and uses a "
                       "lower alert level for Critical on purpose (safety first).")


# ---------- activity log ----------
with tab_log:
    log = pd.DataFrame(call("GET", "/audit"))
    if log.empty:
        st.markdown('<div class="sv-why calm">Nothing recorded yet.</div>', unsafe_allow_html=True)
    else:
        log["at"] = pd.to_datetime(log["at"], utc=True).dt.tz_convert(TZ).dt.strftime("%d %b %H:%M:%S")
        actions = sorted(log.action.unique())
        chosen = st.multiselect("Show", actions, default=actions)
        st.dataframe(log[log.action.isin(chosen)][["at", "action", "patient_id", "detail"]], hide_index=True,
                     use_container_width=True, column_config={"at": "When", "action": "Action",
                                                              "patient_id": "Patient", "detail": "Detail"})
        st.caption("Every log-in, patient view, refused access, limit change and acknowledgement is recorded (audit trail).")
