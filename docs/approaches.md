# Comparing approaches (Output 1, LO1)

Three comparisons, each with my own measurements first. Sources are in `docs/report/references.md`.

## Comparison 1: which model?

Trained on 2,560 patients from hospital system A (Challenge 2019); settings chosen on 640 validation patients; tested on 800 **unseen** patients (A), on 4,000 patients from **another hospital system** (B) and on 2,374 ICU stays from **another database** (eICU). Source: `notebooks/02_model_comparison.ipynb`, `experiments/external_eicu.py`.

| Criterion | Baseline (always Normal) | Logistic regression | Random forest | **Gradient boosting (chosen)** |
|---|---|---|---|---|
| Recall for Critical, unseen patients (A), default | 0.000 | 0.751 | 0.532 | 0.844 |
| Precision for Critical (A), default | 0.000 | 0.233 | 0.948 | 0.918 |
| F1 macro (A), default | 0.317 | 0.528 | 0.880 | 0.954 |
| **With the alert threshold tuned (P(Critical) ≥ 0.25)** | – | – | – | **recall 0.948 (A), 0.906 (B), 0.953 (eICU)** |
| Precision for Critical, tuned | – | – | – | 0.816 (A), 0.750 (B), 0.698 (eICU) |
| Healthy (Normal) readings called Critical | 0 | 0.18 per 100 | 0 per 100 | ~0 per 100 (false Criticals are almost all borderline Warnings) |
| Can a clinician see why? | – | Yes: coefficients | Partly: feature importance | Partly: permutation importance; each alert also lists the NEWS2 points behind it |
| Size / speed (could it run on the edge?) | – | tiny, 3.5 ms per 1,000 | 9.3 MB, 54 ms per 1,000 | **0.24 MB, 5 ms per 1,000** |

**Decision and justification.** Gradient boosting is the only model that reaches the target (recall for Critical ≥ 0.90) on unseen patients, on another hospital system and on another database, while keeping precision at 0.70–0.82 and almost never calling a healthy reading Critical. It is also 39 times smaller and 10 times faster than the forest. The random forest looks excellent on accuracy (0.993) but misses almost half of Critical readings: the clearest proof that accuracy is the wrong measure when danger is rare (0.6% of readings). Logistic regression catches more than the forest but raises about three false Criticals for every real one (precision 0.233), because a reading can be dangerous for opposite reasons (too high or too low), which a straight line cannot separate.

**What the threshold costs.** Lowering the alert threshold from 0.5 to 0.25 raises recall from 0.864 to 0.905 on validation patients, but precision falls from 0.888 to 0.751: about one in four Critical alerts is a reading the rule calls Warning. This is the safety vs alarm-fatigue tension; alarm fatigue is then reduced by one-alert-per-episode (see ADR 4).

**Limits of this comparison.** The labels come from a rule, so a near-perfect score partly means the model re-learnt the rule; its most important inputs are current SBP, SpO2 and HR, and the trend columns add almost nothing. On real outcomes the signal is weaker: 14.1% of test patients who developed sepsis received a Critical alert, against 9.5% of those who did not.

## Comparison 2: where does the processing happen?

The same 6-hour day for the 13 demo patients (4,680 readings) through three designs; P003 (smartwatch, COPD) has an emergency while P003 has **no signal for 30 minutes**, and P006 (smartwatch) a sepsis-like deterioration with signal. Source: `experiments/edge_vs_cloud.py`, `docs/results/edge_vs_cloud.md`.

| Criterion | Cloud only | Edge only (phone decides) | **Split (my design)** |
|---|---|---|---|
| COPD emergency, no signal: patient warned | **never** | after 13 min | **after 12 min** |
| Same: clinician alerted | 35 min (when signal returns) | 35 min | 35 min |
| Sepsis-like (watch only), with signal: clinician alerted | **13 min** | **never** | **13 min** |
| Readings lost when the signal drops (R9) | **30** | 0 | **0** |
| Radio messages from the phones (battery, energy) | 4,650 | **313** | 1,098 (−76% vs cloud) |
| Raw readings in the cloud (privacy cost; trends for the dashboard, R8) | 4,650 | **0: no trends, no history** | 4,680 |
| Ease of updating the model | Easy: one place | Hard: every phone | Easy for the model; the phone rule changes rarely |

**Decision and justification.** The split design is the only one that warns the patient with no signal **and** gives the clinician full history and trends (R6, R8). Cloud-only is simplest but silent exactly when it matters most and loses readings. Edge-only is the most private and the most economical, but it never alerted the clinician about the sepsis-like patient (from a watch, one reading never scores Critical on the phone's rule; the cloud's watch score caught two worrying readings in a row), it gives clinicians no history and it puts the model on every phone. I keep the cloud model for decisions that need history and the phone for one urgent, simple rule.

**What I would change next.** In the split design the phone did not warn the sepsis-like patient themself (its urgent rule only covers low oxygen): a Warning-level notification on the phone when two vitals are red, or prompting a cuff check when HR and temperature rise, would close that gap.

## Comparison 3: how to decide for patients who only wear a watch?

Most MedLink patients wear only a smartwatch or fitness band: heart rate and SpO2, no blood pressure, temperature or glucose. Same test patients and labels as comparison 1 (the labels use **all** vital signs, so this measures what a watch can really see). *Hours flagged* is the alarm load. Source: `experiments/watch_model.py`, `docs/results/watch_model.md`.

| Unseen patients (A) | Critical hours caught | Flags that were Critical | Flags that needed attention | Hours flagged |
|---|---|---|---|---|
| Full model, every vital sign (bedside monitor), for reference | 0.948 | 0.816 | 1.000 | 0.7% |
| 1. Full model, watch values only | **0.000** | – | – | 0% |
| 2. Watch model (gradient boosting on watch values, same alarm load) | 0.590 | 0.196 | 0.887 | 1.8% |
| **3. Watch score ≥ 4 (chosen)** | **0.688** | **0.208** | **0.888** | 1.9% |

The watch score also beat the watch model on hospital B (0.647 vs 0.598) and eICU (0.833 vs 0.798).

**Decision and justification.** The full model must not be used for watch patients: given watch values only it catches nothing, because it relies on blood pressure and temperature. A model trained on watch values does no better than the simple watch score at the same alarm load, so the score is used: it needs no training, every alert is explained in NEWS2 points, and it runs anywhere. Because a watch cannot confirm Critical, the alert is "possible deterioration, please confirm" and needs **two** worrying readings in a row (the watch re-checks SpO2 every minute after a low value, so a real emergency is confirmed within minutes).

**Limits.** A watch alone misses about a third of Critical hours (deterioration that shows mainly in blood pressure or temperature, e.g. early sepsis). Recommendation: a Bluetooth BP cuff or thermometer for high-risk patients, used when the system asks for a check.

