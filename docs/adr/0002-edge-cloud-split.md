# ADR 2: Split edge/cloud – the phone runs one urgent rule and buffers; the cloud runs the model

**Status:** accepted
**Date:** 9 November 2026

## Context
Patients are monitored 24/7, anywhere: at home, at work, travelling. Mobile signal will drop (the Underground, rural areas). The brief requires the system to "remain resilient to sensor and network interruptions" (R9) and an architecture with a justified edge/cloud split (R11). The clinician also needs history and trends (R6, R8).

## Options considered
- **Cloud only:** the phone forwards every reading; all decisions in the cloud.
- **Edge only:** the phone decides alone and sends only alerts and summaries.
- **Split:** the phone checks, de-duplicates, buffers, batches and runs one urgent rule (SpO2 < 88% for 3 readings, plus a frozen-sensor check); the cloud runs the model, stores history and alerts the clinician.

## Decision
The split design (`edge/gateway.py` + `app/`).

## Evidence
`experiments/edge_vs_cloud.py`: one 6-hour day, 13 patients; P003's COPD emergency starts while P003 has no signal for 30 minutes.

| | Cloud only | Edge only | Split |
|---|---|---|---|
| Patient warned with no signal | never | 12 min | **10 min** |
| Clinician alerted (COPD) | 35 min | 35 min | 35 min |
| Readings lost | 30 | 0 | **0** |
| Radio messages | 4,290 | 293 | 996 |
| History in the cloud for trends | yes | **none** | yes |

Also supported by my Week 6 results: urgent safety must not depend on the network.

## Consequences
- **Better:** the patient is warned even with no signal; nothing is lost; 76% fewer radio messages than cloud-only (batched stable readings: battery and energy); location leaves the phone only with an urgent reading.
- **Worse:** rules now live in two places (phone and cloud) and must be kept consistent; managed by keeping the phone rule simple and covered by `tests/test_gateway.py`.
- **Worse:** a clinician still hears only when the signal returns (35 min in the test). A real deployment could add SMS fallback or an LTE watch.
- **Worse:** the cloud model was 11 minutes slower than the simple edge rule for the sepsis-like case, because BP arrives only with the cuff. Future work: prompt a cuff check when HR and temperature rise.
