# Data Protection Impact Assessment (short form) — Smart Vitals

A DPIA is required before processing that is likely to result in a high risk to people (UK GDPR Article 35):
Smart Vitals processes **health data (special category data, Article 9) continuously, at scale, from connected
devices, with automated decision support**, which the ICO lists as likely high-risk. This is a short DPIA for the
prototype, following the ICO's structure. No real patient data is used anywhere (R7): training and testing use open,
de-identified PhysioNet datasets; the live system uses simulated patients labelled Patient A to Patient M, with no names.

## 1. The processing
- **Purpose:** spot early signs of deterioration in MedLink patients with chronic conditions and alert their own
  clinician, so they can act before a crisis (direct care).
- **Data:** patient ID and a letter label (Patient A), age band, conditions, device kit; vital signs (heart rate, SpO2, breathing
  rate, blood pressure, glucose, skin-temperature change, rhythm), activity (asleep, working, walking), alerts,
  clinician actions. **Location only** with an urgent reading, stored only with a Critical alert.
- **People:** patients (often older and unwell), clinicians.
- **Recipients:** only the patient's assigned clinician. No researchers or third parties.
- **Retention (proposed for a deployment):** minute-level readings 90 days, then hourly summaries; alerts and the
  audit log kept with the clinical record.

## 2. Lawful basis (for an NHS trust in a real deployment)
- Article 6(1)(e) **public task**, and Article 9(2)(h) **health or social care**, with the common-law duty of
  confidentiality met through direct care. Consent is not the basis, but patients are told plainly what is collected
  and can pause monitoring.

## 3. Necessity and proportionality
- **Data minimisation:** no address, date of birth or NHS number in the system; age bands; each patient gets only the
  devices their condition needs (ADR 9); location only in an emergency.
- **Accuracy:** sensor errors and impossible values are set aside (R9); the strict contract stops misread fields (ADR 7).
- **Transparency:** every alert says why; the model card states what the system can and cannot do.

## 4. Risks and measures

| Risk to people | Likelihood / severity | Measures | Residual |
|---|---|---|---|
| A clinician sees a patient who is not theirs | Possible / high | Ownership check on every request, 403 + audit (T4) | Low |
| Account taken over (guessed or reused password) | Possible / high | Slow salted hashes, short sessions, audit; **MFA recommended** | Medium until MFA |
| Health data leaked from a stolen database or backup | Unlikely / high | Hashes, pseudonymous IDs, no addresses; encrypt at rest in a deployment | Medium |
| Re-identification from exported data | n/a in prototype | Nothing is exported; any research export would be generalised (k-anonymity) and approved first | Low |
| Missed deterioration (harm from the system's silence) | Possible / severe | Recall-first model, safety net when a sensor drops out, "No signal" and "No oxygen data" states, escalation, the clinician decides (model card, trust scorecard) | Medium: no system catches every emergency |
| Unfair performance for some groups (e.g. SpO2 on darker skin) | Likely for SpO2 / severe | Recall reported by age and sex; skin-tone bias named (DHSC, 2024); clinicians told SpO2 may overestimate | Medium: not testable with these datasets |
| Feeling watched (24/7 monitoring, location) | Possible / medium | Location only in emergencies; activity, not GPS; right to pause | Low |
| Digital exclusion (no smartphone, signal or skills) | Likely / medium | No patient app needed; the phone buffers on weak signal; loaned devices; usual care continues | Medium |

## 5. Breaches
The 72-hour rule (Article 33): contain (revoke sessions, rotate the provisioning secret and keys), assess with the
audit log, tell the ICO within 72 hours if people's rights are at risk, tell the people affected if the risk is high
(Article 34), and record the decision either way.

## 6. Outcome
Proceed **as a prototype** with simulated data. A real deployment needs this DPIA completed with the Trust's Data
Protection Officer, MFA, encryption at rest, HTTPS, the retention schedule above, and clinical safety cases
(DCB0129/DCB0160) because the software informs clinical decisions (MHRA medical device rules).
