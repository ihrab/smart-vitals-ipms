# Design plan

**Name:** Ibrahim · **Student ID:** 98199824

Handed in on the design plan form (Week 8). The same plan, kept here so it can be updated as the project changes.

## 1. Your two comparisons (Output 1)
**Comparison 1 – which model?** A baseline (always the most common label), logistic regression and a random forest. All three are trained and tested on different patients (split by patient), so the scores show how each would work on someone new.

**Comparison 2 – where should decisions happen?** Cloud only, edge only (the patient's phone) and a split design, compared on time to alert, behaviour when the network drops, privacy, battery use and how easy the model is to update.

**How I will judge them:** recall for Critical first (a missed Critical is the most dangerous mistake), then macro F1, false alarms per 100 Normal readings, whether a clinician can see why it decided, and size/speed. My own measurements first, backed by published sources.

## 2. Data (R2, R7, R9)
**Simulated, from my own Python simulator** (extending my Week 4 and Week 6 code). No real patient data at any stage (R7).
- **Patients:** about 60, in Low / Medium / High risk groups set from their condition (hypertension, diabetes, arrhythmia) and history (R1). Around a third are diabetic and also report glucose.
- **Readings:** one per patient per minute – heart rate, SpO2, systolic/diastolic BP, temperature and glucose – with normal variation plus deterioration episodes, more often in higher-risk patients (R2).
- **Labels:** a points rule based on NEWS2 (Royal College of Physicians, 2017), extended for glucose. I will explain how my rule differs from NEWS2.
- **Problems built in on purpose (R9):** sensor dropouts, late and out-of-order readings, impossible values (e.g. HR 250), duplicate messages and a frozen sensor, each at a recorded rate so I can test them.

## 3. Your model (R3, Output 4)
- **Inputs:** the vital signs plus short trend features per patient (change over the last 5 and 15 minutes, rolling average). The patient ID is never an input.
- **Models:** baseline → logistic regression → random forest, inside a scikit-learn pipeline that also fills gaps from missing readings.
- **Main measure and target:** recall for Critical ≥ 0.90 on unseen patients, while keeping false alarms low. I will also report accuracy, precision, F1 and a confusion matrix (Output 4), check results separately for each risk group and for diabetic vs non-diabetic patients, and save the chosen model for the API.

## 4. Architecture (R11)
A split edge/cloud design:
- **Device** (simulated wearable): one reading a minute.
- **Edge – the patient's phone:** rejects impossible values, removes duplicates, buffers readings when the internet drops, and runs one small urgent rule (very low SpO2) so the patient is still warned offline.
- **Cloud – REST API (FastAPI):** receives, cleans, classifies with the saved model, stores and raises alerts. SQLite database. Streamlit dashboard.
- The API, dashboard and simulator each run in their own **Docker container**, started together with Docker Compose.

**Why:** urgent safety does not depend on the network (my Week 6 results), the cloud keeps the full history and the heavier model, and containers make the system run the same on any machine. Each key choice gets an ADR with evidence.

## 5. Alerts, history and dashboard (R4, R6, R8, R10)
- **Alert (R4):** a Critical reading creates an alert with patient ID, vitals and timestamp, sent to the patient's assigned clinician and shown at the top of their dashboard.
- **Alarm fatigue (extra feature):** one alert per episode, not one per reading; an unacknowledged alert is escalated after a set time.
- **History (R6):** every reading and alert stored per patient with its timestamp, so late readings go in the right order.
- **Dashboard (R8):** trend chart for each vital sign with alerts marked, an alert list with an acknowledge button, and which vitals caused each alert (extra feature).
- **Thresholds (R10):** a clinician can change the alert thresholds for one patient (e.g. a COPD patient with a lower normal SpO2). The change applies only to that patient and is logged.

## 6. Security and privacy (R5, R7)
- Clinicians log in; passwords stored only as hashes. Every request checks the patient belongs to that clinician, otherwise it is refused (HTTP 403) (R5).
- Pseudonymous patient IDs (P001), no names or addresses – data minimisation under UK GDPR. Health data is special category data, so I will cover lawful basis, retention and storage limitation (R7).
- Secrets kept in a `.env` file, never committed to GitHub.
- Audit log of who viewed or changed a patient's data or thresholds.
- HTTPS in a real deployment; I will state clearly what the prototype does and does not protect. Threat model in Week 10.

## 7. The tension (Output 3)
**Main tension – patient safety vs alarm fatigue.** Tuning the model to catch every Critical raises more false alarms, and too many alarms lead clinicians to ignore them, which also puts patients at risk. I will use my confusion matrix and threshold tests to show where I set the balance and why.

**Also:** privacy vs model improvement (sending all raw readings to the cloud helps retraining but stores more sensitive data); sustainability (edge processing and fewer messages save battery and energy); and inclusion (patients without a smartphone, signal or digital skills could be left out).

## 8. Key assumptions
- Each wearable sends one reading a minute; the phone's internet connection can drop.
- Each patient has one assigned clinician; the risk group is set at enrolment from condition and history.
- Labels come from my NEWS2-based rule, not clinical judgement, so the model will largely re-learn my rule. I will state this as a limitation.
- This is an educational prototype, not a medical device. All assumptions are logged in `docs/assumptions.md`.

## 9. Architecture sketch
![Architecture](architecture.png)

Redraw with `python docs/diagrams/architecture.py docs/architecture.png`.

## 10. Biggest risk and plan B
**Biggest risk:** I am new to Python, so the full system (API, containers, log-in, dashboard) may take longer than planned.

**Plan B:** build a rough end-to-end version first (simulator → API → database → dashboard) and tag it v0.1 by 22 November, then improve one part at a time. If Docker causes problems, I will run the services locally and containerise them at the end. Extra features only once every requirement R1–R11 has a passing test.
