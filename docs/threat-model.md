# Threat model (STRIDE) for Smart Vitals

Method: draw the system as a data-flow diagram, mark the **trust boundaries** (where data crosses from something
we do not control into something we do), and ask the six STRIDE questions at each one (Shostack, 2014).
Updated 30 Nov 2026 for the doctor's portal (ADR 10) and the Week 10 controls (ADR 11).

## Data-flow diagram

```mermaid
flowchart LR
  subgraph OUT1["Outside our control (TB1: phones can be lost or copied)"]
    W["Wearable kit<br/>watch, BP bracelet, glucose sensor"] --> P["Patient's phone<br/>edge/gateway.py"]
  end
  subgraph OUT2["Outside our control (TB2: shared PCs, copied tokens)"]
    B["Clinician's browser"]
  end
  subgraph MED["MedLink: Docker containers"]
    N["portal (nginx)<br/>no database access"] --> A["api (FastAPI)<br/>app/"]
    A --> D[("SQLite<br/>readings, alerts, audit")]
    M["model file<br/>TB3: whoever can write models/"] --> A
  end
  P -- "HTTPS in a deployment<br/>X-Device-Id + its own key" --> A
  B -- "log-in, then token" --> N
```

TB4 (data leaving MedLink, e.g. research exports) does not exist in the prototype: nothing is exported.

## STRIDE at each boundary

| Boundary / element | Threat | Control in Smart Vitals (evidence) | Gap (prototype) |
|---|---|---|---|
| TB1 phone → API | **S**poofing: send readings as another patient | Each phone has its own key (HMAC of the provisioning secret and the patient ID); a phone can only send for its own patient (`test_a_phone_can_only_send_its_own_patients_readings`, `test_a_made_up_or_borrowed_key_is_refused`); refusals audited | Keys are derived from one provisioning secret: if it leaks, rotate it and re-key every phone |
| TB1 phone → API | **T**ampering / replay | One ID per patient-minute: a replay is ignored (T10); impossible values become sensor errors (T9); strict contract (ADR 7) | No message signing; plain HTTP on the laptop (HTTPS/TLS in a deployment) |
| TB2 browser → portal | **S**poofing a clinician | Salted PBKDF2-SHA256, 600,000 rounds (OWASP minimum); random session token, 8-hour shift; failed log-ins audited (`test_passwords_are_salted_and_slow`) | No MFA and no rate limiting: a guessed password works. The Week 10 class project showed lockout lets an attacker lock a clinician out, so MFA is the right next step |
| TB2 | **I**nformation disclosure: XSS steals the token | Strict Content-Security-Policy (no inline script or style), every value escaped, token only in the tab's sessionStorage, `nosniff`, no referrer (`test_portal_is_served_with_a_strict_security_policy`) | A token copied from an unlocked shared PC is valid until it expires; no "log out everywhere" |
| api | **E**levation of privilege / BOLA: read another clinician's patient | Ownership check on every endpoint that takes a patient or alert ID → 403 + audit (T4); the portal has no database access | No admin role (not needed for the prototype) |
| api | **R**epudiation: "I never changed that limit" | Audit log of log-ins, views (once per 30 min), refusals, acknowledgements, limit changes **with a required reason** | Audit log is not tamper-proof (append-only storage would be) |
| TB3 model file | **T**ampering: a swapped or changed model | SHA-256 fingerprint in the model card, checked **before** loading; any change stops the API (`test_a_swapped_or_changed_model_file_is_refused`) | The fingerprint sits next to the file: an attacker with write access to both could change both (sign it in a deployment) |
| api, database | **I**nformation disclosure: stolen database | Passwords only as hashes; pseudonymous IDs and letter labels, no names; no addresses or dates of birth; location only with Critical alerts | Not encrypted at rest |
| api | **D**enial of service: a flood of readings or log-ins | Batching on the phone; contract rejects malformed readings early | No rate limiting or API gateway |
| api | **T**ampering with what clinicians see: the demo switch makes patients deteriorate | Off unless `DEMO_CONTROLS=1`; needs a logged-in clinician; only names that clinician's own patients; every switch audited; the alerts still come from readings through the normal path (`tests/test_demo.py`) | It is on in the presentation's `docker-compose.yml`: delete that line before any real use |
| Repository | **I**nformation disclosure: secrets in Git | `.env`, raw data and the database are git-ignored; nothing secret in `docker-compose.yml` | Compose secrets (`/run/secrets`) would be tidier than environment variables |

## What I would fix first
1. **MFA (TOTP) for clinicians**: it turns a guessed password into a failed log-in without the lockout denial of service.
2. **HTTPS everywhere** and signed model files in a deployment.
3. **Rate limiting** at an API gateway.
4. **Remove the demo controls** (`DEMO_CONTROLS`) from any real deployment.
