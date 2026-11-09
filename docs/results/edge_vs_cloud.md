# Edge vs cloud vs split (measured)

Same 6-hour day, 6 patients (2,160 readings). P003's COPD emergency starts at minute 120 and P003 has no signal from minute 125 to 155; P006 deteriorates at minute 200 with signal. Produced by `experiments/edge_vs_cloud.py`.

|                                           |   Cloud only |   Edge only |   Split (my design) |
|:------------------------------------------|-------------:|------------:|--------------------:|
| P003: patient warned (min after start)    |          nan |          12 |                  10 |
| P003: clinician alerted (min after start) |           35 |          35 |                  35 |
| P006: patient warned (min after start)    |          nan |          25 |                 nan |
| P006: clinician alerted (min after start) |           17 |          25 |                  17 |
| alerts outside the emergencies            |            0 |           0 |                   0 |
| readings lost                             |           30 |           0 |                   0 |
| radio messages from phones                |         2130 |         149 |                 589 |
| raw readings stored in cloud              |         2130 |           0 |                2160 |
