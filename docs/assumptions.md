# Assumptions log

The brief: *"You are free to make reasonable assumptions ... All assumptions must be clearly stated in your report."*

| ID | Assumption | Why it is reasonable | What changes if it is wrong |
|---|---|---|---|
| A1 | Patients wear the watch 24/7; the watch sends HR and SpO2 every minute, temperature every 5 min | Typical of current consumer smartwatches; matches my Week 6 simulation | Fewer readings mean slower alerts and more "Unknown" readings: the freshness limits in `src/features.py` would need changing |
| A2 | Blood pressure comes from a Bluetooth cuff 2–4 times a day, not the watch | Cuffless wrist BP is not yet reliable enough for clinical decisions | If a reliable continuous BP sensor were used, BP could be fresher and sepsis-like episodes caught sooner (see the edge-vs-cloud results) |
| A3 | Diabetic patients wear a CGM that sends glucose every 5 minutes | CGMs are widely used in diabetes care | Without a CGM, hypoglycaemia could only be caught at finger-prick times |
| A4 | The phone is usually with the patient; mobile signal can drop at any time | "Monitored anywhere" means travelling, the Underground, rural areas | If the phone is left behind, only the watch's own alarm would remain (future work) |
| A5 | Labels come from my NEWS2-based rule (`src/news2.py`), not clinical judgement | No real patient data is allowed and the open datasets have no Normal/Warning/Critical labels | The model mostly re-learns the rule: stated as a limitation; the sepsis check looks at a real outcome |
| A6 | Respiration rate and consciousness are left out of the score; patients breathe room air | A wrist wearable cannot measure them reliably; patients at home are usually not on oxygen | Patients on home oxygen would need NEWS2's oxygen points and a lower SpO2 target |
| A7 | ICU data is a fair starting point for training a home model | It is the open data that has all five vital signs over time | Measured: the model holds on three ICU sources, but home performance is untested on real home data (domain shift) |
| A8 | Each patient has exactly one assigned clinician | Simplest model of a MedLink caseload | Shared care would need a care-team table and team-based access rules |
| A9 | The risk group is set at enrolment from conditions and history (`src/risk.py`) | The brief says risk is "determined by their existing chronic condition(s) and clinical history" | Risk could also change over time with the readings (future work) |
| A10 | Diabetic patients start with a glucose limit of 70 mg/dL and COPD patients with an SpO2 target of 88% (`app/seed.py`), which their clinician can change | ADA hypoglycaemia level 1; NEWS2 Scale 2 for patients with chronic low oxygen | Without them, hypoglycaemia alone scores only "Warning" (no alert) and COPD patients cause constant warnings |
| A11 | One alert per episode; a new episode starts after 30 minutes without a Critical reading; escalate after 10 minutes unacknowledged | Reduces alarm fatigue while keeping a safety net | The numbers are my choice; a clinical team would set them |
| A12 | A Critical alert is raised at P(Critical) ≥ 0.25 | Chosen on validation patients as the highest threshold reaching recall ≥ 0.90 | A higher threshold gives fewer false alarms but misses more Criticals (`docs/results/figures/threshold_tradeoff.png`) |
| A13 | Location is only needed in an emergency | Responders need it then; day-to-day tracking is not needed for monitoring | Data minimisation: tracking would be a serious privacy cost |
| A14 | This is an educational prototype, not a medical device | Brief scope | A real deployment would need MHRA medical-device regulation, clinical validation and a DPIA |
