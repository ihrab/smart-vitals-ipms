# ADR 7: Seams, safe limit changes and an honest dashboard

**Status:** accepted
**Date:** 16 November 2026

## Context
Each part of Smart Vitals passed its own tests, but parts fail where they meet (Week 9). I tested the seams and
found three real problems in my own system:
1. **Silent failure at the phone → API seam.** A reading from a newer phone app that names the field `SpO2`
   instead of `spo2` was accepted (`200`), the unknown field was quietly ignored, and the reading was stored with
   oxygen missing. Because a missing vital sign is allowed (R9), nothing failed: the patient was judged on heart
   rate alone and could show as Normal at 86.7% oxygen. This is the same pattern as the Mars Climate Orbiter
   (units) and the CrowdStrike 2024 outage (a field count): data in a shape the code had never met.
2. **Limits could be set to anything, with no reason.** `spo2_low = 40` would silence every oxygen alert for
   that patient, and the audit log would not say why it was changed.
3. **The dashboard showed "Stable" when oxygen had stopped arriving.** A status with no data behind it is a lie
   by omission; on the trend charts the line was also joined across gaps, hiding them.

## Options considered (seam)
- **Tolerant reader** (what I had): ignore what is unknown. Never breaks, but drift goes unnoticed.
- **Strict contract only:** reject anything unknown with `422`. Loud, but every reading from the new app is
  refused and those patients go unmonitored until someone fixes it.
- **Adapter, then strict contract:** translate the changes we know about (renamed field, UK glucose units),
  then reject anything still unknown, loudly, reading by reading.

## Decision
- **Adapter + strict contract** (`app/contract.py`, written down in `docs/api.md`). Known changes are adapted and
  reported in the result (`"adapted": ["SpO2 -> spo2"]`); anything else rejects that one reading, with every
  problem named, in the response and the audit log. One bad reading does not block the rest of a batch.
  Glucose is converted from mmol/L to mg/dL (× 18.016), because 2.8 mmol/L read as 2.8 mg/dL would be an
  impossible value instead of a dangerous low.
- **Who may change a limit, and how** (R10): only the patient's own clinician (`403` otherwise, as before), with a
  **required reason** that is stored in the audit log, and only within ranges that could be a clinical choice
  (e.g. SpO2 75–98%); an upside-down pair (low ≥ high) is refused. This follows the RCP's NEWS2 guidance that a
  competent clinical decision maker sets a patient's target and records it.
- **Silence is a signal:** the API returns when oxygen was last measured (`last_spo2`). If readings still arrive
  but oxygen has not for 3 of the device's oxygen intervals (at least 15 minutes: 30 min for a smartwatch,
  90 min for a fitness band), the patient shows as **"No oxygen data"** (purple) instead of Stable, with a
  banner on their page. No readings at all for 5 minutes stays **"No signal"**.
- **Trend charts show gaps:** the line breaks where there were no readings for longer than three smoothing
  periods or three device intervals; it is never joined across the gap.

## Polling (how fast an alert reaches the screen, and at what cost)
The dashboard asks the API again every **10 seconds** (Streamlit fragments), only for the open page. *(Since ADR 10 the portal asks every 5 s on the board and 10 s on a patient page, and only redraws what changed.)*
- **Delay:** an urgent reading is sent by the phone at once (ADR 2), stored and alerted within a second, so it
  reaches an open dashboard within about 10 seconds. That is far inside the 10-minute escalation (ADR 4).
- **Cost:** about 3–5 small requests per refresh per clinician (patient list, the chosen patient's readings,
  alerts, limits), so roughly 20–30 requests a minute per clinician: trivial for 3 clinicians, and still small
  for a trust with 100.
- **Push instead** (WebSockets or server-sent events) would deliver in under a second with no wasted requests,
  but needs a different front end. For a prototype, 10-second polling is simple, fast enough and honest about
  its cost. With a real front end, push for alerts and polling for charts would be the next step.

## Evidence
`tests/test_contract.py` (10 tests, all pass), following the test pyramid:
- unit: the adapter renames `SpO2` and converts glucose units; the contract names every problem
- contract (API seam): an app-2.0 reading keeps its 86.7% oxygen; an unknown field is rejected loudly and nothing
  is stored; an unknown glucose unit is rejected; one bad reading does not block a batch
- end to end: a reading from the phone gateway, in the app-2.0 format, reaches the clinician's history with
  SpO2 86.7 and the same message ID (the "tracking number" through every part)
- limits: no reason, an impossible value or an upside-down pair is refused (`422`); a valid change is saved
  with its reason in the audit log
- missing data: the patient list reports when oxygen was last measured

Live check, 16 Nov 2026: the running system (Docker) stored 43,321 simulated readings with **0 rejected**,
so the stricter contract does not refuse anything the real phones send.

## Consequences
- A future app change that is not in the adapter will be **refused loudly**, not silently half-read. The cost is
  that those readings are lost until the adapter is updated: the audit log and the "No signal" state show it
  within minutes.
- Limit changes are slower (a reason is required) but every change can be explained later.
- The dashboard has a fifth state, "No oxygen data", which clinicians must learn.
