# T12 – Docker run (R11)

> Run on 10 Nov 2026 with the services of that day (api, Streamlit dashboard, simulator). Since 17 Nov the dashboard is the `portal` container (ADR 10); the re-run is at the end of this file.

Date: 10 Nov 2026. Machine: ASUS V16 laptop, Windows 11, Docker Desktop 29.9.3 (WSL 2).

Command (from the repo folder, with `.env` filled in from `.env.example`):

```
docker compose up --build -d
```

## Result: pass

| Service | State | Ports |
|---|---|---|
| api | running (healthy) | 8000 |
| dashboard | running | 8501 |
| simulator | running | – |

Checks:

- `GET http://127.0.0.1:8000/health` → `{"status":"ok","model":"HistGradientBoostingClassifier (class_weight=balanced, 300 iterations)","critical_threshold":0.25}`
- `http://127.0.0.1:8501` (dashboard) → HTTP 200
- API log: the simulator's `POST /ingest` calls return `200 OK`
- Database inside the container (`/data/smart_vitals.db`, on the `vitals-data` volume): 13 patients, 1,344 readings in the first minute
- `id` inside the API container → `uid=1000(smartvitals)`: the services run as an ordinary user, not root (least privilege)
- One image (1.11 GB) is built once and used by all three services

To stop: `docker compose down` (the data volume is kept; `docker compose down -v` deletes it).

![Smart Vitals running in Docker](screenshots/docker.png)

The image is made from the live output of the commands above (Docker Desktop's own window could not be captured).

## Re-run, 17 Nov 2026 (doctor's portal in its own container)

`docker compose up --build -d --remove-orphans`:

| Service | State | Ports | Runs as |
|---|---|---|---|
| api | running (healthy) | 8000 | `smartvitals` (not root) |
| portal | running | 8080 | `nginx` (not root) |
| simulator | running | – | `smartvitals` (not root) |

- `http://127.0.0.1:8080/` (portal) → HTTP 200, with `Content-Security-Policy: default-src 'self'; ...`, `X-Content-Type-Options: nosniff`, `Cache-Control: no-cache`
- `http://127.0.0.1:8080/health` → passed through to the API: `{"status":"ok", ...}`
- The simulator restarted safely: it replays the last 24 h and the API ignores every minute already stored (`tests/test_feed.py`)

## Re-run, 10 Dec 2026: a fresh copy from GitHub, built with no cache

To check the project works on a machine that has never seen it, the repository was cloned fresh from GitHub
(commit `8fae590`), given a new `.env` from `.env.example` with throwaway test values, and built without Docker's
build cache. It ran beside the usual copy, on ports 8001 (API) and 8081 (portal), under its own project name.

```
git clone https://github.com/ihrab/smart-vitals-ipms.git
docker compose build --no-cache          # about 1 minute
docker compose up -d
```

| Service | State | Ports | Runs as |
|---|---|---|---|
| api | running (healthy) | 8001 → 8000 | `smartvitals` (not root) |
| portal | running | 8081 → 8080 | `nginx` (not root) |
| simulator | running | – | `smartvitals` (not root) |

- `GET /health` → `{"status":"ok","model":"HistGradientBoostingClassifier (class_weight=balanced, 300 iterations)","critical_threshold":0.25}`: the model passed its SHA-256 fingerprint check and loaded
- Portal → HTTP 200 with `Content-Security-Policy` and `X-Content-Type-Options: nosniff`; `/health` through the portal reaches the API
- Log-in as `community1` through the portal works and returns that clinician's 5 patients only
- The simulator replayed 24 h of history for 13 patients (18,540 readings in 340 s), then switched to live readings every minute
- All **95** automatic tests pass in the freshly built image (`docs/results/test_run.md`)
- Screenshots from this run: `screenshots/portal_overview.png`, `screenshots/portal_patient_history.png`

## Result: pass
