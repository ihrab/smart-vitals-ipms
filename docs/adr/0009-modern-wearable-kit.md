# ADR 9: The modern community wearable kit (watch + BP bracelet + glucose sensor)

**Status:** accepted
**Date:** 17 November 2026

## Context
ADR 6 judged community patients on heart rate and SpO2 only, because that is what a smartwatch measured. By late
2026 consumer and medical wearables measure much more (checked 17 Nov 2026):
- smartwatches: breathing rate at rest, a skin-temperature trend, irregular-rhythm notifications and on-demand ECG
  (Apple, Samsung, Google, Garmin); Apple's hypertension notifications were FDA-cleared in September 2025;
- a **cuffless BP bracelet** (Hilo, formerly Aktiia) is CE-marked as a class IIa medical device for adults and
  FDA-cleared for over-the-counter use; it measures while the wearer is still, several times a day;
- **continuous glucose sensors** (e.g. Dexcom G7, used in the NHS) send glucose every 5 minutes through the phone.
So the five vital signs in the brief can now be covered for community patients, except core temperature (a watch
measures skin temperature, which is a trend, not a fever reading).

## Options considered
1. Keep the watch score (HR + SpO2) for everyone
2. Add every new measurement to the score (HR, SpO2, breathing rate, BP)
3. Give each patient the add-ons their condition needs, and score only what can be validated

## Decision
Option 3 (`src/devices.py`):
- **Everyone** in the community wears a smartwatch or fitness band. **High blood pressure or heart failure** adds a
  BP bracelet; **diabetes** adds a glucose sensor. Ward patients keep the bedside monitor.
- **Score:** NEWS2 points of heart rate + SpO2 (flag at 4), plus systolic BP when a bracelet reading from the last
  4 hours exists (then flag at 5). Thresholds were chosen on validation patients only.
- **Breathing rate, skin temperature and rhythm** are stored, shown and named in the alert ("breathing 26/min"),
  but **not scored**: see the evidence. An irregular rhythm is a reason to review, not to page.
- **Glucose** from the sensor triggers the diabetic patient's own low-glucose limit (70 mg/dL, ADA level 1, set at
  enrolment), as on the ward.

## Evidence
`experiments/watch_model.py` → `docs/results/watch_model.md`, same patients, split and reference labels as the
model (ADR 1). Rebuilding the dataset with the breathing-rate column was checked to leave every label and model
column identical.

| Kit (test patients) | Critical caught: hospital A / B / eICU | Flags that needed attention |
|---|---|---|
| watch, HR + SpO2 >= 4 | 69% / 65% / 83% | 87–89% |
| **watch + BP bracelet >= 5** | **84% / 91% / 96%** | **100%** |
| watch + breathing rate >= 6 | 46% / 48% / 60% | 67–73% |
| watch + breathing + bracelet >= 7 | 74% / 71% / 89% | 81–88% |
| bedside monitor, full model | 95% / 91% / 95% | 99–100% |

A bracelet brings community patients close to the bedside monitor. Breathing rate lowers performance **against
these labels**, which were built without it: ICU patients often breathe fast without being labelled unwell. The
data therefore cannot show a benefit, so it is not claimed. In NEWS2 breathing rate is a core parameter, and a
deployment should validate it on outcome labels that include it.

## Consequences
- More devices per patient: more cost, charging and data, and more ways to lose a signal (the phone still buffers).
- BP from a cuffless bracelet is calibrated with a cuff and is less precise than a clinic reading; the alert asks
  the clinician to confirm.
- The kit is chosen per condition, which keeps the burden on healthy patients low (data minimisation, ADR 6).
