# How Smart Vitals works – a plain-English guide

Read this before the demo. Each section: what the part does, the file, and what your tutor may ask.

## 1. The journey of one reading
1. **The device.** Most patients are in the community (home, work, out) and wear only a **smartwatch** (heart rate every minute, SpO2 every 10 min) or a **fitness band** (SpO2 every 30 min): no blood pressure, temperature or glucose. When SpO2 looks low or the heart races at rest, the watch **re-checks SpO2 every minute for 15 minutes**. Hospital ward patients have a **bedside monitor** with every vital sign. (`simulator/wearable.py` pretends to be all three; `src/devices.py` says what each measures.)
2. **The phone** (`edge/gateway.py`) receives it over Bluetooth and:
   - throws away impossible numbers (heart rate 300 = broken sensor, not a patient);
   - ignores a reading it has already seen (Bluetooth sometimes sends twice);
   - checks one urgent rule: **oxygen below 88% three times in a row → the phone alarms the patient straight away, even with no signal**;
   - saves battery: normal readings wait and go 5 at a time; worrying ones go at once;
   - with no signal, keeps everything and sends it all when the signal returns;
   - adds the location **only** to an urgent reading.
3. **The API** (`app/main.py`, `app/monitor.py`) receives the readings and, for each one:
   - stores it with the time it was **measured** (so a late reading goes in the right place);
   - builds the model's inputs from the patient's recent readings (`src/features.py`);
   - **hospital patients:** asks the **model** "Normal, Warning or Critical?";
   - **community patients:** works out the **kit score**: NEWS2 points of heart rate + SpO2, plus blood pressure if they wear a BP bracelet. A score of 4 (watch) or 5 (watch + bracelet) on **two readings in a row** raises a "possible deterioration, please confirm" alert. A kit can never say Critical: it cannot measure core temperature. Breathing rate, skin temperature and rhythm are shown and named in the alert, not scored;
   - if Critical, or a clinician's limit is broken, or the phone alarmed → **alert** to that patient's clinician, with the vitals, the time and the reason. Further worrying readings join the same alert (one alert per episode), even after it is acknowledged; still abnormal an hour after acknowledgement → one reminder.
4. **The doctor's portal** (`portal/`, its own container) only talks to the API, using the clinician's log-in. The API works out what it shows (`app/insights.py`), so that logic is tested like everything else:
   - **Overview (the main screen):** one patient at a time, opening on the patient who most needs attention. A slim status strip says **Act now**, **Keep an eye**, **Stable** or **No signal** (word + colour) and why, with the screen's one main action (Acknowledge) beside it. Below: a compact card for each measurement the patient's kit takes, with **their own usual** ("usual 92"), a small trend line of the last two hours, and a Low/High flag only when a value is abnormal. Two folded sections open on a click: **Monitoring history** (one measurement at a time, 6 h / 24 h / 3 days, with their personal limit, their usual and each alert named on the chart itself; hover to read a value) and **Patient history** (alerts, acknowledgements, signal losses the phone covered, limit changes). On the right: the patient list (Needs attention / Stable / No signal).
   - **Emergency alert:** a new Act now alert opens a compact pop-up on **any** tab with a repeating tone (made in the browser, no sound file). Two choices: **Acknowledge alert**, or **View patient first**, which shrinks it to a red bar at the top of every page (reason, countdown, Acknowledge) and slows the tone to a reminder every 20 seconds, so the clinician can check the readings before acknowledging. It only goes away when acknowledged. Keep an eye never uses the pop-up or the tone.
   - **After Acknowledge:** the server records who and when, the escalation countdown stops, the tone stops and the patient's page opens (now Keep an eye while still abnormal). Further worrying readings within 30 minutes join the same alert instead of paging again; still abnormal an hour later means one reminder alert.
   - The menu is a slim bar of icons on the left that slides open when the pointer reaches it (a bar along the bottom on a phone): **Overview**, **Patients** (everyone, grouped by state) and **Alerts** (open, acknowledged, all), then the **Demo mode** switch, **Log out** and who is logged in. Two more pages are kept off the menu to keep it simple, but open by address: **Accuracy** (`#/accuracy`: measured results for the bedside model, watch only and watch + BP bracelet, with confusion matrices) and **Activity log** (`#/log`: the audit trail, which the system keeps recording either way). **Change limits** opens a form that needs a reason and refuses impossible values.
   - It only redraws a part of the page when its data changed, so nothing flickers; it refreshes every 5-10 seconds.

## 2. The labels: where "Critical" comes from (`src/news2.py`)
Hospitals use **NEWS2**: each vital sign gets 0–3 "danger points" and they are added up. We use the same bands for heart rate, SpO2, blood pressure and temperature, add glucose for diabetic patients, and leave out breathing rate and consciousness (a watch cannot measure them).
- **Critical** = 7 points or more · **Warning** = 5–6 points, or one vital with 3 points · **Normal** = the rest.
- A missing value scores 0, so a sensor dropout can never cause an alarm.
- *Tutor may ask:* "Is this a real clinical label?" → No, it is a rule based on NEWS2; that is a limitation, so I also checked real sepsis outcomes.

## 3. The model (`notebooks/02_model_comparison.ipynb`)
- **Data:** real but anonymous ICU patients from PhysioNet (Challenge 2019): 8,000 patients, two hospital systems. Allowed by the brief: open, de-identified, for education.
- **Fair test:** split by **patient**, so the model is tested on people it has never seen; settings chosen on a separate validation group.
- **Four models compared:** baseline (always "Normal"), logistic regression, random forest, gradient boosting.
- **Why not accuracy?** Only 0.6% of readings are Critical: "always Normal" is 91% accurate and useless. So the main measure is **recall for Critical** = of all real Critical readings, how many did we catch?
- **Result:** gradient boosting with an alert threshold of 0.25 catches **94.8%** (unseen patients), **90.6%** (another hospital), **95.3%** (another database, eICU).
- **The trade-off:** a lower threshold catches more Criticals but raises more false alarms (precision 0.70–0.82). That is the safety vs alarm-fatigue tension.
- *Tutor may ask:* "What is gradient boosting?" → many small decision trees built one after another, each correcting the mistakes of the ones before.

## 4. Edge vs cloud (`experiments/edge_vs_cloud.py`)
I played the same day through three designs while a COPD patient had **no signal for 30 minutes** during an emergency:
- **Cloud only:** the patient was **never warned**, and 30 readings were lost.
- **Edge only:** warned quickly and sent very little, but the clinician gets **no history or charts**.
- **Split (mine):** patient warned after 10 minutes with no signal, nothing lost, full history, 76% fewer radio messages than cloud-only.

## 5. Security and privacy
- Passwords are stored as **hashes** (scrambled, can't be reversed) – `app/security.py`.
- A clinician asking for another clinician's patient gets **HTTP 403 (forbidden)**, and it is written to the **audit log**.
- Patients have an ID (**P001, P002...**) and a letter label (**Patient A to Patient M**): no names, addresses or dates of birth. Location is kept **only** with Critical alerts.
- A **patient** can log in to see their own readings only. Their token cannot open any clinician page (HTTP 401), and there is no way to ask for another patient's data.
- Secrets live in `.env`, which never goes to GitHub.

## 6. Alarm fatigue (too many alarms)
- **One alert per episode**, not one per minute.
- A high heart rate **while exercising** is not an alarm on its own.
- **Per-patient limits:** e.g. a COPD patient's oxygen is normally lower, so the clinician sets their target to 88%.
- An alert nobody acknowledges in 10 minutes is shown as **escalated**.

## 7. Tests (`tests/`, run `pytest`)
52 automatic tests. The important ones match the test plan: T3 (Critical → alert with ID, vitals, time), T4 (403), T7 (dropout → no false alert), T8 (late reading), T9 (impossible value), T10 (same message twice → one alert), T11 (a limit for one patient only).

## 8. Containers (`Dockerfile`, `docker-compose.yml`)
Three services from one image – API, dashboard, simulator – started with `docker compose up --build`. Containers make the system run the same on any computer.

## 9. Honest limitations (say these – they earn marks)
1. The model mostly re-learns the NEWS2-based rule; the link to real sepsis was much weaker (14% vs 10% of patients alerted).
2. Trained on ICU patients, used for people at home (domain shift); not tested on real home wearable data.
3. Wrist SpO2 can overestimate oxygen for people with darker skin (Sjoding et al., 2020).
4. Prototype security: one shared device key, no HTTPS locally, SQLite.
