# ADR 5: Train on open ICU data, monitor with a home simulator

**Status:** accepted
**Date:** 9 November 2026

## Context
No real patient data may be used (R7), but a model trained only on my own simulated data would learn only what I invented. Open, de-identified datasets are allowed by the brief ("UCI or Kaggle ... strictly for educational purposes"). Few open datasets have all five vital signs over time.

## Options considered
- Simulated data only (the starter's route)
- Open ICU data only
- Open ICU data for training and testing, plus my simulator for the live home monitoring and for testing R9

## Decision
Train and test on PhysioNet/CinC Challenge 2019 (CC BY 4.0) and test again on the eICU demo (ODbL); use my simulator for the live 24/7 feed, the demo and the robustness tests. Raw data stays in `data/raw/` (ignored by git) and can be rebuilt by script.

## Evidence
Challenge 2019 has hourly HR, SpO2, temperature, BP and glucose for 40,336 patients from two hospital systems, plus a real sepsis outcome; I used 4,000 from each. The model generalises across hospital systems and databases (recall for Critical 0.948 / 0.906 / 0.953). The realism check shows simulated home vitals sit in a believable range but differ from ICU vitals (median HR 71 vs 83–84 bpm).

## Consequences
- **Better:** the model learns from thousands of real (de-identified) patients; results can be checked on two independent sources; the sepsis outcome gives a real-world check.
- **Worse:** domain shift: ICU patients are sicker and measured differently from people at home. Stated as the main limitation; a real deployment would need home wearable data and clinical validation.
- **Worse:** licences must be respected (attribution in the README and report; ODbL share-alike applies to any shared derived database, so processed data is not published).
