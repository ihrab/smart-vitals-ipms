# Edge vs cloud vs split (measured)

Same 6-hour day, 12 patients (4,320 readings). P003's COPD emergency starts at minute 120 and P003 has no signal from minute 125 to 155; P008 deteriorates at minute 200 with signal. Produced by `experiments/edge_vs_cloud.py`.

|                                           |   Cloud only |   Edge only |   Split (my design) |
|:------------------------------------------|-------------:|------------:|--------------------:|
| P003: patient warned (min after start)    |          nan |          12 |                  10 |
| P003: clinician alerted (min after start) |           35 |          35 |                  35 |
| P008: patient warned (min after start)    |          nan |          15 |                 nan |
| P008: clinician alerted (min after start) |           26 |          15 |                  26 |
| alerts outside the emergencies            |            0 |           0 |                   0 |
| readings lost                             |           30 |           0 |                   0 |
| radio messages from phones                |         4290 |         293 |                 996 |
| raw readings stored in cloud              |         4290 |           0 |                4320 |
