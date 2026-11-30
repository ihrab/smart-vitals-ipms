# Carbon per patient-day (SCI)

Produced by `experiments/carbon.py`. SCI = (E x I + M) / R, R = one patient monitored for one day. **Measured:** the API processes one reading end to end in **8.57 ms** (3,120 readings timed), of which the model is **2.00 ms** (23%); radio messages per patient-day from the phone simulation. **Illustrative (stated assumptions):** server 30 W shared by 1,000 patients, phone radio 0.01 Wh per message, embodied 1000 kg CO2e over 4 years. Grid: 126 g CO2e/kWh (GB 2025 average). Boundary: API server and phone radio; not the wearables, clinicians' PCs or the network.

| Phone design | Messages per patient-day | Processing | Server always on | Phone radio | Server embodied | **SCI, g CO2e per patient-day** |
|---|---|---|---|---|---|---|
| send every reading at once (cloud only) | 1,422 | 0.013 | 0.091 | 1.792 | 0.685 | **2.58** |
| edge rules: batch of 5, urgent at once | 285 | 0.013 | 0.091 | 0.359 | 0.685 | **1.15** |

**Reading it.** The model is the smallest part: processing a whole day's readings, model included, is 0.0130 g, while an always-on server share is 0.09 g and making the server 0.68 g. The edge rules cut the phone's radio messages from 1,422 to 285 a day: under these assumptions the radio is the largest share, so the edge rules cut the whole SCI by 56% and save phone battery. So the greener moves are the ones that cost no safety: share servers across many patients, keep hardware longer, switch off idle services, send less from the phone (done), and poll the portal only while it is open (done). Swapping the model for a smaller, less accurate one would save almost nothing and miss more emergencies.
