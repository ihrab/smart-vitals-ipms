# Ethics, security, privacy and sustainability checklist (Output 3, LO3)

For each item: the risk, and what this design does about it. Sources in `docs/report/references.md`.

## Data protection (R5, R7)
- [x] **No real patient data anywhere.** Training/testing: open, de-identified PhysioNet datasets (CC BY 4.0, ODbL), cited and kept out of GitHub; live data: my simulator; demo patients and clinicians are invented.
- [x] **Health data is special category data under UK GDPR (Article 9).** A real MedLink system would need a lawful basis (Article 6(1)(e) public task for an NHS trust, plus Article 9(2)(h) health care), a **Data Protection Impact Assessment** (high-risk processing of health data at scale, ICO guidance), and compliance with the NHS Data Security and Protection Toolkit.
- [x] **Data minimisation:** patient IDs (P001), age bands not dates of birth, no addresses. The demo patients have **made-up names**: a clinician must know who they are calling, so a real system would hold the name, but only in the clinical record and never on the phone or in a reading. The **patient view** shows a patient only their own readings and whether their care team was alerted (not the model's risk numbers, which need a clinician to explain); it has its own sessions, so a patient token cannot open any clinician endpoint (tested). Demo patients share the demo password: a deployment would use NHS login or one-time codes. **Location** is attached only to urgent readings and stored only with a Critical alert, never with routine readings (tested). Respiration and other data the system does not need are not collected.
- [x] **Storage limitation:** the prototype keeps everything for the demo. A deployment would set a retention period (e.g. raw minute data aggregated after 90 days, alerts kept with the clinical record) and give patients their rights of access and erasure where they apply.

## Security (R5) – threat model (STRIDE)

| Where | Threat | What the design does | Still open (prototype) |
|---|---|---|---|
| Phone → API feed | **Spoofing:** fake readings sent for a patient | Device key required (`X-Device-Key`, compared in constant time); typed and range-checked input | One shared key for all phones; a deployment needs a key or certificate per device |
| Phone → API feed | **Tampering / replay:** a message resent or altered | Unique `message_id`: a replay is ignored; impossible values rejected | No message signing; no TLS locally |
| API | **Elevation of privilege:** a clinician reads another clinician's patient | Ownership check on every patient endpoint → HTTP 403, written to the audit log (tested) | No admin role yet |
| API | **Spoofing a clinician:** password guessing | PBKDF2-SHA256 with salt, 200,000 rounds; constant-time comparison; failed log-ins audited; sessions expire after 8 hours | No rate limiting or MFA |
| Database | **Information disclosure:** stolen database file | Passwords only as hashes; pseudonymous IDs; database outside the repository | Not encrypted at rest |
| Repository | **Information disclosure:** secrets or data on GitHub | `.env`, `data/raw/`, `data/processed/` and the database are in `.gitignore` (checked with `git check-ignore`) | – |
| Dashboard | **Repudiation:** "I never changed that limit" | Audit log of log-ins, views, refusals, acknowledgements and threshold changes, with who and when | Audit log is not tamper-proof |
| Model | **Tampering:** a poisoned or swapped model | Model file versioned in git with its description file; library versions pinned | No signature check on load |
| Whole system | **Denial of service:** flood of readings | – | No rate limiting; a deployment would add an API gateway |

- [x] Containers run as a non-root user. Traffic would use HTTPS / MQTT over TLS in a deployment; the local prototype uses plain HTTP on 127.0.0.1, which is stated as a limitation.

## Safety and fairness
- [x] **Missed Critical vs false alarm.** The design favours safety: the Critical threshold was lowered to reach recall ≥ 0.90 (0.948 / 0.906 / 0.953 on three test sets), accepting precision of 0.70–0.82. Alarm fatigue (a recognised hazard: Sendelbach and Funk, 2013) is then reduced by one alert per episode, activity context and per-patient limits, not by missing more Criticals.
- [x] **Fairness.** Recall for Critical is 0.936–0.967 across age (under 65 / 65+) and sex on unseen patients. Not tested: ethnicity and skin tone. Optical SpO2 can overestimate oxygen in patients with darker skin (Sjoding et al., 2020), so a wrist-SpO2 system could miss hypoxia in exactly those patients: a serious equity risk that a deployment must test before use.
- [x] **Transparency.** Every alert shows the vitals, their NEWS2 points and P(Critical); the clinician decides, not the model, and can acknowledge or change limits.
- [x] **Labels from a rule.** The model largely re-learns the NEWS2-based rule; the sepsis check shows a much weaker link to real outcomes (14.1% vs 9.5% of patients alerted). The report says this clearly.
- [x] **Not a medical device.** The README and dashboard say it is an educational prototype. In the UK, software that informs clinical decisions is regulated by the MHRA as a medical device, and NHS deployment would need DCB0129/DCB0160 clinical safety cases.

## Sustainability and society
- [x] **Energy and battery.** Stable readings are batched: 4,680 readings needed 1,098 radio messages instead of 4,650 (−76%), saving phone battery and network energy. The chosen model is 0.24 MB and classifies 1,000 readings in about 5 ms; training took 3.3 s on a laptop, so retraining has a negligible carbon cost compared with the random forest (39× larger, 10× slower to run).
- [x] **Edge vs cloud trade-off.** Edge-only would send even less (293 messages) and keep raw data on the phone, but gives clinicians no history; the split design is the balance (ADR 2).
- [x] **Digital exclusion.** Patients without a smartphone, signal, data allowance or digital skills could be left out, and these overlap with older and poorer patients who often have the most chronic conditions. Mitigations: a loaned phone or LTE watch, SMS fallback, and keeping usual care for people who cannot use the system.
- [x] **Surveillance and autonomy.** 24/7 monitoring can feel intrusive. Location only in emergencies, clear consent, and the right to pause monitoring (e.g. at night) respect patient autonomy (Floridi, 2013).
