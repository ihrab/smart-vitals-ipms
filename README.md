# Smart Vitals: Intelligent Patient Monitoring System

A prototype for MedLink Community Health Trust. Wearables send vital signs through the patient's phone to a cloud API, a machine learning model marks each reading Normal, Warning or Critical, and the patient's clinician gets an alert in a web portal.

**Ibrahim (98199824)** · CMS22301 Intelligent Systems and Emerging Technologies · Ravensbourne University London
**Educational prototype only: not a medical device. No real patient data is used.**

## What you need
- [Docker Desktop](https://www.docker.com/products/docker-desktop/), open and running
- Internet the first time (it downloads packages)

## How to run it
1. Unzip and open a terminal in the `smart-vitals-ipms` folder (Windows: right-click the folder, Open in Terminal).
2. Create the settings file (you can keep the example values):
   ```bash
   cp .env.example .env
   ```
3. Start everything (the first build takes a few minutes):
   ```bash
   docker compose up --build
   ```
4. Open http://localhost:8080 and log in:
   - **Username:** `community1` (or `community2`, `ward1`)
   - **Password:** the `SEED_PASSWORD` in your `.env` (`choose-a-demo-password` if you kept the example)
5. **Wait about 6 minutes.** The simulator first replays the last 24 hours of readings. Until it finishes, patients show **"No signal"**: this is normal, not an error. To watch its progress, run `docker compose logs -f simulator`: it prints `Live monitoring` when it is ready.

## Things to try
- **Overview:** which patients need attention first.
- **Open a patient:** their vital signs and history (6 h, 24 h or 3 days).
- **Demo mode** (once step 5 has finished): move the pointer to the left edge to open the menu and switch on Demo mode. Two patients deteriorate and an emergency alert pops up within about 2 minutes. Switch it off and they recover.
- **The API and its documentation:** http://localhost:8000/docs

## Run the automatic tests (95 tests)
```bash
docker compose run --rm -v "${PWD}:/repo" -w /repo -e SMART_VITALS_DB=/tmp/test.db -e DEMO_CONTROLS=0 api sh -c "pip install -q pytest httpx && python -m pytest -q"
```

## If it doesn't work
- Docker error: open Docker Desktop first and wait until it's running.
- Every patient shows "No signal": wait about 6 minutes (step 5).
- Password not accepted: use the `SEED_PASSWORD` in `.env`. If you changed it after the first start, run `docker compose down -v`, then step 3 again.

## Stop it
Press `Ctrl+C`, then run `docker compose down`.

## What's in the folder
| Folder | What it is |
|---|---|
| `app/` | Cloud API: checks readings, runs the model, sends alerts, log-in |
| `portal/` | Doctor's portal |
| `edge/` | Phone gateway |
| `simulator/` | Simulated wearables |
| `models/` | Trained model |
| `tests/` | Automatic tests |
| `notebooks/`, `src/`, `experiments/`, `scripts/` | Model training and measurements |
| `docs/` | Design decisions, test plan, results |

## More detail
- Each requirement and where it is met: [`docs/requirements-checklist.md`](docs/requirements-checklist.md)
- Test plan and results: [`docs/test-plan.md`](docs/test-plan.md)
- Design decisions: [`docs/adr/`](docs/adr/)
- Data (open, de-identified, not included): [`data/DATA_CARD.md`](data/DATA_CARD.md)
- Running without Docker, and rebuilding the model: [`docs/more-ways-to-run.md`](docs/more-ways-to-run.md)
