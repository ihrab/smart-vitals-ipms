# ADR 4: One alert per episode, explained, escalated, with per-patient limits

**Status:** accepted
**Date:** 9 November 2026

## Context
A Critical reading must alert the assigned clinician with patient ID, vitals and timestamp (R4), without false or missing alerts (R9). With readings every minute, a single deterioration produces dozens of Critical readings; alerting on each would bury clinicians in alarms, and alarm fatigue is a recognised patient-safety hazard (Sendelbach and Funk, 2013). Some patients have a different "normal" (e.g. COPD), so clinicians need per-patient limits (R10).

## Options considered
- One alert per Critical reading
- One alert per episode (merge Critical readings within 30 minutes)
- Alerts only from fixed thresholds, without the model

## Decision
In `app/monitor.py`:
- **One alert per episode:** a Critical reading within 30 minutes of an open alert is added to it (`readings_in_episode`).
- **Explained:** each alert lists the vitals and their NEWS2 points plus the model's deterioration risk, e.g. *"SpO2 86 % (+3), HR 138 bpm (+3), SBP 86 mmHg (+3); deterioration risk 99%"*.
- **Escalated:** an alert not acknowledged after 10 minutes is shown as escalated.
- **Context:** a high heart rate during exercise, with every other vital normal, does not alert.
- **Per-patient limits (R10):** a breach of a clinician's limit alerts for that patient only; a lower SpO2 limit also tells the model the patient's target is lower (like NEWS2 Scale 2). Diabetic patients start with a glucose limit of 70 mg/dL and COPD patients with an SpO2 target of 88%.
- **Sources:** model, clinician threshold, or the phone's own urgent alarm (edge).

## Evidence
`tests/test_api.py`: five Critical readings in a row give one alert with `readings_in_episode = 5`, and a new episode two hours later gives a second alert; escalation after 10 minutes; acknowledgement only by the assigned clinician (403 otherwise); a limit for P001 changes alerts for P001 but not P002 (T11); a COPD patient at 89% SpO2 with an 88% target stays Normal. The demo day (6 patients, 6 hours, 2,160 readings) is calm: no Critical readings and no alerts; the only Warning readings are a patient exercising, which the exercise rule keeps from alerting. In the live demo, P003's COPD emergency produced **one** alert from the clinician's SpO2 limit, and the next 17 low readings were added to it (`readings_in_episode = 18`) instead of raising 18 alarms. (An earlier 12-patient run with random episodes gave 6 alerts from 34 Critical readings.)

## Consequences
- **Better:** each deterioration produces one actionable, explained alert; patients with a different normal stop raising constant warnings.
- **Worse:** a second, different problem in the same 30-minute window joins the first alert; the reason text shows the first cause only. Future work: separate episodes by cause.
- **Worse:** the 30-minute and 10-minute values are my assumptions (A11); a clinical team would tune them.

## Update 17 Nov 2026: acknowledged episodes
Found while reviewing the portal: after a clinician acknowledged an alert, the next worrying reading of the same
ongoing episode raised a **new** alert, because only *open* alerts collected an episode's readings. Now an episode is
an alert plus every worrying reading that follows within 30 minutes, open or acknowledged, and it lasts as long as
worrying readings keep coming (`alerts.last_reading_at`). After acknowledgement the clinician is not paged again for
the same problem; if it is still going **one hour** after acknowledgement, one reminder alert is sent ("Still abnormal
1 hour after this alert was acknowledged"). Tests: `test_acknowledged_episode_is_not_paged_again_until_an_hour_later`,
`test_an_episode_lasts_while_worrying_readings_keep_coming`.
