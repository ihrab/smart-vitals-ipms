/* Smart Vitals doctor's portal: a small single-page app with no build step and no libraries.
 *
 *  #/               triage board: Act now | Keep an eye | Stable (updates every 5 s)
 *  #/patient/P003   one patient's day on one timeline, every measurement, what happened, limits
 *  #/alerts         every alert, with Acknowledge
 *  #/accuracy       measured results on real, unseen patients
 *  #/log            my audit trail
 *
 * Smooth by design: the server works out states and changes (app/insights.py); this page only draws them, and it
 * only redraws a part of the page when that part's data has actually changed. Every value from the server is
 * escaped before it is shown, and the page's security policy forbids inline scripts and styles (app/main.py).
 */
"use strict";

const PERIOD = { board: 5000, patient: 10000, alerts: 5000, accuracy: 60000, log: 15000 };
const VIEWS = {};
const S = { token: sessionStorage.getItem("sv-token"), name: sessionStorage.getItem("sv-name"),
            route: null, timer: null, gen: 0, painted: {}, hours: 24, alertsFilter: "open", logFilter: "", story: null,
            accuracySet: null };

// ---------- small helpers ----------
const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
const ESC = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ESC[c]);
const ms = iso => new Date(iso).getTime();
const clock = iso => new Date(iso).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
const dayClock = iso => new Date(iso).toLocaleString("en-GB", { weekday: "short", hour: "2-digit", minute: "2-digit" });
function ago(iso) {
  const s = Math.max(0, (Date.now() - ms(iso)) / 1000);
  if (s < 90) return `${Math.round(s)} s ago`;
  if (s < 5400) return `${Math.round(s / 60)} min ago`;
  return `${(s / 3600).toFixed(1)} h ago`;
}
const pct = v => v == null ? "–" : `${Math.round(v * 100)}%`;
const titleCase = t => t ? t[0].toUpperCase() + t.slice(1) : t;
function conditions(text) {
  if (!text || text === "none") return "No long-term condition";
  return titleCase(text.split(", ").map(c => c === "copd" ? "COPD" : c).join(", "));
}
const ACTIVITY = { sleeping: "Asleep", resting: "Resting", working: "At work", walking: "Walking or commuting",
                   exercise: "Exercising" };

// What each measurement is called, its unit, and how much of the chart it should at least fill
const M = {
  heart_rate: { k: "Heart rate", u: "bpm", d: 0, span: 30 },
  spo2: { k: "Oxygen", u: "%", d: 0, span: 10, max: 100 },
  resp_rate: { k: "Breathing", u: "/min", d: 0, span: 12 },
  systolic_bp: { k: "Blood pressure", u: "mmHg", d: 0, span: 40 },
  temperature: { k: "Temperature", u: "°C", d: 1, span: 2 },
  glucose: { k: "Glucose", u: "mg/dL", d: 0, span: 60 },
  skin_temp_change: { k: "Skin temperature", u: "°C from usual", d: 1, span: 1.5 },
};
// NEWS2 bands, for colour only (the decisions are made on the server with the same bands)
const BANDS = {
  heart_rate: [[40, 3], [50, 1], [90, 0], [110, 1], [130, 2], [Infinity, 3]],
  spo2: [[91, 3], [93, 2], [95, 1], [Infinity, 0]],
  systolic_bp: [[90, 3], [100, 2], [110, 1], [219, 0], [Infinity, 3]],
  temperature: [[35, 3], [36, 1], [38, 0], [39, 1], [Infinity, 2]],
  glucose: [[53, 3], [69, 2], [250, 0], [400, 1], [Infinity, 2]],
  resp_rate: [[8, 3], [11, 1], [20, 0], [24, 2], [Infinity, 3]],
};
function points(m, v) {
  if (!BANDS[m] || v == null) return 0;
  for (const [upper, p] of BANDS[m]) if (v <= upper) return p;
  return 0;
}
function tone(m, v, target) {
  if (v == null) return "none";
  if (m === "spo2" && target != null && v >= target) return "";
  if (m === "skin_temp_change") return Math.abs(v) >= 1 ? "warn" : "";
  const p = points(m, v);
  return p === 0 ? "" : p < 3 ? "warn" : "crit";
}
function normalBand(m) {
  if (!BANDS[m]) return null;
  let lower = -Infinity;
  for (const [upper, p] of BANDS[m]) { if (p === 0) return [lower, upper]; lower = upper; }
  return null;
}
function value(m, latest) {
  const x = latest[m];
  if (!x) return null;
  if (m === "systolic_bp" && latest.diastolic_bp) return `${Math.round(x.value)}/${Math.round(latest.diastolic_bp.value)}`;
  return m === "skin_temp_change" ? (x.value >= 0 ? "+" : "") + x.value.toFixed(1) : x.value.toFixed(M[m].d);
}

// ---------- talking to the API ----------
async function api(path, options = {}) {
  const r = await fetch(path, { ...options, headers: { "Authorization": "Bearer " + S.token,
                                                      "Content-Type": "application/json", ...(options.headers || {}) } });
  if (r.status === 401) { logout("Your session has ended. Please log in again."); throw new Error("logged out"); }
  if (!r.ok) {
    const e = new Error(`HTTP ${r.status}`);
    e.status = r.status;
    try { e.body = await r.json(); } catch { /* no body */ }
    throw e;
  }
  return r.json();
}

// Redraw a part of the page only when its content changed: no flicker, no lost scroll position
function paint(key, el, html, after) {
  if (!el || S.painted[key] === html) return false;
  S.painted[key] = html;
  el.innerHTML = html;
  if (after) after(el);
  return true;
}

function online(ok) { $("#offline").hidden = ok; }

// ---------- log in / out ----------
function showApp() {
  $("#login").hidden = true; $("#app").hidden = false;
  $("#who").textContent = S.name || "";
  go();
}
function logout(message) {
  clearTimeout(S.timer); S.gen++;
  sessionStorage.clear(); S.token = null; S.painted = {};
  $("#app").hidden = true; $("#login").hidden = false; $("#view").innerHTML = "";
  const note = $("#login-error");
  note.textContent = typeof message === "string" ? message : ""; note.hidden = typeof message !== "string";
  $("#username").focus();
}
$("#login-form").addEventListener("submit", async ev => {
  ev.preventDefault();
  const error = $("#login-error"); error.hidden = true;
  const r = await fetch("/auth/login", { method: "POST", headers: { "Content-Type": "application/json" },
                                         body: JSON.stringify({ username: $("#username").value.trim(),
                                                                password: $("#password").value }) });
  if (!r.ok) { error.textContent = "Wrong username or password."; error.hidden = false; return; }
  const body = await r.json();
  S.token = body.token; S.name = body.display_name;
  sessionStorage.setItem("sv-token", S.token); sessionStorage.setItem("sv-name", S.name);
  $("#password").value = "";
  showApp();
});
$("#logout").addEventListener("click", logout);

// ---------- routing and the refresh loop ----------
function route() {
  const parts = location.hash.replace(/^#\/?/, "").split("/").filter(Boolean);
  if (!parts.length) return { view: "board" };
  if (parts[0] === "patient" && parts[1]) return { view: "patient", id: decodeURIComponent(parts[1]) };
  return { view: VIEWS[parts[0]] ? parts[0] : "board" };
}
function go() {
  clearTimeout(S.timer);
  S.gen++; S.painted = {}; S.route = route();
  const nav = S.route.view === "patient" ? "board" : S.route.view;
  $$("nav a").forEach(a => a.dataset.nav === nav ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current"));
  $("#view").innerHTML = '<div class="skeleton" aria-label="Loading"></div>';
  window.scrollTo(0, 0);
  tick(S.gen);
}
async function tick(gen) {
  try {
    await VIEWS[S.route.view](gen);
    if (S.route.view !== "board" && S.route.view !== "alerts") await alertCount();
    if (gen === S.gen) online(true);
  } catch (e) {
    if (e.message === "logged out") return;
    if (gen === S.gen) online(false);
    console.warn(e);
  }
  if (gen === S.gen) S.timer = setTimeout(() => tick(gen), PERIOD[S.route.view]);
}
window.addEventListener("hashchange", go);

async function alertCount() {        // the red number on "Alerts", on every page
  const open = (await api("/alerts?status=open")).length;
  $("#alert-count").hidden = !open; $("#alert-count").textContent = open;
}
let resizeTimer;
window.addEventListener("resize", () => {
  clearTimeout(resizeTimer);
  resizeTimer = setTimeout(() => { if (S.route?.view === "patient" && S.story) { S.painted.timeline = null; drawTimeline(S.story); } }, 150);
});

function live(latestIso) {
  const on = latestIso && Date.now() - ms(latestIso) < 12 * 60 * 1000;
  $("#live").classList.toggle("on", !!on);
  $("#live-text").textContent = on ? `Live · updated ${new Date().toLocaleTimeString("en-GB")}` : "No live data";
}

// ---------- shared pieces ----------
const STATE_TAG = { "Alert": "Alert", "Keep an eye": "Keep", "No oxygen data": "Oxygen", "No signal": "Signal",
                    "Stable": "Stable" };
const tag = state => `<span class="tag ${STATE_TAG[state]}">${esc(state)}</span>`;

function escalation(alert) {
  if (!alert) return "";
  const left = Math.ceil((ms(alert.created_at) + 10 * 60000 - Date.now()) / 60000);
  return alert.escalated || left <= 0 ? `<span class="escalate">Escalated: not acknowledged for ${Math.round((Date.now() - ms(alert.created_at)) / 60000)} min</span>`
                                      : `<span class="escalate">Escalates in ${left} min</span>`;
}

function sparkline(values, kind) {
  const W = 300, H = 40, known = values.filter(v => v != null);
  if (known.length < 2) return "";
  let lo = Math.min(...known), hi = Math.max(...known);
  const span = M[kind].span / 2;
  if (hi - lo < span) { const mid = (hi + lo) / 2; lo = mid - span / 2; hi = mid + span / 2; }
  const x = i => (i / (values.length - 1)) * W, y = v => H - 4 - ((v - lo) / (hi - lo)) * (H - 8);
  const runs = []; let run = [];
  values.forEach((v, i) => { if (v == null) { if (run.length) runs.push(run); run = []; } else run.push(`${x(i).toFixed(1)},${y(v).toFixed(1)}`); });
  if (run.length) runs.push(run);
  return `<svg class="spark" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" role="img" aria-label="${esc(M[kind].k)} over the last 6 hours">` +
         runs.map(r => r.length > 1 ? `<polyline points="${r.join(" ")}" fill="none" stroke="currentColor" stroke-width="2" vector-effect="non-scaling-stroke"/>` : "").join("") + "</svg>";
}

function num(m, latest, target) {
  const v = value(m, latest);
  const t = latest[m] ? tone(m, latest[m].value, target) : "none";
  return `<div class="num"><div class="k">${esc(M[m].k)}</div><div class="v ${t}">${v == null ? "–" : esc(v)}<span class="u">${v == null ? "" : esc(m === "skin_temp_change" ? "°C" : M[m].u)}</span></div></div>`;
}

// ---------- triage board ----------
function boardCard(p, column) {
  const L = p.latest, target = p.spo2_target;
  const where = p.device === "hospital monitor" ? "Hospital ward" : (ACTIVITY[p.activity] || "In the community");
  const meta = `${esc(p.id)} · ${esc(conditions(p.conditions))} · ${esc(where)}`;
  if (column === "ok") {
    const bits = ["heart_rate", "spo2", "systolic_bp", "glucose"].filter(m => L[m]).map(m => {
      const label = { heart_rate: "♥", spo2: "O₂", systolic_bp: "BP", glucose: "Glu" }[m];
      return `<span class="${tone(m, L[m].value, target)}">${label} ${esc(value(m, L))}${m === "spo2" ? "%" : ""}</span>`;
    });
    return `<a class="card" href="#/patient/${encodeURIComponent(p.id)}">
      <div class="card-top"><span class="card-name">${esc(p.name)}</span><span class="small faint">${esc(where)}</span></div>
      <div class="mini">${bits.join("") || '<span class="faint">No recent readings</span>'}</div></a>`;
  }
  const keys = ["spo2", "heart_rate", L.resp_rate ? "resp_rate" : null, L.systolic_bp ? "systolic_bp" : null,
                L.glucose && !L.systolic_bp ? "glucose" : null].filter(Boolean).slice(0, 4);
  const changes = p.changes.length ? `<ul class="changes">${p.changes.slice(0, 2).map(c => `<li>${esc(c.text)}</li>`).join("")}</ul>` : "";
  const ack = p.alert ? `<button class="btn primary" type="button" data-ack="${p.alert.id}">Acknowledge</button>` : "";
  return `<article class="card" aria-label="${esc(p.name)}">
    <div class="card-top"><span class="card-name">${esc(p.name)}</span>${tag(p.state)}</div>
    <div class="card-meta">${meta}${p.alert ? ` · ${escalation(p.alert)}` : ""}</div>
    <div class="nums">${keys.map(m => num(m, L, target)).join("")}</div>
    <div class="spark-wrap ${column === "act" ? "crit" : "warn"}">${sparkline(p.spark.spo2.some(v => v != null) ? p.spark.spo2 : p.spark.heart_rate, p.spark.spo2.some(v => v != null) ? "spo2" : "heart_rate")}</div>
    <p class="why">${esc(p.alert ? p.alert.reason : p.why)}</p>${changes}
    <div class="card-actions">${ack}<a class="btn" href="#/patient/${encodeURIComponent(p.id)}">Open</a></div>
  </article>`;
}

VIEWS.board = async function board(gen) {
  const data = await api("/overview");
  if (gen !== S.gen) return;
  const cols = { act: [], eye: [], ok: [] };
  for (const p of data.patients) {
    (p.state === "Alert" ? cols.act : p.state === "Stable" ? cols.ok : cols.eye).push(p);
  }
  const alerts = cols.act.length;
  $("#alert-count").hidden = !alerts; $("#alert-count").textContent = alerts;
  live(data.patients.map(p => p.last_reading).filter(Boolean).sort().pop());
  const column = (key, title, empty) => `<section class="col ${key}" aria-label="${title}">
      <div class="col-head"><span>${title.toUpperCase()}</span><span>${cols[key].length}</span></div>
      ${cols[key].length ? `<div class="cards">${cols[key].map(p => boardCard(p, key)).join("")}</div>` : `<div class="col-empty">${empty}</div>`}
    </section>`;
  const html = `<div class="board-head"><h1>${data.patients.length} patients${alerts ? ` · <span class="error">${alerts} need${alerts === 1 ? "s" : ""} you now</span>` : " · nobody needs you right now"}</h1>
      <span class="small faint">Patients move between columns by themselves as their readings change.</span></div>
    <div class="board">${column("act", "Act now", "Nobody needs you right now.")}
      ${column("eye", "Keep an eye", "Nothing to review.")}
      ${column("ok", "Stable", "No stable patients.")}</div>`;
  paint("board", $("#view"), html);
};

// ---------- patient page ----------
function kitChips(story) {
  const L = story.patient.latest, every = story.every, chips = [];
  const lastOf = m => L[m]?.at;
  const device = story.patient.kit;
  device.forEach(name => {
    const m = name === "BP bracelet" ? "systolic_bp" : name === "Glucose sensor" ? "glucose" : "heart_rate";
    const at = lastOf(m);
    const fresh = at && Date.now() - ms(at) < (m === "systolic_bp" ? 4 * 3600e3 : 15 * 60e3);
    chips.push(`<span class="chip ${fresh ? "" : "off"}"><span class="dot"></span><b>${esc(name)}</b><span class="faint">${at ? "last reading " + ago(at) : "no recent reading"}</span></span>`);
  });
  return chips.join("");
}

function storyBanner(story) {
  const p = story.patient;
  if (p.alert) return `<p class="story"><b>Alert · ${clock(p.alert.created_at)} · ${escalation(p.alert)}</b><br>${esc(p.alert.reason)}</p>`;
  const changed = p.changes.length ? " Compared with usual: " + p.changes.map(c => esc(c.text)).join("; ") + "." : " No changes from usual.";
  if (p.state !== "Stable") return `<p class="story"><b>${esc(p.state)}.</b> ${esc(p.why)}.${changed}</p>`;
  return `<p class="story calm"><b>Stable.</b>${changed}</p>`;
}

function panels(story) {
  const p = story.patient, sc = story.score, L = p.latest;
  const parts = sc.parts.map(x => `<div class="kv"><span>${esc(x.name)} ${esc(value(x.measure, L) ?? x.value)}</span><span class="pts p${x.points}">+${x.points}</span></div>`).join("");
  const scoreNote = sc.threshold ? `Alerts when the score is ${sc.threshold} or more on 2 readings in a row.` :
                    "Bedside monitor: the model judges every reading; the score shows which vitals drive it.";
  const scorePanel = `<section class="panel"><h2>Why the score is ${sc.total ?? "–"}</h2>${parts || '<p class="faint">No fresh readings.</p>'}
      <p class="small faint">${esc(scoreNote)} Breathing rate, skin temperature and rhythm are shown, not scored.</p></section>`;
  const usualRows = Object.entries(story.usual).map(([m, u]) => {
    const now = L[m] ? value(m, L) : "–";
    return `<div class="kv"><span>${esc(M[m].k)}</span><span>${esc(now)} <span class="faint">usual ${esc(m === "skin_temp_change" ? (u >= 0 ? "+" : "") + u.toFixed(1) : u.toFixed(M[m].d))}</span></span></div>`;
  }).join("");
  const usualPanel = `<section class="panel"><h2>Now compared with usual</h2>${usualRows || '<p class="faint">Not enough history yet (needs a day of readings).</p>'}
      <p class="small faint">Usual = this patient's own median over the previous day. Explanation only: it never raises or silences an alert.</p></section>`;
  const events = story.events.slice(0, 40).map(e => `<li class="ev-${esc(e.kind)}"><time datetime="${esc(e.at)}">${clock(e.at)}</time><span>${esc(e.text)}</span></li>`).join("");
  const eventsPanel = `<section class="panel"><h2>What happened</h2>${events ? `<ul class="events">${events}</ul>` : '<p class="faint">Nothing to report in this period.</p>'}</section>`;
  return scorePanel + usualPanel + eventsPanel;
}

const LIMIT_FIELDS = [["hr_low", "Heart rate below", "bpm"], ["hr_high", "Heart rate above", "bpm"], ["spo2_low", "Oxygen below", "%"],
  ["sbp_low", "Systolic BP below", "mmHg"], ["sbp_high", "Systolic BP above", "mmHg"], ["temp_high", "Temperature above", "°C"],
  ["glucose_low", "Glucose below", "mg/dL"], ["glucose_high", "Glucose above", "mg/dL"]];

function limitsPanel(story) {
  const L = story.limits;
  const set = LIMIT_FIELDS.filter(([k]) => L[k] != null).map(([k, t, u]) => `${t} ${L[k]} ${u}`).join(" · ") || "No personal limits";
  return `<section class="panel" id="limits"><h2>This patient's own alert limits</h2>
    <p>${esc(set)}</p>
    <details><summary class="muted">Change limits</summary>
      <form class="limits-form" id="limits-form">
        ${LIMIT_FIELDS.map(([k, t, u]) => `<label>${esc(t)} (${esc(u)})<input name="${k}" inputmode="decimal" value="${L[k] ?? ""}"></label>`).join("")}
        <label class="reason">Reason (required: it is saved in the activity log)<input name="reason" required placeholder="e.g. COPD: prescribed oxygen target 88 to 92%"></label>
        <div class="row"><button class="btn primary" type="submit">Save limits</button><span id="limits-msg" role="status"></span></div>
      </form></details>
    <p class="small faint">Only this patient's own clinician can change them; impossible values are refused.</p></section>`;
}

VIEWS.patient = async function patient(gen) {
  const story = await api(`/patients/${encodeURIComponent(S.route.id)}/story?hours=${S.hours}`);
  if (gen !== S.gen) return;
  S.story = story;
  const p = story.patient;
  live(p.last_reading);
  const head = `<a class="back" href="#/">← All patients</a>
    <div class="p-head"><div>
        <div class="p-name">${esc(p.name)} ${tag(p.state)}</div>
        <div class="p-meta">${esc(p.id)} · age ${esc(p.age_band)} · ${esc(conditions(p.conditions))} · ${esc(p.risk_group)} risk ·
          ${p.device === "hospital monitor" ? "Hospital ward" : esc(ACTIVITY[p.activity] || "In the community")}</div></div>
      <div class="p-actions">${p.alert ? `<button class="btn primary" type="button" data-ack="${p.alert.id}">Acknowledge</button>` : ""}
        <button class="btn" type="button" data-scroll="limits">Alert limits</button></div></div>
    ${storyBanner(story)}<div class="kit">${kitChips(story)}</div>`;
  if (!$("#p-head")) {
    $("#view").innerHTML = `<div id="p-head"></div>
      <section class="panel timeline"><div class="tl-top"><h2>Timeline</h2>
          <div class="seg" role="group" aria-label="Time range">${[6, 24, 72].map(h => `<button type="button" data-hours="${h}" aria-pressed="${h === S.hours}">${h === 72 ? "3 days" : h + " h"}</button>`).join("")}</div></div>
        <div id="timeline"></div>
        <div class="legend"><span><i class="band"></i>normal range</span><span><i class="usual"></i>usual for this patient</span>
          <span><i class="limit"></i>own limit</span><span><i class="alert"></i>alert</span><span>a break in a line = no readings</span>
          <span>hover to read every value at one moment</span></div></section>
      <div class="p-grid" id="p-panels"></div><div class="p-grid" id="p-limits"></div>`;
  }
  paint("head", $("#p-head"), head);
  drawTimeline(story);
  paint("panels", $("#p-panels"), panels(story));
  if (!$("#limits-form") || !$("#limits-form").contains(document.activeElement)) {
    paint("limits", $("#p-limits"), limitsPanel(story));
  }
};

// The timeline: every measurement this patient's kit takes, on one shared time axis, with a synchronised hover line
function drawTimeline(story) {
  const holder = $("#timeline");
  if (!holder) return;
  const from = ms(story.from), to = ms(story.now), W = Math.max(300, (holder.clientWidth || 900) - 164), H = 72;
  const t = story.series.t.map(ms);
  const x = time => ((time - from) / (to - from)) * W;
  const target = story.limits.spo2_low;
  const rows = [];

  // what the patient was doing
  const actColour = { sleeping: "rgba(129,140,248,.16)", resting: "rgba(103,232,249,.10)", working: "rgba(103,232,249,.17)",
                      walking: "rgba(179,157,255,.22)", exercise: "rgba(179,157,255,.32)" };
  const segs = story.activity.map(s => {
    const a = Math.max(0, x(ms(s.start))), b = Math.min(W, x(ms(s.end)) + W / (story.hours * 60));
    const label = b - a > 70 ? `<text x="${a + 6}" y="19" fill="#c5d3ea" font-size="11">${esc(ACTIVITY[s.activity] || s.activity)}</text>` : "";
    return `<rect x="${a.toFixed(1)}" y="2" width="${Math.max(1, b - a).toFixed(1)}" height="26" rx="4" fill="${actColour[s.activity] || "#1d2b45"}"/>${label}`;
  }).join("");
  rows.push(`<div class="tl-label"><div class="k">Doing</div></div><div class="tl-row band tl-plot"><svg class="tl-svg" viewBox="0 0 ${W} 30" width="${W}" height="30" role="img" aria-label="What the patient was doing">${segs}</svg></div>`);

  const alertLines = story.alerts.map(a => x(ms(a.measured_at))).filter(v => v >= 0 && v <= W);
  const measures = Object.keys(M).filter(m => story.every[m] != null && story.series[m].some(v => v != null));
  for (const m of measures) {
    const vals = story.series[m], every = story.every[m] || 1;
    const known = vals.map((v, i) => [t[i], v]).filter(([, v]) => v != null);
    const usual = story.usual[m];
    const limits = { spo2: [story.limits.spo2_low], heart_rate: [story.limits.hr_low, story.limits.hr_high],
                     systolic_bp: [story.limits.sbp_low, story.limits.sbp_high], glucose: [story.limits.glucose_low, story.limits.glucose_high],
                     temperature: [story.limits.temp_high] }[m]?.filter(v => v != null) || [];
    let lo = Math.min(...known.map(k => k[1]), ...limits, usual ?? Infinity), hi = Math.max(...known.map(k => k[1]), ...limits, usual ?? -Infinity);
    if (hi - lo < M[m].span) { const mid = (hi + lo) / 2; lo = mid - M[m].span / 2; hi = mid + M[m].span / 2; }
    if (M[m].max != null && hi > M[m].max) { lo -= hi - M[m].max; hi = M[m].max; }
    const pad = (hi - lo) * 0.1; lo -= pad; hi += pad;
    const y = v => (H - 6) - ((v - lo) / (hi - lo)) * (H - 12);
    let svg = "";
    const band = normalBand(m);
    if (band) {
      const top = y(Math.min(band[1], hi)), bottom = y(Math.max(band[0], lo));
      if (bottom > top) svg += `<rect x="0" y="${top.toFixed(1)}" width="${W}" height="${(bottom - top).toFixed(1)}" fill="rgba(62,230,193,.07)"/>`;
    }
    if (usual != null) svg += `<line x1="0" x2="${W}" y1="${y(usual).toFixed(1)}" y2="${y(usual).toFixed(1)}" stroke="#a9b1c2" stroke-dasharray="1 4" opacity=".7"/>`;
    for (const l of limits) svg += `<line x1="0" x2="${W}" y1="${y(l).toFixed(1)}" y2="${y(l).toFixed(1)}" stroke="#ff7a66" stroke-dasharray="5 4" opacity=".8"/>`;
    for (const ax of alertLines) svg += `<line x1="${ax.toFixed(1)}" x2="${ax.toFixed(1)}" y1="0" y2="${H}" stroke="#ff7a66" stroke-width="1.5"/>`;
    const sparse = every >= 60 || known.length < 40;
    if (sparse) {
      svg += known.map(([tt, v]) => `<circle cx="${x(tt).toFixed(1)}" cy="${y(v).toFixed(1)}" r="3.5" fill="#7dd3fc"/>`).join("");
    } else {
      const gap = Math.max(3 * every, 15) * 60000;
      let run = [], prev = null;
      const runs = [];
      for (const [tt, v] of known) {
        if (prev != null && tt - prev > gap) { runs.push(run); run = []; }
        run.push(`${x(tt).toFixed(1)},${y(v).toFixed(1)}`); prev = tt;
      }
      runs.push(run);
      svg += runs.map(r => r.length > 1 ? `<polyline points="${r.join(" ")}" fill="none" stroke="#7dd3fc" stroke-width="1.6" stroke-linejoin="round"/>`
                                        : `<circle cx="${r[0].split(",")[0]}" cy="${r[0].split(",")[1]}" r="2" fill="#7dd3fc"/>`).join("");
    }
    if (m === "heart_rate" || m === "spo2") {        // readings the early-warning check flagged
      svg += vals.map((v, i) => v != null && (story.series.status[i] === "Warning" || story.series.status[i] === "Critical")
        ? `<circle cx="${x(t[i]).toFixed(1)}" cy="${y(v).toFixed(1)}" r="3" fill="${story.series.status[i] === "Critical" ? "#ff7a66" : "#ffb547"}"/>` : "").join("");
    }
    const L = story.patient.latest;
    const now = L[m] ? value(m, L) : null;
    rows.push(`<div class="tl-label" data-m="${m}"><div class="k">${esc(M[m].k)}</div>
        <div class="v ${L[m] ? tone(m, L[m].value, target) : "none"}">${now == null ? "–" : esc(now)} <span class="u faint small">${esc(M[m].u)}</span></div>
        <div class="at" aria-live="off"></div></div>
      <div class="tl-row tl-plot"><svg class="tl-svg" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" role="img" aria-label="${esc(M[m].k)} over the period">${svg}</svg></div>`);
  }
  if (story.every.irregular_rhythm != null) {
    const r = story.series.irregular_rhythm;
    const blocks = r.map((v, i) => v === 1 ? `<rect x="${x(t[i]).toFixed(1)}" y="6" width="${Math.max(2, W / (story.hours * 4)).toFixed(1)}" height="18" fill="#ffb547"/>` : "").join("");
    const any = r.some(v => v === 1);
    rows.push(`<div class="tl-label" data-m="irregular_rhythm"><div class="k">Heart rhythm</div><div class="v small">${any ? "Irregular episodes" : "Regular"}</div><div class="at"></div></div>
      <div class="tl-row band tl-plot"><svg class="tl-svg" viewBox="0 0 ${W} 30" width="${W}" height="30" role="img" aria-label="Irregular rhythm episodes">
        <line x1="0" x2="${W}" y1="15" y2="15" stroke="rgba(255,255,255,.08)"/>${blocks}</svg></div>`);
  }
  // time axis
  const stepH = story.hours <= 6 ? 1 : story.hours <= 24 ? 3 : 12;
  const first = Math.ceil(from / (stepH * 3600e3)) * stepH * 3600e3;
  const ticks = [];
  for (let tt = first; tt <= to; tt += stepH * 3600e3) ticks.push(tt);
  const axis = `<div></div><div class="tl-axis" id="tl-axis"></div>`;
  const html = `<div class="tl-grid" id="tl-grid">${rows.join("")}${axis}<div class="cross" id="cross" hidden><span class="cross-time" id="cross-time"></span></div></div>`;
  const changed = paint("timeline", holder, html, () => {
    const axisEl = $("#tl-axis");
    for (const tt of ticks) {                   // positioned from script: the page's policy allows no inline styles
      const s = document.createElement("span");
      s.textContent = story.hours > 24 ? dayClock(new Date(tt).toISOString()) : clock(new Date(tt).toISOString());
      s.style.left = `${(x(tt) / W) * 100}%`;
      axisEl.appendChild(s);
    }
  });
  if (changed) hoverLine(story, t, from, to);
}

function hoverLine(story, t, from, to) {
  const grid = $("#tl-grid"), cross = $("#cross"), label = $("#cross-time");
  const plot = $(".tl-plot", grid);
  if (!grid || !plot) return;
  const nearest = target => {           // binary search for the reading closest in time
    let lo = 0, hi = t.length - 1;
    while (lo < hi) { const mid = (lo + hi) >> 1; if (t[mid] < target) lo = mid + 1; else hi = mid; }
    return lo > 0 && Math.abs(t[lo - 1] - target) < Math.abs(t[lo] - target) ? lo - 1 : lo;
  };
  const clear = () => { S.hoverAt = null; cross.hidden = true; $$(".tl-label .at", grid).forEach(a => { a.textContent = ""; }); };
  grid.addEventListener("mouseleave", clear);
  grid.addEventListener("mousemove", ev => {
    const box = plot.getBoundingClientRect();
    const px = ev.clientX - box.left;
    if (px < 0 || px > box.width || !t.length) { clear(); return; }
    show(from + (px / box.width) * (to - from));
  });
  if (S.hoverAt != null && S.hoverAt >= from && S.hoverAt <= to) show(S.hoverAt);   // keep the line through a refresh

  function show(when) {
    S.hoverAt = when;
    const box = plot.getBoundingClientRect(), gridBox = grid.getBoundingClientRect();
    const px = ((when - from) / (to - from)) * box.width;
    cross.hidden = false;
    cross.style.left = `${box.left - gridBox.left + px}px`;
    label.textContent = new Date(when).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
    const i = nearest(when);
    for (const el of $$(".tl-label[data-m]", grid)) {
      const m = el.dataset.m, series = story.series[m];
      const reach = Math.max(3, (story.every[m] || 1) * 1.5) * 60000;   // a sparse measurement still counts nearby
      let j = i, best = null;
      for (let k = Math.max(0, i - 400); k < Math.min(t.length, i + 400); k++) {
        if (series[k] != null && Math.abs(t[k] - when) <= reach && (best == null || Math.abs(t[k] - when) < Math.abs(t[best] - when))) best = k;
      }
      j = best;
      const at = el.querySelector(".at");
      if (j == null) { at.textContent = "no reading"; continue; }
      const v = series[j];
      at.textContent = m === "irregular_rhythm" ? (v ? "irregular" : "regular") :
        `${m === "skin_temp_change" ? (v >= 0 ? "+" : "") + v.toFixed(1) : v.toFixed(M[m].d)} at ${clock(story.series.t[j])}`;
    }
  }
}

// ---------- alerts ----------
VIEWS.alerts = async function alerts(gen) {
  const [list, patients] = await Promise.all([api(`/alerts?status=${S.alertsFilter === "open" ? "open" : "all"}`),
                                             api("/patients")]);
  const names = Object.fromEntries(patients.map(p => [p.id, p.name]));
  if (gen !== S.gen) return;
  const open = list.filter(a => a.status === "open").length;
  $("#alert-count").hidden = !open; $("#alert-count").textContent = open;
  const rows = list.map(a => `<div class="alert-row ${a.status === "open" ? "" : "done"}">
      <div><div class="title"><a href="#/patient/${encodeURIComponent(a.patient_id)}">${esc(names[a.patient_id] || a.patient_id)}</a> ·
          ${a.status === "open" ? (a.escalated ? "Escalated" : "Needs review") : "Acknowledged " + esc(a.acknowledged_at ? clock(a.acknowledged_at) : "")}</div>
        <div class="text">${esc(a.reason)}</div>
        <div class="meta">${esc(a.patient_id)} · measured ${esc(dayClock(a.measured_at))} (${esc(ago(a.measured_at))}) · ${a.readings_in_episode} reading(s) in this episode
          ${a.status === "open" ? " · " + escalation(a) : ""}${a.location ? " · location shared (emergency only)" : ""}</div></div>
      ${a.status === "open" ? `<button class="btn primary" type="button" data-ack="${a.id}">Acknowledge</button>` : ""}</div>`).join("");
  const html = `<div class="board-head"><h1>Alerts</h1>
      <div class="seg" role="group" aria-label="Which alerts">${["open", "all"].map(f => `<button type="button" data-alerts="${f}" aria-pressed="${S.alertsFilter === f}">${f === "open" ? "Open" : "All"}</button>`).join("")}</div></div>
    <div class="list">${rows || '<p class="story calm">No open alerts. All your patients are being monitored.</p>'}</div>
    <p class="small faint">One alert per episode: further worrying readings within 30 minutes join the same alert. An alert nobody acknowledges for 10 minutes is escalated.</p>`;
  paint("alerts", $("#view"), html);
};

// ---------- accuracy ----------
function f1(p, r) { return p + r ? (2 * p * r) / (p + r) : 0; }
function matrix(rows, columns) {
  const order = ["Normal", "Warning", "Critical"];
  const cells = rows.map((row, i) => {
    const total = row.reduce((a, b) => a + b, 0) || 1;
    return `<div class="h">${order[i]}</div>` + row.map(v => { const share = v / total;
      return `<div class="c${share > 0.75 ? 3 : share > 0.4 ? 2 : share > 0.1 ? 1 : 0}" title="${(share * 100).toFixed(1)}% of ${order[i]}">${v.toLocaleString("en-GB")}</div>`; }).join("");
  }).join("");
  return `<div class="matrix ${columns.length === 2 ? "two" : ""}"><div class="h">Reference ↓</div>${columns.map(c => `<div class="h">${esc(c)}</div>`).join("")}${cells}</div>`;
}

VIEWS.accuracy = async function accuracy(gen) {
  const r = await api("/accuracy");
  if (gen !== S.gen) return;
  const sets = Object.keys(r.tests);
  S.accuracySet = S.accuracySet && sets.includes(S.accuracySet) ? S.accuracySet : sets[0];
  const watch = r.smartwatch, set = S.accuracySet;
  const card = (title, big, sub, kvs) => `<section class="panel stat"><h2>${esc(title)}</h2><div class="big">${big}</div>
      <div class="muted small">${esc(sub)}</div>${kvs.map(([k, v]) => `<div class="kv"><span>${esc(k)}</span><b>${esc(v)}</b></div>`).join("")}</section>`;
  const group = (title, lead, rowFor) => `<h2 class="section-title">${esc(title)}</h2><p class="lead">${esc(lead)}</p>
      <div class="stats">${sets.map(name => rowFor(name)).join("")}</div>`;
  const full = group("Hospital bedside monitor: the model, every vital sign",
    `Gradient boosting trained on real ICU records, alerting at a deterioration risk of ${Math.round(r.critical_threshold * 100)}% or more (chosen on separate validation patients).`,
    name => { const t = r.tests[name]; return card(name, pct(t.recall_critical), "of Critical readings caught",
      [["Alerts that were right (precision)", pct(t.precision_critical)], ["F1 for Critical", f1(t.precision_critical, t.recall_critical).toFixed(2)],
       ["Overall accuracy", `${(t.accuracy * 100).toFixed(1)}%`], ["Patients · hours", `${t.patients.toLocaleString("en-GB")} · ${t.readings.toLocaleString("en-GB")}`]]); });
  const kit = (title, lead, pick) => group(title, lead, name => { const t = pick(watch.tests[name]); return card(name, pct(t.recall_critical), "of Critical hours flagged",
      [["Flags that needed attention", pct(t.flagged_warning_or_critical)], ["F1 for Critical", f1(t.precision_critical, t.recall_critical).toFixed(2)],
       ["Hours flagged (alarm load)", `${(t.hours_flagged * 100).toFixed(1)}%`]]); });
  const watchOnly = kit("Community patients: smartwatch only (heart rate + oxygen)",
    `NEWS2 points of heart rate and oxygen, flag at ${watch.alert_score}. A watch alone cannot see blood pressure or temperature, so it misses deteriorations that show mainly there.`, t => t);
  const bracelet = kit("Community patients: smartwatch + BP bracelet",
    `Adds systolic blood pressure from a cuffless bracelet (a few readings a day), flag at ${watch.bp_bracelet_alert_score}. Chosen on validation patients, reported here on test patients.`, t => t.with_bp_bracelet);
  const compare = watch.comparison.filter(c => c["test set"] === set).map(c => `<tr><td>${esc(c.approach)}</td><td>${pct(c["recall: Critical"])}</td>
      <td>${pct(c["precision: Critical"])}</td><td>${pct(c["flagged Warning or Critical"])}</td><td>${(c["hours flagged"] * 100).toFixed(1)}%</td></tr>`).join("");
  const html = `<div class="board-head"><h1>Accuracy</h1></div>
    <p class="lead">Every number here was measured on real, anonymous ICU records (PhysioNet Challenge 2019, hospitals A and B, and the eICU demo database) from patients the system never saw while it was built. The reference label for each hour uses every vital sign, so the results show how much each kind of kit can really tell. Recall for Critical is the main measure: a missed emergency is the dangerous mistake.</p>
    ${full}${watchOnly}${bracelet}
    <h2 class="section-title">Confusion matrices and comparison</h2>
    <div class="seg" role="group" aria-label="Test set">${sets.map(s => `<button type="button" data-set="${esc(s)}" aria-pressed="${s === set}">${esc(s)}</button>`).join("")}</div>
    <div class="p-grid">
      <section class="panel"><h2>Bedside monitor (model)</h2>${matrix(r.tests[set].confusion, ["Normal", "Warning", "Critical"])}<p class="small faint">Rows: what the hour really was. Columns: what the system said.</p></section>
      <section class="panel"><h2>Smartwatch only</h2>${matrix(watch.tests[set].confusion, ["Not flagged", "Flagged"])}</section>
      <section class="panel"><h2>Smartwatch + BP bracelet</h2>${matrix(watch.tests[set].with_bp_bracelet.confusion, ["Not flagged", "Flagged"])}</section>
    </div>
    <section class="panel timeline"><h2>Every approach compared (${esc(set)})</h2>
      <table class="t"><thead><tr><th>Approach</th><th>Critical caught</th><th>Flags that were Critical</th><th>Flags needing attention</th><th>Hours flagged</th></tr></thead><tbody>${compare}</tbody></table>
      <p class="small faint">Breathing rate is not scored: against these labels, which were built without it, adding it raises false alarms, so this data cannot show a benefit. Source: experiments/watch_model.py.</p></section>`;
  paint("accuracy", $("#view"), html);
};

// ---------- activity log ----------
VIEWS.log = async function log(gen) {
  const rows = await api("/audit");
  if (gen !== S.gen) return;
  const actions = [...new Set(rows.map(r => r.action))].sort();
  const shown = rows.filter(r => !S.logFilter || r.action === S.logFilter);
  const html = `<div class="board-head"><h1>Activity log</h1>
      <label class="muted small">Show <select id="log-filter"><option value="">everything</option>${actions.map(a => `<option ${a === S.logFilter ? "selected" : ""}>${esc(a)}</option>`).join("")}</select></label></div>
    <section class="panel"><table class="t"><thead><tr><th>When</th><th>Action</th><th>Patient</th><th>Detail</th></tr></thead>
      <tbody>${shown.map(r => `<tr><td>${esc(new Date(r.at).toLocaleString("en-GB"))}</td><td>${esc(r.action)}</td><td>${esc(r.patient_id || "")}</td><td>${esc(r.detail || "")}</td></tr>`).join("")}</tbody></table></section>
    <p class="small faint">Every log-in, patient view, refused access, limit change and acknowledgement is recorded with who and when (audit trail).</p>`;
  paint("log", $("#view"), html);
};

// ---------- clicks and forms (one listener for the whole page) ----------
document.addEventListener("click", async ev => {
  const ack = ev.target.closest("[data-ack]");
  if (ack) {
    ev.preventDefault(); ack.disabled = true; ack.textContent = "Acknowledging…";
    try { await api(`/alerts/${ack.dataset.ack}/acknowledge`, { method: "POST" }); } catch (e) { ack.textContent = "Try again"; ack.disabled = false; return; }
    S.painted = {}; clearTimeout(S.timer); tick(S.gen);
    return;
  }
  const hours = ev.target.closest("[data-hours]");
  if (hours) { S.hours = Number(hours.dataset.hours); S.painted = {}; $("#view").innerHTML = ""; clearTimeout(S.timer); tick(S.gen); return; }
  const filter = ev.target.closest("[data-alerts]");
  if (filter) { S.alertsFilter = filter.dataset.alerts; S.painted = {}; clearTimeout(S.timer); tick(S.gen); return; }
  const set = ev.target.closest("[data-set]");
  if (set) { S.accuracySet = set.dataset.set; S.painted = {}; clearTimeout(S.timer); tick(S.gen); return; }
  const scroll = ev.target.closest("[data-scroll]");
  if (scroll) {
    const target = document.getElementById(scroll.dataset.scroll);
    if (target) { target.scrollIntoView({ behavior: "smooth", block: "start" }); target.querySelector("details")?.setAttribute("open", ""); }
  }
});
document.addEventListener("change", ev => {
  if (ev.target.id === "log-filter") { S.logFilter = ev.target.value; S.painted = {}; clearTimeout(S.timer); tick(S.gen); }
});
document.addEventListener("submit", async ev => {
  if (ev.target.id !== "limits-form") return;
  ev.preventDefault();
  const form = new FormData(ev.target), body = { reason: form.get("reason") || "" }, msg = $("#limits-msg");
  for (const [k] of LIMIT_FIELDS) {
    const raw = String(form.get(k) || "").trim();
    if (raw && Number.isNaN(Number(raw))) { msg.className = "error"; msg.textContent = "Enter numbers only."; return; }
    body[k] = raw ? Number(raw) : null;
  }
  try {
    await api(`/patients/${encodeURIComponent(S.route.id)}/thresholds`, { method: "PUT", body: JSON.stringify(body) });
    msg.className = "muted"; msg.textContent = "Saved, and recorded in the activity log.";
    S.painted.limits = null; ev.target.reset();
  } catch (e) {
    msg.className = "error";
    msg.textContent = e.status === 422 ? "Not saved: " + e.body.detail.problems.join("; ") :
                      e.status === 403 ? "Only this patient's own clinician can change their limits." : "Not saved: please try again.";
  }
});

(async function start() {
  if (!S.token) { $("#login").hidden = false; return; }
  showApp();
})();
