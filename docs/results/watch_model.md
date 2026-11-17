# What a smartwatch alone can detect (heart rate and SpO2)

Produced by `experiments/watch_model.py`. Same patients, split and labels as notebook 02. The labels come from **all** vital signs, so this measures how much of a real deterioration a watch can see. *Hours flagged* is the alarm load (share of hourly rows that would alert); the watch model's threshold (0.895) was set on validation patients to flag the same share as the watch score, for a fair comparison.

| test set                      | approach                                                              |   recall: Critical |   precision: Critical |   flagged Warning or Critical |   hours flagged |
|:------------------------------|:----------------------------------------------------------------------|-------------------:|----------------------:|------------------------------:|----------------:|
| Unseen patients (hospital A)  | full model, every vital sign (bedside monitor)                        |              0.948 |                 0.816 |                         1     |          0.0068 |
| Unseen patients (hospital A)  | 1. full model, watch values only                                      |              0     |                 0     |                         0     |          0      |
| Unseen patients (hospital A)  | 2. watch model (trained on watch values)                              |              0.59  |                 0.196 |                         0.887 |          0.0176 |
| Unseen patients (hospital A)  | 3. watch score >= 4 (chosen, watch only)                              |              0.688 |                 0.208 |                         0.888 |          0.0194 |
| Unseen patients (hospital A)  | 4. watch + BP bracelet score >= 5 (chosen when a BP bracelet is worn) |              0.844 |                 0.201 |                         1     |          0.0245 |
| Unseen patients (hospital A)  | 5. watch + breathing rate score >= 6 (not used)                       |              0.457 |                 0.106 |                         0.684 |          0.0251 |
| Unseen patients (hospital A)  | 6. watch + breathing rate + BP bracelet score >= 7 (not used)         |              0.74  |                 0.174 |                         0.851 |          0.0249 |
| Another hospital (hospital B) | full model, every vital sign (bedside monitor)                        |              0.906 |                 0.75  |                         0.995 |          0.0062 |
| Another hospital (hospital B) | 1. full model, watch values only                                      |              0     |                 0     |                         0     |          0      |
| Another hospital (hospital B) | 2. watch model (trained on watch values)                              |              0.598 |                 0.142 |                         0.858 |          0.0214 |
| Another hospital (hospital B) | 3. watch score >= 4 (chosen, watch only)                              |              0.647 |                 0.146 |                         0.868 |          0.0226 |
| Another hospital (hospital B) | 4. watch + BP bracelet score >= 5 (chosen when a BP bracelet is worn) |              0.908 |                 0.181 |                         1     |          0.0256 |
| Another hospital (hospital B) | 5. watch + breathing rate score >= 6 (not used)                       |              0.483 |                 0.11  |                         0.726 |          0.0224 |
| Another hospital (hospital B) | 6. watch + breathing rate + BP bracelet score >= 7 (not used)         |              0.713 |                 0.186 |                         0.877 |          0.0195 |
| Another database (eICU)       | full model, every vital sign (bedside monitor)                        |              0.953 |                 0.698 |                         0.999 |          0.0068 |
| Another database (eICU)       | 1. full model, watch values only                                      |              0     |                 0     |                         1     |          0      |
| Another database (eICU)       | 2. watch model (trained on watch values)                              |              0.798 |                 0.109 |                         0.812 |          0.0369 |
| Another database (eICU)       | 3. watch score >= 4 (chosen, watch only)                              |              0.833 |                 0.143 |                         0.874 |          0.0291 |
| Another database (eICU)       | 4. watch + BP bracelet score >= 5 (chosen when a BP bracelet is worn) |              0.956 |                 0.151 |                         1     |          0.0317 |
| Another database (eICU)       | 5. watch + breathing rate score >= 6 (not used)                       |              0.597 |                 0.081 |                         0.665 |          0.0368 |
| Another database (eICU)       | 6. watch + breathing rate + BP bracelet score >= 7 (not used)         |              0.893 |                 0.131 |                         0.81  |          0.0341 |

**Reading it.** Given watch values only, the full model catches no Critical readings: it relies on blood pressure and temperature. A model trained on watch values is no better than the simple watch score at the same alarm load, so the deployed decision for watch patients is the score (simpler, explainable, no training). A watch alone misses about a third of Critical hours (those that show mainly in blood pressure or temperature), but almost every hour it flags really needs attention (Warning or Critical).

## Modern community kits (added 17 Nov 2026)

Current wearables measure more: breathing rate (smartwatch, at rest) and blood pressure (a cuffless BP bracelet, a few readings a day). Each kit's threshold was chosen on **validation** patients (below), then reported on the test sets above (approaches 4-6).

| kit                                  | flag at   |   recall: Critical |   flagged Warning or Critical |   hours flagged |
|:-------------------------------------|:----------|-------------------:|------------------------------:|----------------:|
| watch                                | >= 3      |              0.728 |                         0.648 |          0.0726 |
| watch                                | >= 4      |              0.565 |                         0.883 |          0.0203 |
| watch                                | >= 5      |              0.34  |                         1     |          0.0054 |
| watch                                | >= 6      |              0.102 |                         1     |          0.001  |
| watch                                | >= 7      |              0     |                         0     |          0      |
| watch + BP bracelet                  | >= 3      |              0.98  |                         0.512 |          0.1907 |
| watch + BP bracelet                  | >= 4      |              0.898 |                         0.76  |          0.0768 |
| watch + BP bracelet                  | >= 5      |              0.701 |                         1     |          0.0285 |
| watch + BP bracelet                  | >= 6      |              0.585 |                         1     |          0.009  |
| watch + BP bracelet                  | >= 7      |              0.401 |                         1     |          0.0024 |
| watch + breathing rate               | >= 3      |              0.769 |                         0.201 |          0.297  |
| watch + breathing rate               | >= 4      |              0.68  |                         0.26  |          0.1507 |
| watch + breathing rate               | >= 5      |              0.599 |                         0.429 |          0.07   |
| watch + breathing rate               | >= 6      |              0.435 |                         0.703 |          0.0254 |
| watch + breathing rate               | >= 7      |              0.224 |                         0.917 |          0.0082 |
| watch + breathing rate + BP bracelet | >= 3      |              0.986 |                         0.245 |          0.4061 |
| watch + breathing rate + BP bracelet | >= 4      |              0.925 |                         0.312 |          0.237  |
| watch + breathing rate + BP bracelet | >= 5      |              0.789 |                         0.438 |          0.1267 |
| watch + breathing rate + BP bracelet | >= 6      |              0.707 |                         0.625 |          0.06   |
| watch + breathing rate + BP bracelet | >= 7      |              0.605 |                         0.836 |          0.0258 |

**Decision.** Patients who wear a BP bracelet are scored on heart rate + SpO2 + systolic BP, flag at 5: it catches clearly more Critical hours than the watch alone at a similar alarm load, and its flags still need attention. Breathing rate is shown to the clinician but **not scored**: against these reference labels, which were built without breathing rate, adding it raises false alarms (ICU patients often breathe fast without being labelled unwell), so this data cannot show a benefit. Validating it would need outcome labels that include breathing rate. Skin temperature (a trend, not core temperature) and heart-rhythm alerts are shown for review, not scored.
