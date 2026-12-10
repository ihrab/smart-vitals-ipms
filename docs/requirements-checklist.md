# Requirements checklist

Every requirement and required output from the assessment brief, in the brief's order. The wording is a summary: **the brief is the authority.** Test IDs refer to `docs/test-plan.md`; all automatic tests are in `tests/` (95 passing, `docs/results/test_run.md`).

## The system (rules and requirements)

| ID | The brief requires | Where in my system | Test | Done |
|---|---|---|---|---|
| R1 | Patients grouped into Low, Medium and High risk, from their condition(s) and history | `src/risk.py` (rule), `app/seed.py` (13 demo patients: 10 in the community with a smartwatch or fitness band, 3 on a hospital ward; every clinician has Low, Medium and High risk), shown on the dashboard | `tests/test_risk.py` | [x] |
| R2 | Sensor readings ingested continuously for each patient through an IoT-style feed (simulation is allowed) | `simulator/` (wearable kit, 24/7) → `edge/gateway.py` (phone) → `POST /ingest` in `app/main.py` | T1 | [x] |
| R3 | A machine learning model classifies each reading (or sequence of readings) as Normal, Warning or Critical | `models/smart_vitals_model.joblib` (gradient boosting, chosen in `notebooks/02`), used in `app/monitor.py`; features from recent readings in `src/features.py` | T2, `tests/test_model.py`, `tests/test_features.py` | [x] |
| R4 | A Critical reading triggers an automated alert to the assigned clinician, with patient ID, the vitals and a timestamp | `app/monitor.py` (`ingest`, `raise_alert`), alerts tab of the dashboard | T3 | [x] |
| R5 | Data stored securely and access-controlled: clinicians see only their own patients | Phones: one key per phone, own patient only; model file fingerprint-checked (ADR 11, `tests/test_security.py`); threat model in `docs/threat-model.md`. Log-in with hashed passwords and expiring tokens (`app/security.py`); every patient endpoint checks ownership (`own_patient`, HTTP 403); dashboard uses only the API. No patient-facing view: not needed by the client (optional in R5) | T4 | [x] |
| R6 | A history of readings and alerts is kept for each patient, for trends over time | SQLite `readings` and `alerts` tables (`app/db.py`), by measured time; `/patients/{id}/readings` and `/alerts` | T5, T8 | [x] |
| R7 | Data protection and confidentiality respected (e.g. UK GDPR); no real patient data at any stage | DPIA in `docs/dpia.md`. Open de-identified datasets only (licences in `data/DATA_CARD.md`), raw data never committed; pseudonymous IDs; location only with urgent alerts; audit log; secrets in `.env` | `test_location_only_kept_with_critical_alerts`, `test_every_access_is_audited` | [x] |
| R8 | Vital-sign trends shown over time (dashboard charts) | Doctor's portal (`portal/`): monitoring history shows one measurement at a time over 6 h, 24 h or 3 days, with the patient's usual value, own limits, flagged readings and alerts marked; gaps stay gaps; vital cards show each value next to the patient's usual | T6, `tests/test_portal.py` | [x] |
| R9 | Missing, delayed or anomalous readings handled gracefully, without false or missing alerts | Phone: impossible values, duplicates, buffering, frozen sensor (`edge/gateway.py`); API: dropouts → "Unknown", late readings by measured time, duplicates by message ID, sensor errors never alert; model handles missing values; adapter + strict contract so a renamed field or a different unit is never silently dropped (`app/contract.py`, ADR 7); dashboard shows "No oxygen data" when oxygen stops arriving, and chart lines break at gaps | T7, T8, T9, T10, `tests/test_gateway.py`, `tests/test_contract.py` | [x] |
| R10 | An admin or clinician view to set alert thresholds for each patient | "Alert limits" on the portal's patient page → `PUT /patients/{id}/thresholds`; SpO2 target respected by the model (like NEWS2 Scale 2); only the patient's own clinician, with a required reason, within possible ranges; changes audited (ADR 7) | T11, `test_copd_target_spo2_is_respected`, `test_changing_a_limit_needs_a_reason_and_a_possible_value` | [x] |
| R11 | An architecture that uses emerging-technology principles (edge/cloud split, APIs, microservices, containers), with choices justified | Edge (phone) + cloud (API, model, DB) + doctor's portal, REST API, three Docker services: `api`, `portal` (nginx, never touches the database) and `simulator`, all running as non-root users (`docker-compose.yml`); ADRs 2, 3 and 10; measured in `experiments/edge_vs_cloud.py` | T12 | [x] (T12 passed 10 Nov 2026 and again on a fresh copy from GitHub on 10 Dec 2026, `docs/results/docker_run.md`) |

## What you hand in (required outputs)

| ID | The brief requires | Outcome | Where | Done |
|---|---|---|---|---|
| Output 1 | A critical evaluation of at least two approaches, justifying the choice | LO1 | `docs/approaches.md` (models; edge vs cloud vs split), ADRs 1, 2, 5 | [x] |
| Output 2 | A working IPMS: IoT-style ingestion, a trained and evaluated model, a clinician dashboard, in an appropriate architecture | LO2 | repository, demo (`docs/report/presentation-plan.md`) | [x] |
| Output 3 | The ethical, security, privacy, sustainability and societal implications, and how the design addresses them | LO3 | `docs/ethics-security-checklist.md` (with threat model) | [x] |
| Output 4 | Thorough testing, including model metrics (accuracy, precision, recall, F1, confusion matrix), with screenshots and test cases | | `docs/test-plan.md`, `docs/results/` | [x] (add dashboard screenshots before submitting) |
| Output 5 | A professional technical report with Harvard referencing | LO3, LO4 | `docs/report/` | [ ] written by me, from the outline and evidence |
| Output 6 | A 10-minute presentation and demonstration | LO4 | `docs/report/presentation-plan.md` | [ ] rehearse 3 times |
