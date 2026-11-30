# Model card — Smart Vitals early-warning decision

Following Mitchell et al. (2019). Numbers come from `docs/results/` (each produced by a script in `experiments/`).

| | |
|---|---|
| **What it does** | Flags possible deterioration in a patient's vital signs for **their own clinician**, who decides what to do. |
| **Not for** | Diagnosis; deciding treatment; patients without a wearable kit or bedside monitor; emergencies the patient can report themselves (they call 999). |
| **Decisions** | Hospital bedside monitor: gradient boosting (`models/smart_vitals_model.joblib`, 300 trees, class weights balanced), Critical when its risk is 25% or more, plus a NEWS2 safety net when SpO2 or blood pressure is missing. Community kits: NEWS2 points of heart rate + SpO2 (flag at 4), + systolic BP with a BP bracelet (flag at 5), alert on two flagged readings in a row. Every patient: their clinician's own limits (R10). |
| **Training data** | PhysioNet/CinC Challenge 2019, hospital A training patients (de-identified ICU records, CC BY 4.0). Labels from a NEWS2-based rule on all vital signs (`src/news2.py`), not clinical outcomes. |
| **Tested on** | Patients never used in training or tuning: hospital A (800 patients), hospital B (4,000) and the eICU demo database (another country's hospitals). |
| **How well** | Recall for Critical, bedside model: **95% / 91% / 95%** (precision 70–82%). Watch only: 69% / 65% / 83%. Watch + BP bracelet: **84% / 91% / 96%**, every flag needing attention. |
| **For whom** | Bedside model: 94–96% across age (under 65 / 65+) and 93–97% across sex on hospital A. Watch only is weaker for women in hospital B (58% vs 69%). |
| **Weak spots** | Missing blood pressure: the model alone catches 2% of Critical hours, **50% with the safety net**; missing SpO2: 27%, **60% with the safety net**. A watch alone misses deteriorations that show mainly in blood pressure or temperature. Breathing rate cannot be validated with these labels, so it is shown but not scored. **Skin tone was not tested**: optical SpO2 can overestimate oxygen in patients with darker skin (DHSC, 2024), so a low-normal SpO2 deserves a second look. Labels come from a rule, so the model largely re-learns NEWS2. |
| **Integrity** | The model file's SHA-256 fingerprint is in `models/smart_vitals_model.json`; the API refuses to start if the file differs. |
| **Energy** | 1.9 ms per reading for the model; about 1.15 g CO2e per patient-day for the whole system with the edge rules (`docs/results/carbon.md`). |
| **Human oversight** | Every alert shows why, the raw trend is always visible, the clinician acknowledges or changes limits (with a reason), and every action is audited. Quiet does not mean safe: "No signal" and "No oxygen data" are shown as loudly as a warning. |
