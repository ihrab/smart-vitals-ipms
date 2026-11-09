# Model comparison (09 Nov 2026)

Data: PhysioNet/CinC Challenge 2019 (CC BY 4.0), labelled with the NEWS2-based rule. Train 2560 / validation 640 / test 800 patients (hospital A); external test: 4000 patients (hospital B).

## Default settings

|                              |   accuracy |   balanced accuracy |   F1 (macro) |   recall: Critical |   precision: Critical |   false Critical per 100 Normal |
|:-----------------------------|-----------:|--------------------:|-------------:|-------------------:|----------------------:|--------------------------------:|
| ('baseline', 'A')            |      0.908 |               0.333 |        0.317 |              0     |                 0     |                           0     |
| ('baseline', 'B')            |      0.902 |               0.333 |        0.316 |              0     |                 0     |                           0     |
| ('logistic regression', 'A') |      0.788 |               0.736 |        0.528 |              0.751 |                 0.233 |                           0.175 |
| ('logistic regression', 'B') |      0.811 |               0.744 |        0.526 |              0.77  |                 0.184 |                           0.226 |
| ('random forest', 'A')       |      0.993 |               0.83  |        0.88  |              0.532 |                 0.948 |                           0     |
| ('random forest', 'B')       |      0.993 |               0.831 |        0.876 |              0.532 |                 0.892 |                           0     |
| ('gradient boosting', 'A')   |      0.997 |               0.944 |        0.954 |              0.844 |                 0.918 |                           0     |
| ('gradient boosting', 'B')   |      0.996 |               0.944 |        0.952 |              0.855 |                 0.903 |                           0     |

## Size and speed

                     train time (s)  ms per 1,000 readings  size (MB)
baseline                        0.1                    2.0       0.00
logistic regression             1.0                    3.5       0.00
random forest                   5.6                   54.2       9.28
gradient boosting               3.3                    5.0       0.24

## Chosen model: gradient boosting, Critical threshold 0.25 (chosen on validation patients)

                                                      accuracy  balanced accuracy  F1 (macro)  recall: Critical  precision: Critical  false Critical per 100 Normal
gradient boosting, default        A: unseen patients     0.997              0.944       0.954             0.844                0.918                          0.000
gradient boosting, threshold 0.25 A: unseen patients     0.997              0.975       0.952             0.948                0.816                          0.000
gradient boosting, default        B: other hospital      0.996              0.944       0.952             0.855                0.903                          0.000
gradient boosting, threshold 0.25 B: other hospital      0.995              0.957       0.931             0.906                0.750                          0.003

## Fairness (hospital A test patients)

                 group  readings  Critical readings  recall: Critical  false Critical per 100 Normal
age group: 65 and over     15076                 79             0.962                            0.0
   age group: under 65     14487                 94             0.936                            0.0
           sex: female     11722                 83             0.928                            0.0
             sex: male     17841                 90             0.967                            0.0

## Sepsis check (hospital A test patients)

Patients with at least one Critical alert: developed sepsis 14.1%, no sepsis 9.5%. Median hours from first Critical alert to sepsis label: 31.

Figures: `figures/threshold_tradeoff.png`, `figures/confusion_matrices.png`, `figures/feature_importance.png`.
