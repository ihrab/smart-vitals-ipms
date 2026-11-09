# Data card

**No real patient data is used** (brief, requirement 7). Two kinds of data, for two different jobs.

## 1. Training and testing the model: open, de-identified ICU datasets

| | PhysioNet/CinC Challenge 2019 | eICU Collaborative Research Database Demo v2.0.1 |
|---|---|---|
| **Used for** | Training, validation and test (hospital A); external test (hospital B) | Third external test; realism check; how common the risk-group conditions are |
| **Licence and attribution** | CC BY 4.0 (Reyna et al., 2020; Goldberger et al., 2000) | Open Database License 1.0 (Pollard et al., 2018; Johnson et al., 2021) |
| **Access** | Open access on PhysioNet, no credentialing | Open access on PhysioNet, no credentialing |
| **What we took** | 4,000 patients from each of the two public hospital systems (A, B): hourly HR, SpO2, temperature, systolic/diastolic BP, glucose, age, sex, sepsis label | `vitalPeriodic`, `vitalAperiodic` (cuff BP), `lab` (glucose), `pastHistory`, `patient` |
| **Rows after cleaning** | A: 150,768 hourly readings from 4,000 patients; B: 143,418 from 4,000 | 139,442 hourly readings from 2,374 ICU stays |
| **Where it is stored** | `data/raw/` and `data/processed/`, both in `.gitignore`: never committed. Rebuild with `scripts/download_data.py` then `scripts/build_dataset.py` | same |

**How readings are prepared** (`src/data_prep.py`, chained like the Week 5 pipeline):
1. impossible values (e.g. HR outside 25–240, SpO2 below 50) become missing: sensor errors, not patients;
2. the last known value is carried forward for a short time (HR and SpO2 2 h, BP 4 h, temperature 6 h, glucose 8 h), because not every vital is measured every hour;
3. trend columns: change since the previous hour and the average of the last 3 hours, for HR, SpO2 and systolic BP;
4. the label.

**How labels are made** (`src/news2.py`, tested in `tests/test_news2.py`): a points rule based on NEWS2 (Royal College of Physicians, 2017). Pulse, SpO2 (scale 1), systolic BP and temperature use the NEWS2 bands. Respiration rate and consciousness are left out (a wearable cannot measure them reliably) and room air is assumed. Glucose is added for diabetic patients using the ADA hypoglycaemia levels (< 70 and < 54 mg/dL; ElSayed et al., 2023). **Critical** = total ≥ 7 (NEWS2 "high"); **Warning** = total 5–6 or 3 points in any one vital ("medium" / urgent review); **Normal** otherwise. A missing vital scores 0, so a dropout can never cause an alert.

| Label share | Normal | Warning | Critical |
|---|---|---|---|
| Hospital A | 90.7% | 8.7% | 0.6% |
| Hospital B | 90.2% | 9.3% | 0.5% |

Missing values are common and realistic: temperature is missing in about 66% of hours and glucose in about 80% (ICU staff measure them less often).

## 2. Live monitoring: my own simulator

`simulator/` plays a 24/7 "day in the life" for each of the 13 demo patients (`app/seed.py`, invented: no real people), as their device would send it (`src/devices.py`):

| Device it stands in for | What | How often |
|---|---|---|
| Smartwatch (6 community patients) | heart rate, movement (activity) | every minute |
| | SpO2 | every 10 minutes; every minute for 15 minutes after a low value (adaptive re-check) |
| | (off for 30 minutes each morning to charge) | nothing sent |
| Fitness band (4 community patients) | heart rate, movement | every minute |
| | SpO2 | every 30 minutes (adaptive re-check as above) |
| Hospital bedside monitor (3 ward patients) | heart rate, SpO2 | every minute |
| | blood pressure, temperature | hourly (BP every 15 minutes during an emergency) |
| | glucose (diabetic patients) | every 4 hours |

Each patient's normal values come from their conditions (e.g. COPD: SpO2 about 92.5%; hypertension: systolic about 142 mmHg). Daily routine: **workers** sleep 23:00–07:00, commute 08:00–09:00 and 17:30–18:30 and work 09:00–17:30 on weekdays (three also exercise 19:00–19:30); **retired** patients rest at home with two walks a day; **inpatients** stay on the ward. The body is simulated in full, but each device only reports what it can measure. The 6-hour history is a calm day; deterioration episodes (COPD exacerbation, sepsis-like, hypoglycaemia, fast arrhythmia) ramp in over 15 minutes and are started by `--demo` and the experiments.

**Problems built in on purpose to test R9:** dropouts (1% of HR and SpO2 values missing; 8% for a watch while walking or exercising: motion), impossible values (0.2%: HR 0 or 300), a frozen watch (in `tests/test_gateway.py`: 10 identical readings), no signal (every community patient once, 15–30 minutes, e.g. on the Underground), messages sent twice (2% of batches, a lost acknowledgement) and late delivery (everything buffered during no signal).

## Columns (live system and model)

| Column | Meaning | Units | Notes |
|---|---|---|---|
| heart_rate | Heart rate | bpm | |
| spo2 | Blood oxygen saturation | % | |
| systolic_bp / diastolic_bp | Blood pressure | mmHg | cuff, a few times a day at home |
| temperature | Body (skin) temperature | °C | |
| glucose | Blood glucose | mg/dL | diabetic patients only |
| hr_change, spo2_change, sbp_change | Change since about one hour earlier | as above | |
| hr_avg_3, spo2_avg_3, sbp_avg_3 | Average of the last 3 hours | as above | |
| status | Normal / Warning / Critical | | the label (training) or the model's decision (live) |

The patient ID, hospital, age, sex and sepsis label are **never** model inputs (age and sex are used only to check fairness).

## Known limitations
- **ICU patients are not MedLink's home patients** (domain shift): they are sicker, measured by bedside monitors, and lying in bed. The realism check (`docs/results/external_eicu.md`) shows simulated home heart rates are lower than ICU ones (median 71 vs 83 bpm).
- **The labels come from a rule**, not clinical judgement, so the model largely re-learns the rule: its most important inputs are the current SpO2, BP and HR, and the trend columns add almost nothing (`notebooks/02`). The sepsis check gives a first look at real outcomes but is weak evidence.
- **Who is missing:** respiration rate and consciousness; children; people with skin tones or wrist conditions that affect optical SpO2 (wrist SpO2 can overestimate oxygen in people with darker skin; Sjoding et al., 2020).
- The simulator is my own model of a day, not data from real wearables.
