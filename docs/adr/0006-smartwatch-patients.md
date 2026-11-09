# ADR 6: Smartwatch-first monitoring, with a watch score for community patients

**Status:** accepted
**Date:** 9 November 2026

## Context
MedLink's patients are mostly not in hospital. They are at home, at work, commuting or out, and the only device most of them will wear all day is a **smartwatch or fitness band**. Those measure heart rate continuously but SpO2 only now and then (to save battery), and no blood pressure, core temperature or glucose. A few patients are on a hospital ward with a bedside monitor that measures everything. The model (ADR 1) was trained and tested with every vital sign, so I had to check what it can do with watch data only (R2, R3, R9).

## Options considered
- Use the same model for everyone, with the missing vital signs left empty
- Train a second model on watch values only (heart rate, SpO2 and their trends)
- A watch score: NEWS2 points of heart rate + SpO2, alert at 4 or more on two readings in a row
- Give every patient a BP cuff and thermometer as well

## Decision
- **Device profiles** (`src/devices.py`): smartwatch (HR every minute, SpO2 every 10 min), fitness band (SpO2 every 30 min), hospital monitor (everything; BP and temperature hourly). Each patient has a device (`patients.device`).
- **Adaptive re-check on the watch:** a low SpO2 value, or a racing heart at rest, makes the watch measure SpO2 every minute for 15 minutes. This saves battery on normal days and confirms an emergency within minutes. It also feeds the phone's urgent rule (three low values in a row).
- **Hospital monitor patients:** the model, as before.
- **Watch patients:** the watch score. A score of 4+ on two readings in a row raises an alert worded *"Possible deterioration (watch only) ... please confirm"*. A watch reading is never called Critical, because a watch cannot see blood pressure or temperature.
- **Privacy:** the phone never sends where the patient is (home, work). It sends only the activity (resting, working, walking), which explains a raised heart rate (A17).

## Evidence
`experiments/watch_model.py` (`docs/results/watch_model.md`), on the same unseen patients as ADR 1. The labels use all vital signs:
- full model, watch values only: **0%** of Critical hours caught (it relies on BP and temperature)
- watch model at the same alarm load: 59% caught, 89% of flags needed attention
- **watch score ≥ 4: 69% caught, 89% of flags needed attention**, 1.9% of hours flagged. It was also better on hospital B (65% vs 60%) and eICU (83% vs 80%).

In `experiments/edge_vs_cloud.py` (13 patients), the sepsis-like deterioration of a smartwatch patient was alerted after 13 minutes by the cloud's watch score. The phone-only design never alerted the clinician.

Tests: `tests/test_wearable.py` checks what each device sends, the re-check, charging and routines. `tests/test_api.py` checks that two worrying watch readings in a row alert, that one does not, and that a watch reading is never called Critical.

## Consequences
- **Better:** the system fits the people MedLink wants to reach, with nothing extra to wear. Alerts from a watch are honest about what is known, and each one is explained in NEWS2 points.
- **Worse:** a watch alone misses about a third of Critical hours (deterioration that shows mainly in blood pressure or temperature, e.g. early sepsis), and community patients' glucose is not monitored.
- **Future work:** ask high-risk patients to take a cuff or thermometer reading when the watch score rises, and check the watch score on real home wearable data.
