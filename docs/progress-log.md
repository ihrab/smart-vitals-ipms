# Progress log

One line a week, before the studio check-in: what did I do, what is next, what is blocking me?

| Week | What I did | Requirements done | What is next | What is blocking me |
|---|---|---|---|---|
| 7 | Read the brief; chose the design: 24/7 wearable kit, phone gateway, cloud model | – | Design plan, data | – |
| 8 | Repository on GitHub; design plan; open ICU datasets (Challenge 2019, eICU demo) with download script; NEWS2-based labelling rule with tests; notebook 01 (forest: recall for Critical 0.474); notebook 02 (four models, gradient boosting with tuned threshold: 0.948 / 0.906); FastAPI service, SQLite, alerts, access control; phone gateway; simulator; Streamlit dashboard; Docker files; edge-vs-cloud experiment; eICU external test (0.953); documentation and ADRs 1–5. 42 tests pass | R1–R10; R11 except running Docker | Install Docker Desktop and run T12; screenshots; write the report; rehearse the demo | Docker Desktop not installed yet |
| 9 | Smartwatch-first redesign (13 patients, watch score, ADR 6); progress presentation; Docker Desktop installed, whole system runs in Docker (T12 passed); Week 9 seams: adapter + strict contract, limit changes need a reason and a possible value, "No oxygen data" state, chart gaps, polling cost (ADR 7). 62 tests pass. Check-in: weakest requirement was R9 (silent `SpO2` failure) → fixed | R1–R11 | Approve and build the new dashboard design; write the report; design plan form | Tests no longer run on Windows itself (Smart App Control blocks a scikit-learn file): run them in Docker instead |
| 10 | | | | |
| 11 | | | | |
| 12 | | | | |
| Deadline: Fri 11 Dec, 4 pm | | | | |
