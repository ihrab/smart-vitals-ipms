# ADR 10: The doctor's portal: a web app in its own container, with the logic on the server

**Status:** accepted
**Date:** 17 November 2026

## Context
The Streamlit dashboard (ADRs 3 and 8) worked, but in use it was not good enough for a live clinical setting:
Streamlit redraws the whole page on every refresh, so the page flickered and jumped, and the logic that decided a
patient's state lived in the dashboard where it was not tested. An audit on 17 Nov also found real problems that a
tidy page would have hidden (ADR 9, `tests/test_feed.py`). The client chose the triage board (Act now / Keep an eye
/ Stable) for the main page and a one-timeline "patient story" for each patient, from four designs.

## Options considered
- Keep Streamlit and polish it: fastest, but it always redraws the whole page
- A JavaScript framework (React, Vue) with a build step: smooth, but adds a toolchain and many dependencies
- **A small single-page app with no framework and no build step, served by its own container**

## Decision
- **Portal** (`portal/`): plain HTML, CSS and JavaScript (about 700 lines, no libraries). It polls the API every
  5 s (board) or 10 s (patient page) and **redraws a part of the page only when its data changed**, so nothing
  flickers and the scroll position and hover line survive a refresh. Charts are drawn as SVG by the portal itself,
  so a gap in the data stays a gap.
- **Logic on the server** (`app/insights.py`, endpoints `/overview`, `/patients/{id}/story`, `/accuracy`): the
  patient's state and its reason, changes from the patient's own usual, sparklines, the timeline's events (alerts,
  acknowledgements, signal losses the phone covered, charging, rhythm episodes, limit changes) and the score
  breakdown. All of it is unit-tested; the browser only draws it.
- **Personal baseline (new):** each measurement is compared with the patient's own median over the previous day,
  in plain words ("Breathing 24/min (up from usual 16)"). It explains; it never raises or silences an alert.
- **Own container** (`Dockerfile.portal`): nginx serves the three files and passes API calls to the `api`
  container. It runs as an ordinary user and never touches the database (the Week 9 "third service").
- **Security:** a strict Content-Security-Policy (only the portal's own files; no inline scripts or styles, so an
  injected script cannot run), every value from the server is escaped before it is shown, the token is kept for
  the browser tab only (sessionStorage), `nosniff`, no referrer, and no caching of stale code.
- **One view per 30 minutes** is written to the audit log, not one per automatic refresh.

## Evidence
- `tests/test_portal.py` (9 tests): states, changes from usual, gaps in sparklines, charging and signal-loss
  events, exercise not flagged, the board shows only my patients, the story is one timeline and its view is audited
  once, the portal is served with the security policy.
- Reviewed in the browser on 17 Nov 2026 in a private copy with the scripted emergency: the alert reached the board
  within seconds of the reading (14:30), Acknowledge moved the patient to Keep an eye, the readings the phone kept
  during the signal loss joined the acknowledged alert without a new page, and the timeline showed the whole story.
  Review findings fixed the same day: repeat alerts after Acknowledge (ADR 4 update), audit flooding, exercise
  shown as "Keep an eye", the hover line lost on refresh, the alert count not updating on other pages.

## Consequences
- Polling, not push: up to 5-10 s from reading to screen, well inside the 10-minute escalation (ADR 7).
- No framework means more hand-written code to maintain, but nothing to install, update or audit for the front end.
- The patient-facing view built earlier was removed: the client does not need a patient portal.

## Update, 1 December 2026: patient-first redesign and the emergency alert
**Context.** In review the client found the triage board put alerts first and the patient second, and asked for a
calmer, more minimal, patient-first portal with a stronger alarm. The client wrote a redesign brief, which was
checked against the system before building: every action in
it already existed, and nothing was added that the server does not support.

**Decision.**
- **Overview** replaces the triage board as the main screen: one patient's workspace (about 70% of the width) with a
  status panel, vital cards, one history chart and folded detail panels, and a compact patient picker beside it.
  Tabs: Overview, Patients, Alerts, Accuracy, Activity log. Style: "Liquid Glass" in the MedLink palette.
- **One main button per screen.** The status panel carries Acknowledge only when there is an open alert; Change
  limits is always the quieter second action.
- **Centre-screen emergency overlay** for a new Act now alert, on every tab, with a red background and a repeating
  three-pulse tone made with the Web Audio API (no sound file, no outside service). It shows the patient, the
  reason, the vitals at the alert, their limit, when it started, the readings in the episode and the escalation
  countdown. Only Acknowledge closes it (no dismiss), the rest of the page is made inert while it is open, and focus
  stays on the button. Several open alerts are queued, escalated ones first.
- **No duplicate alarms:** the overlay follows the server's alert ID. An episode is one alert (ADR 4), so a refresh
  never raises it again; a new episode, or the one reminder an hour after acknowledgement, is a new ID and a new alarm.
- **Browser sound rules:** browsers block sound until the user has clicked or typed. The log-in click allows it; after
  a page reload the overlay asks for one click on its message.
- Icons are drawn by the portal itself, not loaded from an icon library, so the security policy stays unchanged.

**Evidence.** Reviewed in the browser on 1 Dec 2026 in a private copy with the scripted emergency: the overlay
opened on the Accuracy tab when Patient C's alert arrived (SpO2 82 below limit 88), the countdown ran, the tone
played, Acknowledge closed it and opened Patient C (now Keep an eye), the alert moved to Acknowledged, an impossible
limit (oxygen below 150%) was refused with a plain message, and the phone layout had no sideways scrolling.

**Consequences.**
- A modal that cannot be dismissed risks "acknowledge to silence it". Mitigations: acknowledging is recorded in the
  activity log with who and when, the overlay shows the key values so the decision is informed, the patient opens
  straight after, and the reminder an hour later still applies.
- The tone depends on the browser and the device volume; it supports, never replaces, the escalation on the server.

## Update, 7 December 2026: demo switch and a calmer Overview
**Context.** For the live presentation the client asked for a switch that makes alerts appear on demand, instead of
waiting about 15 minutes for the scripted emergency, and for fewer controls on the Overview.

**Decision.**
- **Demo switch** in the top bar, shown only when the API runs with `DEMO_CONTROLS=1` (set in `docker-compose.yml`;
  without it the endpoints answer `404` and the switch is hidden). Switched on, the API names two of the clinician's
  patients with no alert in the last 90 minutes (a COPD patient first). The simulator reads that once a minute
  (`GET /demo/state`, with a phone's key) and makes those patients' simulated bodies deteriorate, two minutes apart.
  Their readings then take the normal path (phone, `/ingest`, kit score or limits, alert), so **no alert is written
  by hand**: the demo shows the real system working. Switched off, the patients recover; an alert already raised
  still has to be acknowledged. Every switch is in the audit log.
- Why 90 minutes: a patient alerted recently is in an episode (ADR 4), so their new readings would only join it and
  no new alert would pop up. Choosing other patients keeps a second run (rehearsal, then the real thing) working.
- **Overview:** the bell is gone (the open-alert count is on the Alerts tab) and the three detail boxes are one box
  with three tabs (What happened, Why this status, Personal limits).
- **Menu:** three tabs (Overview, Patients, Alerts). Accuracy and Activity log are off the menu at the client's request,
  but still open by address (`#/accuracy`, `#/log`); the audit log is recorded exactly as before.

**Evidence.** `tests/test_demo.py` (4 tests): off unless enabled, picks two of my patients COPD first and is
audited, skips a recently alerted patient, the simulator applies a switch once and recovers when it is turned off.
In the browser on 7 Dec 2026: switched on at 12:29, Patient C's alert (SpO2 84 below limit 88) popped up at 12:31,
Patient A's (heart rate 138) at 12:33 as "Alert 1 of 2", both acknowledged and listed under Acknowledged.

**Consequences.** A demo control is an extra way to change what the system shows, so it is off by default, needs a
logged-in clinician, is audited, and is a line to delete before any real deployment (threat model).

## Update, 7 December 2026 (later): a smaller pop-up that can wait while you look
**Context.** In use the client found the full-screen red overlay too forceful: it blocked everything until
Acknowledge was clicked. This was the risk noted above ("acknowledge to silence it").

**Decision.** The pop-up is a compact card with no red full screen, and two buttons: **Acknowledge alert** and
**View patient first**. The second (or Escape) is not a dismissal: it opens the patient and keeps the alert as a red bar
under the menu on every page (patient, reason, countdown, Open patient, Acknowledge), with the tone slowed to one
reminder every 20 seconds. A newer alert still pops up. Only acknowledging removes the alert. The countdown's text is
filled in by a one-second timer, so the 5-second refresh no longer redraws the bar or the status panel under the
pointer (found in testing: a click could land on a button that had just been replaced).

**Evidence.** In the browser on 7 Dec 2026 with the demo switch: Patient C's pop-up at 19:46, "View patient first"
opened Patient C with the red bar, Patient A's alert still popped up at 19:47, A acknowledged from the pop-up and
C from the bar after 20 seconds of refreshes; no open alerts left, both patients Keep an eye.

## Update, 8 December 2026: a new look, a side menu and a simpler Overview
**Context.** Reviewing the portal screen by screen, the client found it too busy and too similar to other student
projects: a top bar full of buttons, a common logo, large panels, a history chart that needed a legend to read, and
detail boxes nobody used. Each change was shown as a clickable mock-up first and approved before it was built.

**Decision.**
- **Menu on the left:** a slim bar of icons that slides open when the pointer (or keyboard focus) reaches it, holding
  Overview, Patients, Alerts (with the open-alert count), Demo mode, Log out and who is logged in. Nothing at the top.
  On a phone it becomes a bar along the bottom.
- **Look:** black background with a faint dot grid and a soft dark-orange glow at two edges; dark orange is the one
  brand colour (selected menu item, selected patient, main button, history line, logo). Status colours are kept apart
  from it: Act now red, Keep an eye yellow, Stable green, No signal grey. Every text colour passes WCAG AA contrast.
  Fonts: Geist for text and numbers, Instrument Serif for names and titles.
- **Logo:** the pulse icon's heartbeat drawn in pixels on a dark orange tile, with a light running along it.
- **Overview:** a smaller name with only the ID and condition; the live-connection block and the monitoring-kit panel
  are gone; the status is one slim strip; the vital cards are compact, with a two-hour trend line, the usual value
  and a Low/High flag only when abnormal; they rise in and their numbers count up when a patient opens.
- **History:** "Monitoring history" and "Patient history" are folded sections, closed until clicked. The chart shows
  one measurement at a time, with the personal limit, the usual value and each alert named on the chart, so there is
  no legend; hovering reads a value. "Why this status" and "Personal limits" were removed from the screen at the
  client's request (the score is still worked out and logged on the server; limits are still set with Change limits).
- Motion respects the reduced-motion setting, and the security policy is unchanged: no inline styles or scripts
  (positions and animation delays are set from the script).

**Evidence.** In the browser on 8 Dec 2026 (private copy, port 8081): log-in page, Overview for Patient A (status
strip, five cards, Monitoring history with two alerts marked and "98% · 12:30" on hover, Patient history), the menu
opening on hover, Patients and Alerts pages, and Demo mode switched on from the menu with its notice. Patient C's
alert popped up at 22:49 (SpO2 86 below limit 88); View patient first gave the red bar at the top, Acknowledge moved C
to Keep an eye; Patient A's alert followed at 22:53 and was acknowledged; Demo mode was switched off. At phone width
(375 px) the menu sat along the bottom with no sideways scrolling. All 95 automated tests pass.
