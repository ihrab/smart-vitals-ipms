# ADR 3: FastAPI + SQLite + Streamlit, each service in its own container

> **Update 17 Nov 2026:** the Streamlit dashboard was replaced by the doctor's portal, a separate nginx container (ADR 10). The reasons below for FastAPI, SQLite and one container per service still hold.

**Status:** accepted
**Date:** 9 November 2026

## Context
The system needs an IoT-style ingestion endpoint (R2), storage of readings and alerts per patient (R6), access control (R5), a clinician dashboard (R8, R10) and an architecture using APIs and containers (R11). It is a prototype built by one student in five weeks, and must run on any machine for the live demo.

## Options considered
- **API:** FastAPI vs Flask vs MQTT broker only. **Storage:** SQLite vs PostgreSQL vs a time-series database. **Dashboard:** Streamlit vs Dash vs a JavaScript front end.
- **Deployment:** run locally vs Docker Compose vs a cloud free tier.

## Decision
- **FastAPI** for the REST API: typed request checking (Pydantic), automatic interactive documentation at `/docs` (useful for testing, like Postman), easy tests with `TestClient`.
- **SQLite** in WAL mode: one file, no server; WAL lets the dashboard read while the API writes. Readings are stored with both measured and received times, and a unique message ID.
- **Streamlit** for the dashboard, talking **only** to the API with the clinician's token, so it can never show what the API would refuse.
- **Docker Compose** with three services (api, dashboard, simulator) from one image, pinned library versions, a named volume for the database, secrets from `.env`, and a non-root user.

## Evidence
- 42 automatic tests pass (`docs/results/test_run.md`), including T1 (100 readings from 10 patients stored), T4 (HTTP 403 for another clinician's patient) and T10 (a message sent twice is stored once).
- Processing costs about 12 ms per reading; 6 hours for 13 patients (4,680 readings) is ingested in under a minute.
- Keeping the database outside OneDrive and using WAL cut ingestion time several-fold (a cloud-synced folder made every write slow).

## Consequences
- **Better:** quick to build and test; one command starts everything (`docker compose up --build`); the API can be called by any client.
- **Worse:** SQLite allows one writer at a time, which would not scale to thousands of patients; a real MedLink deployment would move to PostgreSQL (or a time-series database) behind the same API.
- **Worse:** no HTTPS in the local prototype; a deployment would put the services behind a TLS reverse proxy.
