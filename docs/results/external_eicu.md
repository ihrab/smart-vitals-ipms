# External checks with the eICU demo (ODbL 1.0)

Produced by `experiments/external_eicu.py`. The model and its Critical threshold are unchanged from notebook 02.

## 1. Third test set: eICU ICU stays (a different database)

|   readings |   Critical readings |   recall: Critical |   precision: Critical |   F1 (macro) |   false Critical per 100 Normal |   stays |
|-----------:|--------------------:|-------------------:|----------------------:|-------------:|--------------------------------:|--------:|
|     139442 |                 699 |              0.953 |                 0.698 |        0.919 |                               0 |    2374 |

|               |   predicted Normal |   predicted Warning |   predicted Critical |
|:--------------|-------------------:|--------------------:|---------------------:|
| true Normal   |             123889 |                 786 |                    1 |
| true Warning  |                202 |               13578 |                  287 |
| true Critical |                  0 |                  33 |                  666 |

## 2. Are the simulator's resting vitals realistic?

Simulator: 12 demo patients, 10 daytime hours each. Real data: hours labelled Normal.

| source                             | heart_rate median [IQR]   | spo2 median [IQR]   | systolic_bp median [IQR]   | temperature median [IQR]   |
|:-----------------------------------|:--------------------------|:--------------------|:---------------------------|:---------------------------|
| Simulator (home, my patients)      | 71.0 [67.0-77.0]          | 97.0 [96.0-97.0]    | 138.5 [134.5-147.5]        | 36.6 [36.5-36.8]           |
| Challenge 2019 (ICU, Normal hours) | 83.0 [72.0-94.0]          | 98.0 [96.0-99.5]    | 123.0 [109.0-139.0]        | 36.9 [36.4-37.3]           |
| eICU demo (ICU, Normal hours)      | 83.8 [72.1-96.1]          | 97.1 [95.2-98.8]    | 123.0 [109.2-139.2]        | 37.2 [36.7-37.6]           |

## 3. How common are the risk-group conditions? (share of eICU demo stays with each in past history)

| hypertension   | diabetes   | arrhythmia   | copd   | heart failure   |
|:---------------|:-----------|:-------------|:-------|:----------------|
| 46%            | 26%        | 11%          | 15%    | 13%             |
