# One image for the three services (API, dashboard, simulator); docker-compose.yml picks the command.
FROM python:3.12-slim

WORKDIR /smart-vitals
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

COPY requirements-app.txt .
RUN pip install --no-cache-dir -r requirements-app.txt

COPY src/ src/
COPY app/ app/
COPY edge/ edge/
COPY simulator/ simulator/
COPY dashboard/ dashboard/
COPY portal/ portal/
COPY .streamlit/ .streamlit/
COPY models/smart_vitals_model.joblib models/smart_vitals_model.json models/test_results.json models/

# Run as an ordinary user, not root (least privilege)
RUN useradd --create-home smartvitals && mkdir -p /data && chown smartvitals /data
USER smartvitals
