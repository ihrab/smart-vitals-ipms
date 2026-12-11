# More ways to run Smart Vitals

The quickest way is Docker: see the [README](../README.md). This page covers the other two.

## Without Docker (Python 3.12)
```bash
python -m venv .venv && .venv\Scripts\activate      # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env                               # macOS/Linux: cp .env.example .env
python -m app.seed                                   # demo clinicians and patients
uvicorn app.main:app --host 127.0.0.1 --port 8000    # terminal 1: the API, and the portal at http://127.0.0.1:8000/portal
python -m simulator.run                              # terminal 2: 24 h of history, then live (add --demo for the emergency)
pytest                                               # 95 automatic tests (on Windows with Smart App Control: run them in Docker)
```
Log in as `community1`, `community2` or `ward1` with the `SEED_PASSWORD` in your `.env`. Patients have no names: they are shown as Patient A to Patient M with their IDs.

## The demo switch
The portal's Demo mode exists only because `docker-compose.yml` sets `DEMO_CONTROLS: "1"`; remove that line for a system without it. Switched on, two of the clinician's patients deteriorate two minutes apart (Patient C first). Their readings take the normal path, and each alert pops up about 2 minutes after its patient starts to deteriorate.

## Rebuild the model from the open data
```bash
python scripts/download_data.py      # ~50 MB from PhysioNet into data/raw (not committed)
python scripts/build_dataset.py      # labelled data into data/processed
jupyter nbconvert --to notebook --execute --inplace notebooks/02_model_comparison.ipynb
python experiments/external_eicu.py  # third test set and realism check
python experiments/edge_vs_cloud.py  # edge vs cloud vs split
```
