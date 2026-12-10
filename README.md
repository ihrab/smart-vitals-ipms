# Smart Vitals: Intelligent Patient Monitoring System

> A prototype that monitors MedLink's patients with chronic conditions **24/7, anywhere**: a wearable kit sends vital signs through the patient's phone to a cloud API, a machine-learning model classifies every reading as Normal, Warning or Critical, the assigned clinician is alerted with the reason, and a dashboard shows each patient's trends.

**Student:** Ibrahim (98199824) · **Module:** CMS22301 Intelligent Systems and Emerging Technologies · Ravensbourne University London
**Educational prototype only: not a medical device. No real patient data is used.**

## What it does
- **Most patients live normal lives** (home, work, out and about) wearing only a **smartwatch or fitness band**: heart rate every minute, SpO2 every 10–30 minutes, re-checked every minute when it looks low. A few are on a **hospital ward** with a bedside monitor (every vital sign). The phone checks and buffers the readings, warns the patient itself if oxygen falls dangerously **even with no signal**, and sends readings to the cloud.
- **The cloud API** judges each reading with what the device can measure: a gradient-boosting model trained on open ICU data for bedside monitors, and a heart-rate + SpO2 **watch score** for watches (measured: the model sees nothing from watch values alone), keeps every reading and alert per patient, and alerts the assigned clinician with the patient ID, vitals, time and *why*: one alert per episode, escalated if nobody acknowledges it.
- **Clinicians** log in to a dashboard showing only their own patients: who needs them now (score ring, reason, Acknowledge) at the top, everyone else calm underneath, trend charts, and alert limits they can set for each patient.

## Architecture
![Architecture](docs/architecture.png)

| Layer | Where | Code |
|---|---|---|
| Device (simulated wearable kit, 24/7) | patient | `simulator/wearable.py`, `simulator/run.py` |
| Edge: phone gateway (checks, buffer, urgent alarm, batching) | patient's phone | `edge/gateway.py` |
| Cloud: REST API, model, alerts, access control | container `api` | `app/` |
| Storage: readings, alerts, thresholds, audit | SQLite volume | `app/db.py` |
| Doctor's portal (menu: Overview, Patients, Alerts; emergency alert; demo switch; accuracy and audit pages by address) | container `portal` (nginx) | `portal/`, `app/insights.py` |
| Model training (offline) | notebooks | `notebooks/`, `src/` |

Key decisions are recorded as ADRs: [model](docs/adr/0001-first-model.md) · [edge/cloud split](docs/adr/0002-edge-cloud-split.md) · [API, storage, containers](docs/adr/0003-api-storage-containers.md) · [alerting and alarm fatigue](docs/adr/0004-alerting-and-alarm-fatigue.md) · [training data](docs/adr/0005-training-data.md) · [smartwatch patients](docs/adr/0006-smartwatch-patients.md) · [seams and limits](docs/adr/0007-seams-limits-and-dashboard.md) · [dashboard design](docs/adr/0008-dashboard-design-and-patient-view.md) · [modern wearable kit](docs/adr/0009-modern-wearable-kit.md) · [doctor's portal](docs/adr/0010-doctors-portal.md) · [security, trust and the safety net](docs/adr/0011-security-trust-and-safety-net.md). Also: [threat model](docs/threat-model.md) · [DPIA](docs/dpia.md) · [model card](docs/model-card.md) · [trust scorecard](docs/results/trust_scorecard.md) · [carbon per patient-day](docs/results/carbon.md).

## How the requirements are met
Each requirement, where it is implemented and the test that proves it: [`docs/requirements-checklist.md`](docs/requirements-checklist.md). Test plan and results: [`docs/test-plan.md`](docs/test-plan.md).

## Data
- **Training and testing:** PhysioNet/CinC Challenge 2019 (CC BY 4.0; Reyna et al., 2020) and the eICU Collaborative Research Database Demo v2.0.1 (ODbL 1.0; Pollard et al., 2018). Open, de-identified, used for education only, **never committed** to this repository.
- **Live monitoring:** my own simulator. Labels come from a NEWS2-based rule (Royal College of Physicians, 2017).
Details: [`data/DATA_CARD.md`](data/DATA_CARD.md).

## Model and results
Gradient boosting, raising Critical when P(Critical) ≥ 0.25 (chosen on validation patients).

| Measure (Critical readings) | Baseline | **My model** | My target |
|---|---|---|---|
| Recall, 800 unseen patients | 0.000 | **0.948** | ≥ 0.90 |
| Recall, another hospital system (4,000 patients) | 0.000 | **0.906** | ≥ 0.90 |
| Recall, another database (eICU, 2,374 stays) | – | **0.953** | ≥ 0.90 |
| Precision, unseen patients | 0.000 | 0.816 | |
| F1 (macro), unseen patients | 0.317 | 0.952 | |

Comparison of four models, the threshold trade-off, fairness and the sepsis check: [`docs/results/model_comparison.md`](docs/results/model_comparison.md) and [`docs/approaches.md`](docs/approaches.md). Edge vs cloud vs split, measured: [`docs/results/edge_vs_cloud.md`](docs/results/edge_vs_cloud.md).

## How to run it

**Option A: Docker (one command)**
```bash
cp .env.example .env          # then choose your own SEED_PASSWORD and GATEWAY_KEY
docker compose up --build
```
Doctor's portal: http://localhost:8080 · API and interactive docs: http://localhost:8000/docs (log in as `community1`, `community2` or `ward1` with your `SEED_PASSWORD`). Patients have no names: they are shown as Patient A to Patient M with their IDs. For the presentation demo: log in and turn on **Demo mode** in the portal's menu on the left (move the pointer to the left edge to open it). Two of your patients then deteriorate two minutes apart (Patient C first); their readings take the normal path, and each alert pops up about 2 minutes after its patient starts to deteriorate. Switch it off and they recover. The switch exists only because `docker-compose.yml` sets `DEMO_CONTROLS: "1"`; remove that line for a system without it.

**Option B: on your own computer (Python 3.12)**
```bash
python -m venv .venv && .venv\Scripts\activate      # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env                               # edit the values
python -m app.seed                                   # demo clinicians and patients
uvicorn app.main:app --host 127.0.0.1 --port 8000    # terminal 1: the API, and the portal at http://127.0.0.1:8000/portal
python -m simulator.run                              # terminal 2: 24 h of history, then live (add --demo for the emergency)
pytest                                               # 95 automatic tests (on Windows with Smart App Control: run them in Docker)
```

**Rebuild the model from the open data**
```bash
python scripts/download_data.py      # ~50 MB from PhysioNet into data/raw (not committed)
python scripts/build_dataset.py      # labelled data into data/processed
jupyter nbconvert --to notebook --execute --inplace notebooks/02_model_comparison.ipynb
python experiments/external_eicu.py  # third test set and realism check
python experiments/edge_vs_cloud.py  # edge vs cloud vs split
```

## Repository map
`app/` API · `edge/` phone gateway · `simulator/` wearable kit · `dashboard/` clinician view · `src/` shared code (labelling rule, features, risk groups, data pipeline) · `notebooks/` model experiments · `experiments/` measurements · `models/` saved model · `tests/` pytest · `docs/` checklist, ADRs, results, ethics, report · `scripts/` data download and build.

## Assumptions and limitations
All assumptions: [`docs/assumptions.md`](docs/assumptions.md). The main limitations: the labels come from a rule, so the model largely re-learns it; the model is trained on ICU patients and has not been tested on real home-wearable data; wrist SpO2 can be less accurate for patients with darker skin; SQLite and a shared device key are prototype choices. Ethics, security (threat model), privacy and sustainability: [`docs/ethics-security-checklist.md`](docs/ethics-security-checklist.md).

## References
Harvard style: [`docs/report/references.md`](docs/report/references.md).
