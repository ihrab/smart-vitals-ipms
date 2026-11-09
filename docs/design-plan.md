# Design plan

**Name:** Ibrahim · **Student ID:** 98199824

The same plan as the design plan form, kept here so it can be updated as the project changes.

## 1. Your two comparisons (Output 1)
**Comparison 1 – which model?** A baseline (always the most common label), logistic regression and a random forest, all tested on patients the model has never seen, and on a second hospital system, so the scores show how each would work on someone new.

**Comparison 2 – where should decisions happen?** Cloud only, edge only (the patient's phone) and a split design, compared on time to alert, behaviour when the signal drops, privacy, battery use and how easy the model is to update.

**How I will judge them:** recall for Critical first (a missed Critical is the most dangerous mistake), then macro F1, false alarms per 100 Normal readings, whether a clinician can see why it decided, and size/speed. My own measurements first, backed by published sources.

## 2. Data (R2, R7, R9)
**Training data – open, de-identified datasets** (allowed by the brief; no real patient data from anyone, R7):
- **PhysioNet/CinC Challenge 2019** (CC BY 4.0): 8,000 ICU patients from two hospital systems, hourly HR, SpO2, temperature, BP and glucose, plus a real sepsis outcome.
- **eICU Demo v2.0.1** (ODbL): 2,520 ICU stays, vitals every 5 minutes, and past history (hypertension, diabetes, arrhythmia, COPD) used to set Low / Medium / High risk (R1).
- **Labels:** a points rule based on NEWS2 (Royal College of Physicians, 2017), extended for glucose. I will explain how it differs from NEWS2.

**Live monitoring data – my own simulator** plays a 24/7 "day in the life" for each MedLink patient (sleep, work, travel, exercise), as the real wearable kit would send it (R2).
- **Problems built in on purpose (R9):** sensor dropouts, no signal (e.g. on the Underground), late and duplicate messages, impossible values and a frozen sensor, each at a recorded rate.

Download the open datasets with `python scripts/download_data.py` (they are kept in `data/raw/`, never committed).

## 3. Your model (R3, Output 4)
- **Inputs:** the vital signs plus short trend features per patient (change and rolling average over recent readings). The patient ID is never an input.
- **Models:** baseline → logistic regression → random forest, inside a scikit-learn pipeline that also fills gaps from missing readings.
- **Main measure and target:** recall for Critical ≥ 0.90 on unseen patients, while keeping false alarms low. I will also report accuracy, precision, F1 and a confusion matrix (Output 4), test on the second hospital system, check results by risk group and diabetic status, and check whether Critical alerts came before real sepsis.

## 4. Architecture (R11)
**Monitored 24/7, anywhere – a split edge/cloud design:**
- **Device, worn all the time:** smartwatch (HR, SpO2, skin temperature, movement – every minute), CGM patch for diabetic patients (glucose every 5 min) and a Bluetooth BP cuff (2–4 times a day). Simulated in software, as the brief allows.
- **Edge – the patient's phone, carried everywhere:** rejects impossible values, removes duplicates, buffers readings when there is no signal, adds activity context, and runs one urgent rule (very low SpO2) so the patient is warned even offline.
- **Cloud – REST API (FastAPI):** cleans, classifies with the saved model, stores and raises alerts. SQLite database. Streamlit dashboard. Each runs in its own Docker container (Docker Compose).

**Why:** urgent safety must not depend on mobile signal (my Week 6 results), the cloud keeps the full history and the heavier model, and containers make the system run the same anywhere. Each key choice gets an ADR with evidence.

## 5. Alerts, history and dashboard (R4, R6, R8, R10)
- **Alert (R4):** a Critical reading creates an alert with patient ID, vitals and timestamp, sent to the patient's assigned clinician and shown at the top of their dashboard.
- **Alarm fatigue (extra feature):** one alert per episode, not one per reading; activity context means a high heart rate during exercise is not an alarm; unacknowledged alerts are escalated.
- **History (R6):** every reading and alert stored per patient with its timestamp, so late readings go in the right order.
- **Dashboard (R8):** trend chart for each vital sign with alerts marked, an alert list with an acknowledge button, and which vitals caused each alert (extra feature).
- **Thresholds (R10):** a clinician can change the alert thresholds for one patient (e.g. a COPD patient with a lower normal SpO2). The change applies only to that patient and is logged.

## 6. Security and privacy (R5, R7)
- Clinicians log in; passwords stored only as hashes. Every request checks the patient belongs to that clinician, otherwise it is refused (HTTP 403) (R5).
- Pseudonymous patient IDs (P001), no names or addresses. Location is attached only to a Critical alert, never tracked day to day – data minimisation under UK GDPR, where health data is special category data (R7).
- Open datasets used under their licences, cited, kept out of GitHub, and never used to try to identify anyone.
- Secrets in a `.env` file, never committed. Audit log of who viewed or changed a patient's data or thresholds.
- HTTPS in a real deployment; I will state clearly what the prototype does and does not protect. Threat model in Week 10.

## 7. The tension (Output 3)
**Main tension – patient safety vs alarm fatigue.** Catching every Critical raises more false alarms, and too many alarms lead clinicians to ignore them, which also puts patients at risk. I will use my confusion matrix and threshold tests to show where I set the balance and why.

**Also:** privacy vs safety (location helps responders but is sensitive, so only on Critical); a model trained on ICU patients used on people at home (domain shift); sustainability (battery-smart sampling and edge processing); and inclusion (patients without a smartphone, signal or digital skills).

## 8. Key assumptions
- The wearable is worn 24/7 and the phone is usually nearby; mobile signal can drop at any time.
- Each patient has one assigned clinician; the risk group is set at enrolment from condition and history.
- Labels come from my NEWS2-based rule, not clinical judgement, so the model will largely re-learn the rule; I test against real sepsis outcomes and state this as a limitation.
- ICU training data is sicker and measured more accurately than home wearables; I will measure and discuss this gap. This is an educational prototype, not a medical device.

All assumptions are logged in `docs/assumptions.md`.

## 9. Architecture sketch
![Architecture](architecture.png)

Redraw with `python docs/diagrams/architecture.py docs/architecture.png`.

## 10. Biggest risk and plan B
**Biggest risk:** I am new to Python, so the full system (API, containers, log-in, dashboard) may take longer than planned.

**Plan B:** build a rough end-to-end version first (simulator → API → database → dashboard) and tag it v0.1 by 22 November, then improve one part at a time. If Docker causes problems, I will run the services locally and containerise them at the end. Extra features only once every requirement R1–R11 has a passing test.
