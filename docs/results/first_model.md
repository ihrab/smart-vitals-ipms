# First model results (09 Nov 2026)

- Data: `training_A.csv` (150768 rows, 12 feature columns)
- Predicting: `status`
- Test set: 29563 rows, from 800 patients the model never saw

| Measure | Baseline | First model |
|---|---|---|
| accuracy | 0.908 | 0.994 |
| balanced accuracy | 0.333 | 0.817 |
| precision (macro) | 0.303 | 0.981 |
| recall (macro) | 0.333 | 0.817 |
| F1 (macro) | 0.317 | 0.868 |
| recall: Critical | 0.0 | 0.474 |

My target: recall for Critical of at least 0.90 on unseen patients
