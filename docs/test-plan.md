# Test plan (Output 4)

Every requirement has at least one test. Automatic tests run with `pytest` (95 passing: `docs/results/test_run.md`). Rows marked **manual** need a screenshot for the report.

| ID | Requirement | What I do | Expected | Result and evidence | Pass? |
|---|---|---|---|---|---|
| T1 | R2 | Send 10 minutes of readings for 10 patients | 100 readings stored | 100 stored (`test_T1_readings_from_ten_patients_are_all_stored`). Simulator: 13 patients over 6 h (smartwatch, fitness band and bedside monitor), all stored | ✅ |
| T2 | R3 | Notebook 02 on unseen patients | Recall for Critical ≥ 0.90 | 0.948 unseen patients, 0.906 other hospital, 0.953 eICU (`docs/results/model_comparison.md`, `external_eicu.md`, `figures/confusion_matrices.png`) | ✅ |
| T3 | R4 | Send one Critical reading for P001 | One alert to P001's clinician, with patient ID, vitals and timestamp | Alert for Community clinician 1 only, with vitals, measured time and reason (`test_T3_...`) | ✅ |
| T4 | R5 | Community clinician 2 asks for Community clinician 1's patient | Refused (HTTP 403) | 403 on patient, readings, alerts and thresholds; 401 with no token or a wrong password (`test_T4_...`) | ✅ |
| T5 | R6 | Send P001's readings out of order, then ask for history | All readings in time order | In measured-time order (`test_T5_...`) | ✅ |
| T6 | R8 | Open P003 in the doctor's portal (**manual**) | A trend chart for each measurement the patient's kit sends | Monitoring history shows one measurement at a time (Oxygen, Heart rate, Breathing, Skin temp for P003's watch) over 6 h, 24 h or 3 days, with the patient's usual value, personal limit and alerts marked; gaps stay gaps. Screenshot (10 Dec 2026): `docs/results/screenshots/portal_patient_history.png`. The first check, on the earlier Streamlit dashboard, is kept as `T6_trends_P003.png` | ✅ |
| T7 | R9 | A reading with every vital missing (sensor dropout) | No crash, no false alert | Status "Unknown", no alert (`test_T7_...`) | ✅ |
| T8 | R9 | A Critical reading arrives 5 minutes late | Stored in the right time order, no duplicate alert | Stored before the earlier-arriving one; one alert (`test_T8_...`) | ✅ |
| T9 | R9 | Heart rate 250 arrives | Flagged as a sensor error, no Critical alert | `sensor_error = heart_rate=250.0`, no alert (`test_T9_...`); phone also sets it aside (`test_duplicate_and_impossible_values`) | ✅ |
| T10 | R9 | The same message arrives twice | One alert only | Second copy "duplicate ignored"; 1 reading, 1 alert (`test_T10_...`). Simulator: 89 resends ignored | ✅ |
| T11 | R10 | Set SpO2 limit 94 for P001 only | Alerts change for P001, not for other patients | P001 alerts at 93%; P002 does not; Community clinician 2 cannot change it (403) (`test_T11_...`) | ✅ |
| T12 | R11 | `docker compose up --build` on a clean machine (**manual**) | All services start; the API answers | Re-run 10 Dec 2026 on a fresh copy from GitHub, built with no cache: api healthy, portal and simulator running, log-in through the portal works, readings stored, and all 95 tests pass in the new image (first run 10 Nov 2026); evidence `docs/results/docker_run.md` | ✅ |

## Extra tests (beyond the plan)

| Test | What it proves |
|---|---|
| `test_one_alert_per_episode_then_a_new_episode` | Alarm-fatigue control: 5 Critical readings → 1 alert; 2 h later → a new alert |
| `test_acknowledge_and_escalation` | Escalation after 10 minutes; only the assigned clinician can acknowledge |
| `test_copd_target_spo2_is_respected` | A COPD patient on target (89%, target 88%) is Normal |
| `test_location_only_kept_with_critical_alerts` | Location stored only with a Critical alert, never with readings |
| `test_every_access_is_audited` | Views and refused access are written to the audit log |
| `tests/test_gateway.py` (8 tests) | Phone: batching, buffering with no signal, alarm with no signal, one alarm per episode, location only when urgent, red readings sent at once, duplicates and impossible values, frozen sensor |
| `test_watch_alert_needs_two_worrying_readings_in_a_row`, `test_one_worrying_watch_reading_then_normal_does_not_alert` | Watch patients: an alert needs a watch score of 4+ twice in a row, and says "please confirm" (ADR 6) |
| `test_watch_patient_is_never_called_critical_without_bp_and_temperature`, `test_each_patient_has_a_device` | A watch reading is judged by the watch score, not the model; every patient has a device |
| `tests/test_wearable.py` (6 tests) | Each device sends only what it can measure; SpO2 re-checked every minute when low; smartwatch off charging; home/work routine |
| `experiments/watch_model.py` | What a watch alone can detect: full model vs watch model vs watch score (`docs/results/watch_model.md`) |
| `tests/test_contract.py` (10 tests) | The seams (ADR 7): the adapter renames `SpO2` and converts mmol/L glucose; an unknown field is rejected loudly and nothing is half-stored; one bad reading does not block a batch; **end to end**, an app-2.0 reading from the phone reaches the clinician's history with SpO2 86.7; a limit change needs a reason and a possible value; the patient list reports when oxygen was last measured |
| `tests/test_security.py` (6 tests) | Week 10 security and trust (ADR 11): a phone can only send its own patient's readings; borrowed or made-up keys refused and audited; a one-byte change to the model file stops the API; passwords salted and slow (600,000 rounds); the NEWS2 safety net alerts when blood pressure is missing and stays quiet when calm |
| `experiments/trust_scorecard.py` | Recall for Critical by age and sex, and with SpO2, blood pressure or temperature missing, with and without the safety net (`docs/results/trust_scorecard.md`) |
| `experiments/carbon.py` | Carbon per patient-day (SCI), measured processing time and radio messages (`docs/results/carbon.md`) |
| `tests/test_portal.py` (9 tests) | Doctor's portal (ADR 10): patient states (incl. no signal, no oxygen data, irregular rhythm; exercise not flagged), changes from the patient's own usual, sparkline gaps, charging and signal-loss events (readings the phone kept), the board shows only my patients, the story is one timeline and a view is audited once, the portal is served with a strict security policy |
| `test_acknowledged_episode_is_not_paged_again_until_an_hour_later`, `test_an_episode_lasts_while_worrying_readings_keep_coming` | Alarm fatigue after Acknowledge (ADR 4 update): the same episode is not paged again; still abnormal an hour later = one reminder |
| `tests/test_kit.py` (7 tests) | Modern community kit (ADR 9): add-ons follow the conditions; a BP-bracelet patient is scored with blood pressure (kept for 4 hours) and flagged at 5, a watch-only patient at 4; breathing rate, skin temperature and rhythm are stored and named in the alert but never scored; an impossible breathing rate is a sensor error; each device reports only what it measures |
| `tests/test_feed.py` (3 tests) | The feed tells the truth about time: a restart never stores a minute twice; one reading per patient per minute stamped with its minute; the demo emergency develops within minutes in real time |
| `tests/test_news2.py` (9 tests) | The labelling rule follows the NEWS2 bands; missing vitals never alert |
| `tests/test_features.py` (5 tests) | The live system builds the same columns the model was trained on |
| `experiments/edge_vs_cloud.py` | Edge vs cloud vs split measured on the same day (`docs/results/edge_vs_cloud.md`) |
