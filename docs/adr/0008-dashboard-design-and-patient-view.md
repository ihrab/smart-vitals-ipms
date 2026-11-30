# ADR 8: Dashboard design ("who needs me now") and a patient-facing view

**Status:** accepted; on 30 Nov 2026 the made-up names were replaced by letter labels (Patient A to M) at the client's request; the patient view was removed on 17 Nov 2026 (the client does not need a patient portal), and the dashboard is being replaced by the web portal in ADR 10
**Date:** 16 November 2026

## Context
The first dashboard showed every patient in a list with equal weight, plus tabs. With 5–13 patients per clinician
that works, but in a live clinical setting the brief asks for a system that is "easy for clinicians to use": the one
patient who needs attention must stand out at once, and everyone else must stay quiet (alarm fatigue, ADR 4).
R5 also allows a patient-facing view that "must show only that patient's own data".

## Options considered
- Keep the list + detail layout, light theme
- A "command centre" grid: every patient as a busy tile with charts (tried as a mockup: too cluttered)
- **Attention first**, in the style of wearable health apps (Whoop, Oura): one large card per patient who needs the
  clinician now, with a score ring, the two key numbers and the reason; every other patient as a small calm card

## Decision
- **Overview = "Needs your attention" + "Everyone else".** A patient moves to the top when they have an open alert,
  a Warning or Critical latest reading, or "No oxygen data" (ADR 7). The ring shows the early-warning score of the
  latest reading (NEWS2 points), the colour always comes with a word (Alert, Keep an eye, Stable, No signal, No
  oxygen data), so the meaning never depends on colour alone. Acknowledge is on the card itself.
- **Dark, calm theme:** near-black background, one typeface (Manrope), big thin numbers, no borders. Oxygen is
  coloured against the patient's **own target** (e.g. 88% for COPD), the same rule the alerts use.
- **Made-up names** next to the IDs: a clinician calls a person, not "P003".
- **Patient view:** a patient logs in (`/auth/patient-login`) and sees a plain-language status ("All looks
  normal" / "Your care team has been alerted ... if you feel very unwell, call 999" / "No recent readings: check
  your watch"), their latest values and their last 24 hours. It does not show risk scores or the model's
  probability, which need a clinician to interpret. Patient sessions are separate from clinician sessions, so a
  patient token cannot open any clinician endpoint.

## Evidence
- `tests/test_patient_view.py` (5 tests): own data only; tokens cannot cross between the two roles; the patient is
  told when the care team was alerted; wrong passwords refused and audited; names and latest values in the list.
- Checked in a private preview copy (own data, own test password) with the scripted demo emergency: the patient
  moved to the top within one refresh, with ring, numbers, reason and Acknowledge; the other four stayed calm.

## Consequences
- The overview needs a few more values from the API (`latest_heart_rate`, `latest_spo2`, `latest_score`,
  `latest_activity`, `spo2_target`), computed per patient on each refresh: fine for tens of patients per clinician,
  a deployment with hundreds would cache them.
- Streamlit limits how far the look can go (e.g. no true push updates, ADR 7); a production front end would be a
  separate web app on the same API.
- The patient view raises its own duties: plain language, no alarming numbers without context, and a clear
  "call 999" route, because the system is not an emergency service.
