"""Clinician dashboard (R5, R8, R10).   Run:  streamlit run dashboard/app.py

Everything comes from the API, using the clinician's own log-in token: the dashboard has no
database access of its own, so it can never show a patient the API would refuse (R5).
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import src.settings  # noqa: E402,F401  (reads .env)

import altair as alt  # noqa: E402
import pandas as pd  # noqa: E402
import requests  # noqa: E402
import streamlit as st  # noqa: E402

API = os.environ.get("API_URL", "http://127.0.0.1:8000")
VITALS = {"heart_rate": "Heart rate (bpm)", "spo2": "SpO2 (%)", "systolic_bp": "Systolic BP (mmHg)",
          "temperature": "Temperature (°C)", "glucose": "Glucose (mg/dL)"}
COLOURS = {"Normal": "#2e7d32", "Warning": "#f9a825", "Critical": "#c62828", "Unknown": "#9e9e9e"}

st.set_page_config(page_title="Smart Vitals", page_icon="🩺", layout="wide")


def call(method, path, **kwargs):
    headers = {"Authorization": "Bearer " + st.session_state.get("token", "")}
    r = requests.request(method, API + path, headers=headers, timeout=15, **kwargs)
    if r.status_code == 401:
        st.session_state.pop("token", None)
        st.rerun()
    r.raise_for_status()
    return r.json()


# ---------- log in ----------
if "token" not in st.session_state:
    st.title("🩺 Smart Vitals · MedLink clinician log-in")
    st.caption("Prototype for CMS22301. Simulated patients only: not a medical device.")
    with st.form("login"):
        user = st.text_input("Username")
        password = st.text_input("Password", type="password")
        if st.form_submit_button("Log in"):
            r = requests.post(API + "/auth/login", json={"username": user, "password": password}, timeout=15)
            if r.ok:
                st.session_state.update(token=r.json()["token"], name=r.json()["display_name"])
                st.rerun()
            st.error("Wrong username or password.")
    st.stop()

# ---------- sidebar: my patients ----------
patients = call("GET", "/patients")
with st.sidebar:
    st.subheader(st.session_state["name"])
    if st.button("Log out"):
        st.session_state.clear(); st.rerun()
    st.caption("Your patients (others are hidden from you)")
    for p in patients:
        flag = "🔴" if p["open_alerts"] else {"Warning": "🟡", "Critical": "🔴"}.get(p["last_status"], "🟢")
        st.write(f"{flag} **{p['id']}** · {p['risk_group']} risk · {p['conditions']}")

st.title("🩺 Smart Vitals")
tab_alerts, tab_patient, tab_limits, tab_audit = st.tabs(["🚨 Alerts", "📈 Patient trends", "⚙️ Alert thresholds", "🧾 Audit log"])


# ---------- alerts (refresh every 10 s) ----------
with tab_alerts:
    @st.fragment(run_every="10s")
    def alerts_panel():
        alerts = call("GET", "/alerts", params={"status": "all"})
        open_alerts = [a for a in alerts if a["status"] == "open"]
        st.metric("Open alerts", len(open_alerts), help="Escalated after 10 minutes without acknowledgement")
        if not alerts:
            st.success("No alerts for your patients.")
        for a in alerts:
            when = pd.Timestamp(a["measured_at"]).tz_convert("Europe/London").strftime("%d %b %H:%M")
            head = f"{'⛔ ESCALATED · ' if a['escalated'] else ''}{a['patient_id']} · {when} · {a['source']}"
            is_open = a["status"] == "open"
            with st.container(border=True) if is_open else st.expander(f"✅ {head} (acknowledged)"):
                if is_open:
                    st.error(f"**{head}**")
                st.write(f"**Why:** {a['reason']}")
                vit = {VITALS.get(k, k): v for k, v in a["vitals"].items() if v is not None}
                st.write("**Vitals:** " + " · ".join(f"{k} {v:g}" for k, v in vit.items()))
                st.caption(f"Readings in this episode: {a['readings_in_episode']}"
                           + (f" · Location (emergency only): {a['location']}" if a.get("location") else ""))
                if a["status"] == "open" and st.button("Acknowledge", key=f"ack{a['id']}"):
                    call("POST", f"/alerts/{a['id']}/acknowledge"); st.rerun()
    alerts_panel()


# ---------- trends ----------
ids = [p["id"] for p in patients]
with tab_patient:
    left, right = st.columns([1, 1])
    pid = left.selectbox("Patient", ids)
    hours = right.select_slider("Show the last", options=[1, 3, 6, 12, 24], value=6, format_func=lambda h: f"{h} h")
    info = next(p for p in patients if p["id"] == pid)
    st.caption(f"{pid} · {info['risk_group']} risk · conditions: {info['conditions']} · age {info['age_band']}"
               + (" · diabetic (CGM)" if info["diabetic"] else ""))
    data = pd.DataFrame(call("GET", f"/patients/{pid}/readings", params={"hours": hours}))
    if data.empty:
        st.info("No readings yet.")
    else:
        data["time"] = pd.to_datetime(data.measured_at, utc=True).dt.tz_convert("Europe/London")
        long = data.melt(id_vars=["time", "status", "activity"], value_vars=list(VITALS), var_name="vital").dropna(subset=["value"])
        long["vital"] = long.vital.map(VITALS)
        shown = [v for v in VITALS.values() if v in set(long.vital)]
        for vital in shown:
            part = long[long.vital == vital]
            line = alt.Chart(part).mark_line(color="#455a64").encode(x=alt.X("time:T", title=None, axis=alt.Axis(format="%H:%M")), y=alt.Y("value:Q", title=vital, scale=alt.Scale(zero=False)))
            dots = alt.Chart(part[part.status.isin(["Warning", "Critical"])]).mark_circle(size=45).encode(
                x="time:T", y="value:Q",
                color=alt.Color("status:N", scale=alt.Scale(domain=list(COLOURS), range=list(COLOURS.values()))),
                tooltip=[alt.Tooltip("time:T", format="%d %b %H:%M"), "value:Q", "status:N", "activity:N"])
            st.altair_chart((line + dots).properties(height=150), use_container_width=True)
        errors = data[data.sensor_error.notna()]
        st.caption(f"{len(data)} readings · {int((data.status == 'Unknown').sum())} with no usable vitals (dropout) · "
                   f"{len(errors)} sensor errors set aside, never alerted on")


# ---------- thresholds ----------
with tab_limits:
    pid_t = st.selectbox("Patient", ids, key="limits_patient")
    current = call("GET", f"/patients/{pid_t}/thresholds")
    st.write("Set limits for **this patient only** (R10). Leave a box empty for no limit. "
             "A lower SpO2 limit also tells the model this patient's target is lower (e.g. COPD, like NEWS2 Scale 2).")
    fields = [("hr_low", "Heart rate below"), ("hr_high", "Heart rate above"), ("spo2_low", "SpO2 below"),
              ("sbp_low", "Systolic BP below"), ("sbp_high", "Systolic BP above"), ("temp_high", "Temperature above"),
              ("glucose_low", "Glucose below"), ("glucose_high", "Glucose above")]
    with st.form("limits"):
        cols = st.columns(4)
        values = {}
        for i, (key, label) in enumerate(fields):
            text = cols[i % 4].text_input(label, value="" if current.get(key) is None else f"{current[key]:g}")
            values[key] = float(text) if text.strip() else None
        if st.form_submit_button("Save limits"):
            call("PUT", f"/patients/{pid_t}/thresholds", json=values)
            st.success("Saved and written to the audit log.")


# ---------- audit ----------
with tab_audit:
    st.dataframe(pd.DataFrame(call("GET", "/audit")), use_container_width=True, hide_index=True)
