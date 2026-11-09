# What a smartwatch alone can detect (heart rate and SpO2)

Produced by `experiments/watch_model.py`. Same patients, split and labels as notebook 02. The labels come from **all** vital signs, so this measures how much of a real deterioration a watch can see. *Hours flagged* is the alarm load (share of hourly rows that would alert); the watch model's threshold (0.895) was set on validation patients to flag the same share as the watch score, for a fair comparison.

| test set                      | approach                                       |   recall: Critical |   precision: Critical |   flagged Warning or Critical |   hours flagged |
|:------------------------------|:-----------------------------------------------|-------------------:|----------------------:|------------------------------:|----------------:|
| Unseen patients (hospital A)  | full model, every vital sign (bedside monitor) |              0.948 |                 0.816 |                         1     |          0.0068 |
| Unseen patients (hospital A)  | 1. full model, watch values only               |              0     |                 0     |                         0     |          0      |
| Unseen patients (hospital A)  | 2. watch model (trained on watch values)       |              0.59  |                 0.196 |                         0.887 |          0.0176 |
| Unseen patients (hospital A)  | 3. watch score >= 4 (chosen)                   |              0.688 |                 0.208 |                         0.888 |          0.0194 |
| Another hospital (hospital B) | full model, every vital sign (bedside monitor) |              0.906 |                 0.75  |                         0.995 |          0.0062 |
| Another hospital (hospital B) | 1. full model, watch values only               |              0     |                 0     |                         0     |          0      |
| Another hospital (hospital B) | 2. watch model (trained on watch values)       |              0.598 |                 0.142 |                         0.858 |          0.0214 |
| Another hospital (hospital B) | 3. watch score >= 4 (chosen)                   |              0.647 |                 0.146 |                         0.868 |          0.0226 |
| Another database (eICU)       | full model, every vital sign (bedside monitor) |              0.953 |                 0.698 |                         0.999 |          0.0068 |
| Another database (eICU)       | 1. full model, watch values only               |              0     |                 0     |                         1     |          0      |
| Another database (eICU)       | 2. watch model (trained on watch values)       |              0.798 |                 0.109 |                         0.812 |          0.0369 |
| Another database (eICU)       | 3. watch score >= 4 (chosen)                   |              0.833 |                 0.143 |                         0.874 |          0.0291 |

**Reading it.** Given watch values only, the full model catches no Critical readings: it relies on blood pressure and temperature. A model trained on watch values is no better than the simple watch score at the same alarm load, so the deployed decision for watch patients is the score (simpler, explainable, no training). A watch alone misses about a third of Critical hours (those that show mainly in blood pressure or temperature), but almost every hour it flags really needs attention (Warning or Critical).
