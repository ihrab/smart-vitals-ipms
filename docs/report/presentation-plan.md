# Presentation and demonstration plan (Output 6, LO4)

Ten minutes, live. Rehearse with a timer at least three times, and **record a backup video of the demo** in case something fails on the day.

## Before the session (10 minutes earlier)
1. Fresh data: `python -m app.seed` (on a new database) then start the API: `uvicorn app.main:app --host 127.0.0.1 --port 8000` (or `docker compose up`).
2. Start the feed: `python -m simulator.run --hours 6 --speed 6 --demo 18`: 6 calm hours of history, then live readings every 10 s; P003's emergency starts about 3 minutes later (18 ticks), so start it just before the demo section.
3. Dashboard: `streamlit run dashboard/app.py` → log in as Dr Khan in one browser window and Dr Patel in a private window. On the Patients page choose the **1 h** range, so the live readings fill the charts.
4. With the feed running beforehand instead, use `--demo 60` and time it so the emergency starts during minute 3-4.

## The ten minutes

| Min | What | Show |
|---|---|---|
| 0–1 | **Problem:** MedLink's patients with chronic conditions, monitored 24/7 anywhere; the system in one sentence | Title slide |
| 1–3 | **Architecture and two key decisions:** split edge/cloud (ADR 2) and the model choice (ADR 1) | `docs/architecture.png`; the edge-vs-cloud table: cloud-only never warned the patient without signal |
| 3–7 | **Live demo** (data arriving: the green **Live** dot, readings measured seconds ago; every patient Stable) | Patients page |
| | (a) P003 (COPD) deteriorates **with no signal**: the terminal shows *PHONE ALARM ... no signal: buffered*; when the signal returns, P003 turns red in Dr Khan's list and the alert appears with the reason; acknowledge it | Terminal + Patients page |
| | (b) Devices and access control: P003 wears a smartwatch, so the page shows only heart rate and oxygen, and the alert says *please confirm*; Dr Ahmed's ward patients show every vital sign. Dr Patel sees only P006-P010 and **not** P003's alert; asking the API for P003 as Dr Patel is refused and shows up in the activity log | Two windows; `/patients/P003` as Dr Patel → 403 |
| | (c) Trends: P003's oxygen falling through the dashed 88% limit, HR rising; dots mark the readings that need attention | Patients page, P003 |
| | (d) Limits: open "Alert limits for this patient" on P001, raise the SpO2 limit; only P001 is affected; the change appears in the activity log | Patients page + Activity log |
| | (e) Accuracy: 95% / 91% / 95% of Critical readings caught on three test sets, the confusion matrix, and the live check on the readings just received; mention 52 automatic tests | Accuracy page, `pytest` output |
| 7–9 | **Results:** recall for Critical 0.948 / 0.906 / 0.953 on three test sets; the threshold trade-off; fairness; the honest limitation (labels from a rule, ICU vs home) | `figures/confusion_matrices.png`, `figures/threshold_tradeoff.png` |
| 9–10 | **Ethics and next steps:** UK GDPR and data minimisation (location only in emergencies), SpO2 bias in darker skin, alarm fatigue, not a medical device; next: real home wearable data, per-device keys, PostgreSQL | One slide |

## Questions to prepare for (and short answers)
- **Why this model?** Only gradient boosting reached recall ≥ 0.90 on unseen patients, another hospital and another database; it is also 0.24 MB and fast.
- **Why not just accuracy?** Critical is 0.6% of readings: "always Normal" is 91% accurate and finds no Critical at all.
- **Why this edge/cloud split?** Measured: cloud-only never warned the patient during 30 minutes without signal and lost 30 readings; edge-only gives no history or trends.
- **What happens when the network drops?** The phone keeps every reading, alarms the patient itself for low SpO2, and sends everything (with location only if urgent) when the signal returns; late readings are stored in the right order and duplicates ignored.
- **How do you know an alert is not missed?** Recall for Critical on three test sets, plus tests T3, T7–T10; but the labels are from a rule, so I also checked real sepsis outcomes and say the link is weaker.
- **Is any real patient data used?** No: open, de-identified datasets under CC BY 4.0 and ODbL for training, and simulated patients in the live system.
