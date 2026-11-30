# ADR 11: Lock the doors, check the model can be trusted, add a safety net

**Status:** accepted
**Date:** 30 November 2026

## Context
Week 10 (security, privacy, trust) and Week 11 (ethics, sustainability) asked three questions of the finished
system: can an attacker get in or feed it false data; can the model be trusted for every group and when a sensor
fails; what does it cost the planet. Checking the project against them found:
- every phone shared **one** device key: a lost phone could send readings for any patient (spoofing, BOLA on ingest);
- the model file was loaded without checking it was the one we tested (tampering);
- passwords used 200,000 PBKDF2 rounds, below OWASP's 600,000;
- the trust scorecard (`experiments/trust_scorecard.py`) showed the bedside model is fair across age and sex but
  **catches only 2% of Critical hours when blood pressure is missing**, and 27% without SpO2.

## Decisions
1. **One key per phone** (`app/security.device_key`): HMAC of the provisioning secret and the patient ID, sent as
   `X-Device-Id` + `X-Device-Key`. A phone may only send its own patient's readings; anything else is rejected and
   audited. Chosen over a stored key table because nothing extra is stored and a phone can be re-keyed by rotating
   the provisioning secret.
2. **Model fingerprint:** the SHA-256 of the model file is kept in its card and checked before `joblib.load` (which
   can run code). A changed file stops the API: failing loudly is safer than silently missing emergencies.
3. **600,000 PBKDF2 rounds.** Existing hashes keep working because each hash stores its round count.
4. **Safety net for the bedside model:** when SpO2 or blood pressure is missing, NEWS2 points of the vitals still
   measured also decide (5 or more = alert, NEWS2's "urgent response" level).
5. **Not now: MFA and rate limiting.** MFA is the right answer to password guessing (lockout lets an attacker lock a
   clinician out), but it would complicate the live demo; it is first on the list in the threat model.

## Evidence
| | All sensors | SpO2 missing | BP missing | Hours flagged |
|---|---|---|---|---|
| Bedside model, hospital A | 94.8% | 26.6% | 2.3% | 0.68% |
| **+ safety net**, hospital A | 94.8% | **60.1%** | **49.7%** | 0.79% |
| Bedside model, hospital B | 90.6% | 23.7% | 8.2% | 0.62% |
| **+ safety net**, hospital B | 90.6% | **58.5%** | **57.6%** | 0.65% |

Tests: `tests/test_security.py` (6): own-patient phones, borrowed or made-up keys refused, a one-byte change to the
model refused, salted slow hashes, the safety net alerts with blood pressure missing and stays quiet when calm.
Documents: `docs/threat-model.md` (STRIDE with a data-flow diagram), `docs/dpia.md`, `docs/model-card.md`,
`docs/results/trust_scorecard.md`, `docs/results/carbon.md`.

## Consequences
- The safety net catches about half of the emergencies the model alone would miss when a sensor drops out, not all
  of them: the "No signal" / "No oxygen data" states and the clinician's own limits stay important.
- Keys are derived from one secret: if it leaks, every phone must be re-keyed (stated in the threat model).
