# ADR 1: Gradient boosting with a tuned Critical threshold classifies each reading

**Status:** accepted
**Date:** 9 November 2026

## Context
The model must classify each reading as Normal, Warning or Critical (R3). A missed Critical means no alert (R4); a false Critical is a false alarm that adds to alarm fatigue (R9). Critical readings are rare (0.6%), so a model can be 99% accurate and still miss half of them. For MedLink a missed Critical is the worse mistake, so the main measure is **recall for Critical on unseen patients, target ≥ 0.90**, with precision as the second check.

## Options considered
- A baseline with no learning (always "Normal")
- Logistic regression (straight-line boundaries)
- Random forest (the starter's first model, notebook 01)
- Gradient boosting (HistGradientBoostingClassifier)
- For the chosen model: the default decision vs a lower threshold on P(Critical)

## Decision
Gradient boosting (`class_weight="balanced"`, 300 iterations), raising Critical whenever **P(Critical) ≥ 0.25**. The threshold is the highest one reaching recall ≥ 0.90 on 640 **validation** patients, chosen before the test set was used.

## Evidence
From `notebooks/02_model_comparison.ipynb` and `experiments/external_eicu.py` (full tables in `docs/results/`):

| Test set | Recall: Critical | Precision: Critical | F1 (macro) |
|---|---|---|---|
| 800 unseen patients, hospital A | **0.948** | 0.816 | 0.952 |
| 4,000 patients, hospital B (never trained on) | **0.906** | 0.750 | 0.931 |
| 2,374 stays, eICU (another database) | **0.953** | 0.698 | 0.919 |

On hospital A the random forest reached only 0.532 (0.474 in notebook 01) and logistic regression 0.751 with precision 0.233; the baseline found none. The chosen model is 0.24 MB and classifies 1,000 readings in about 5 ms. Recall for Critical is 0.936–0.967 across age (under 65 / 65 and over) and sex. Confusion matrices: `docs/results/figures/confusion_matrices.png`.

## Consequences
- **Better:** meets the safety target on three test sets from different hospitals; small and fast enough for the API (or even a phone); handles missing values itself, so a dropout never crashes it (R9).
- **Worse:** about 1 in 4 Critical alerts is a borderline Warning (precision 0.70–0.82). Managed by one alert per episode and escalation (ADR 4).
- **Worse:** less transparent than logistic regression. Managed by showing the NEWS2 points and P(Critical) behind every alert, and permutation importance in the report.
- **Worse:** it largely re-learns the labelling rule (trend columns add almost nothing). Stated as a limitation; the sepsis check (14.1% of sepsis patients alerted vs 9.5% of others) shows the link to real outcomes is much weaker.
