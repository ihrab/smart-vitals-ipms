# Presentation and demonstration plan (Output 6, LO4)

Ten minutes, live. Rehearse with a timer at least three times, and **record a backup video of the demo** in case something fails on the day.

## Before the session (10 minutes earlier)
1. Fresh data: `python -m app.seed` (on a new database) then start the API: `uvicorn app.main:app --host 127.0.0.1 --port 8000` (or `docker compose up`).
2. History: `python -m simulator.run --hours 6 --no-live`.
3. Dashboard: `streamlit run dashboard/app.py` → log in as Dr Khan in one browser window and Dr Patel in a private window.
4. Keep the terminal for the live run ready: `python -m simulator.run --hours 0 --speed 10 --demo` (not started yet).

## The ten minutes

| Min | What | Show |
|---|---|---|
| 0–1 | **Problem:** MedLink's patients with chronic conditions, monitored 24/7 anywhere; the system in one sentence | Title slide |
| 1–3 | **Architecture and two key decisions:** split edge/cloud (ADR 2) and the model choice (ADR 1) | `docs/architecture.png`; the edge-vs-cloud table: cloud-only never warned the patient without signal |
| 3–7 | **Live demo** (start the live simulator now) | Dashboard |
| | (a) P003 (COPD) deteriorates **with no signal**: the terminal shows *PHONE ALARM ... no signal: buffered*; when the signal returns, the alert appears on Dr Khan's dashboard with the reason and location | Terminal + alerts tab |
| | (b) P008 (Dr Patel's patient) becomes Critical: the alert shows patient ID, vitals, time and NEWS2 points; Dr Khan **cannot** see it; Dr Patel can, and acknowledges it | Two windows; try `/patients/P008` as Dr Khan → 403 |
| | (c) Trends: P003's SpO2 and HR charts with the episode marked | Patient trends tab |
| | (d) Thresholds: raise P001's SpO2 limit; only P001 is affected; the change appears in the audit log | Thresholds + audit tabs |
| | (e) Robustness: point to the "sensor errors set aside" and "dropout" counts under the charts; mention 42 automatic tests | Patient trends caption, `pytest` output |
| 7–9 | **Results:** recall for Critical 0.948 / 0.906 / 0.953 on three test sets; the threshold trade-off; fairness; the honest limitation (labels from a rule, ICU vs home) | `figures/confusion_matrices.png`, `figures/threshold_tradeoff.png` |
| 9–10 | **Ethics and next steps:** UK GDPR and data minimisation (location only in emergencies), SpO2 bias in darker skin, alarm fatigue, not a medical device; next: real home wearable data, per-device keys, PostgreSQL | One slide |

## Questions to prepare for (and short answers)
- **Why this model?** Only gradient boosting reached recall ≥ 0.90 on unseen patients, another hospital and another database; it is also 0.24 MB and fast.
- **Why not just accuracy?** Critical is 0.6% of readings: "always Normal" is 91% accurate and finds no Critical at all.
- **Why this edge/cloud split?** Measured: cloud-only never warned the patient during 30 minutes without signal and lost 30 readings; edge-only gives no history or trends.
- **What happens when the network drops?** The phone keeps every reading, alarms the patient itself for low SpO2, and sends everything (with location only if urgent) when the signal returns; late readings are stored in the right order and duplicates ignored.
- **How do you know an alert is not missed?** Recall for Critical on three test sets, plus tests T3, T7–T10; but the labels are from a rule, so I also checked real sepsis outcomes and say the link is weaker.
- **Is any real patient data used?** No: open, de-identified datasets under CC BY 4.0 and ODbL for training, and simulated patients in the live system.
