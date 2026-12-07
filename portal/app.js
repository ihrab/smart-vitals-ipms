/* Smart Vitals doctor's portal: a single-page app with no build step and no libraries.
 *
 *  #/ and #/patient/P003   Overview: one patient's live workspace (opens on the patient who most needs attention)
 *  #/patients              every patient, grouped by state
 *  #/alerts                open, acknowledged and all alerts, with Acknowledge
 *  #/accuracy              measured results on real, unseen patients   (not in the menu: open by address)
 *  #/log                   my audit trail                               (not in the menu: open by address)
 *
 * On every screen the page asks the server for the overview every 5 seconds. A new "Act now" alert opens the
 * centre-screen emergency overlay with a repeating tone until it is acknowledged; each alert is one episode on the
 * server (app/monitor.py), so a refresh never raises it twice. The server works out states and changes
 * (app/insights.py); this page only draws them, and redraws a part only when its content changed (no flicker).
 * Every value from the server is escaped, and the security policy allows no inline scripts or styles.
 */
"use strict";

const POLL = 5000, STORY_EVERY = 10000, LOG_EVERY = 15000, ESCALATE_MS = 10 * 60000;
const VIEWS = {};
const S = { token: sessionStorage.getItem("sv-token"), name: sessionStorage.getItem("sv-name"),
            route: null, timer: null, gen: 0, painted: {}, ov: null, selected: null, story: null, storyKey: null, storyAt: 0,
            hours: 24, showAll: false, alertsFilter: "open", logFilter: "", accuracySet: null, logAt: 0, accuracy: null,
            emId: null, hoverAt: null, detailTab: "events", minimised: new Set() };

// ---------- small helpers ----------
const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
const ESC = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ESC[c]);
const ms = iso => new Date(iso).getTime();
const clock = iso => new Date(iso).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
const clockS = iso => new Date(iso).toLocaleTimeString("en-GB");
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
const ACTIVITY = { sleeping: "Asleep", resting: "Resting", working: "At work", walking: "Walking or commuting", exercise: "Exercising" };
const place = p => p.device === "hospital monitor" ? "Hospital ward" : (ACTIVITY[p.activity] || "In the community");

// ---------- icons: simple line drawings of our own, kept in this file (the security policy allows no outside scripts) ----------
const ICONS = {
  pulse: '<path d="M3 12h4l3-7 4 14 3-7h4"/>',
  overview: '<rect x="3" y="3" width="7" height="9" rx="1.6"/><rect x="14" y="3" width="7" height="5" rx="1.6"/><rect x="14" y="12" width="7" height="9" rx="1.6"/><rect x="3" y="16" width="7" height="5" rx="1.6"/>',
  patients: '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c0-3.6 2.9-6 6.5-6s6.5 2.4 6.5 6"/><path d="M16 4.6a3.5 3.5 0 0 1 0 6.8"/><path d="M18 14.4c2.1.8 3.5 2.8 3.5 5.6"/>',
  bell: '<path d="M6 9a6 6 0 0 1 12 0c0 6 2.5 7.5 2.5 7.5h-17S6 15 6 9z"/><path d="M10 20a2.2 2.2 0 0 0 4 0"/>',
  target: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1.3"/>',
  log: '<path d="M9 6h12M9 12h12M9 18h12"/><path d="M4 6h.01M4 12h.01M4 18h.01"/>',
  logout: '<path d="M15 4h3a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-3"/><path d="M10 17l-5-5 5-5"/><path d="M5 12h11"/>',
  alert: '<path d="M10.3 3.9 2.4 18a2 2 0 0 0 1.7 3h15.8a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"/><path d="M12 9v4.5"/><path d="M12 17.2h.01"/>',
  eye: '<path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
  check: '<circle cx="12" cy="12" r="9"/><path d="m8.5 12.5 2.4 2.4 4.6-5"/>',
  nosignal: '<path d="M3 3l18 18"/><path d="M8.6 16.3a5 5 0 0 1 6.8 0"/><path d="M5 12.7a10 10 0 0 1 4.6-2.5"/><path d="M14.6 10.3A10 10 0 0 1 19 12.7"/><path d="M12 20h.01"/>',
  heart: '<path d="M19.5 12.6 12 20l-7.5-7.4A4.6 4.6 0 0 1 12 6.7a4.6 4.6 0 0 1 7.5 5.9z"/>',
  oxygen: '<path d="M12 3s6 6.4 6 11a6 6 0 0 1-12 0c0-4.6 6-11 6-11z"/>',
  breath: '<path d="M3 8h10a3 3 0 1 0-3-3"/><path d="M3 12h15a3 3 0 1 1-3 3"/><path d="M3 16h6"/>',
  pressure: '<path d="M4 18a8 8 0 1 1 16 0"/><path d="m12 14 4-4"/><path d="M12 14h.01"/>',
  glucose: '<path d="M12 3s6 6.4 6 11a6 6 0 0 1-12 0c0-4.6 6-11 6-11z"/><path d="M12 11v6M9 14h6"/>',
  temp: '<path d="M14 14.8V5a2 2 0 0 0-4 0v9.8a4 4 0 1 0 4 0z"/>',
  rhythm: '<path d="M3 12h4l2-4 3 8 2-4h7"/>',
  watch: '<rect x="7" y="6" width="10" height="12" rx="3"/><path d="M9 6l.5-3h5l.5 3M9 18l.5 3h5l.5-3"/>',
  bracelet: '<rect x="4" y="8" width="16" height="8" rx="4"/><path d="M10 12h4"/>',
  sensor: '<circle cx="12" cy="12" r="7"/><circle cx="12" cy="12" r="2.5"/>',
  monitor: '<rect x="3" y="4" width="18" height="13" rx="2"/><path d="M6 11h3l1.5-3 2 6 1.5-3H18"/><path d="M9 21h6"/>',
  phone: '<rect x="7" y="2.5" width="10" height="19" rx="2.5"/><path d="M11 18.5h2"/>',
  sliders: '<path d="M4 6h9M17 6h3M4 12h3M11 12h9M4 18h11M19 18h1"/><circle cx="15" cy="6" r="2"/><circle cx="9" cy="12" r="2"/><circle cx="17" cy="18" r="2"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  x: '<path d="M6 6l12 12M18 6 6 18"/>',
  mute: '<path d="M11 5 6 9H3v6h3l5 4z"/><path d="m16 9 5 5m0-5-5 5"/>',
  person: '<circle cx="12" cy="8" r="3.5"/><path d="M5 20c0-3.6 3.1-6 7-6s7 2.4 7 6"/>',
};
const icon = name => `<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">${ICONS[name] || ""}</svg>`;
function fillIcons(root = document) { $$("[data-icon]", root).forEach(el => { if (!el.firstElementChild) el.innerHTML = icon(el.dataset.icon); }); }

// ---------- states: one word, one colour, one icon each ----------
const STATES = {
  "Alert": { word: "Act now", cls: "act", icon: "alert", group: "attention", rank: 1 },
  "Keep an eye": { word: "Keep an eye", cls: "eye", icon: "eye", group: "attention", rank: 2 },
  "No oxygen data": { word: "No oxygen data", cls: "nosig", icon: "nosignal", group: "nosignal", rank: 3 },
  "No signal": { word: "No signal", cls: "nosig", icon: "nosignal", group: "nosignal", rank: 4 },
  "Stable": { word: "Stable", cls: "ok", icon: "check", group: "stable", rank: 5 },
};
const st = p => STATES[p.state] || STATES.Stable;
const rank = p => p.alert?.escalated ? 0 : st(p).rank;
const pill = (cls, text, ic) => `<span class="pill p-${cls}">${ic ? icon(ic) : ""}${esc(text)}</span>`;
const statePill = p => pill(st(p).cls, st(p).word);

// ---------- measurements ----------
const M = {
  spo2: { k: "Oxygen", u: "%", d: 0, span: 10, max: 100, icon: "oxygen" },
  heart_rate: { k: "Heart rate", u: "bpm", d: 0, span: 30, icon: "heart" },
  resp_rate: { k: "Breathing", u: "/min", d: 0, span: 12, icon: "breath" },
  systolic_bp: { k: "Blood pressure", u: "mmHg", d: 0, span: 40, icon: "pressure" },
  glucose: { k: "Glucose", u: "mg/dL", d: 0, span: 60, icon: "glucose" },
  temperature: { k: "Temperature", u: "°C", d: 1, span: 2, icon: "temp" },
  skin_temp_change: { k: "Skin temperature", u: "°C from usual", d: 1, span: 1.5, icon: "temp" },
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
function normalBand(m) {
  if (!BANDS[m]) return null;
  let lower = -Infinity;
  for (const [upper, p] of BANDS[m]) { if (p === 0) return [lower, upper]; lower = upper; }
  return null;
}
function tone(m, v, target) {
  if (v == null) return "none";
  if (m === "spo2" && target != null && v >= target) return "";
  if (m === "skin_temp_change") return Math.abs(v) >= 1 ? "warn" : "";
  const p = points(m, v);
  return p === 0 ? "" : p < 3 ? "warn" : "crit";
}
// Outside this patient's own limits?
function outside(m, v, L) {
  if (v == null || !L) return false;
  const lo = { heart_rate: L.hr_low, spo2: L.spo2_low, systolic_bp: L.sbp_low, glucose: L.glucose_low }[m];
  const hi = { heart_rate: L.hr_high, systolic_bp: L.sbp_high, glucose: L.glucose_high, temperature: L.temp_high }[m];
  return (lo != null && v < lo) || (hi != null && v > hi);
}
function value(m, latest) {
  const x = latest[m];
  if (!x) return null;
  if (m === "systolic_bp" && latest.diastolic_bp) return `${Math.round(x.value)}/${Math.round(latest.diastolic_bp.value)}`;
  return m === "skin_temp_change" ? (x.value >= 0 ? "+" : "") + x.value.toFixed(1) : x.value.toFixed(M[m].d);
}
const fmt = (m, v) => v == null ? "–" : m === "skin_temp_change" ? (v >= 0 ? "+" : "") + v.toFixed(1) : v.toFixed(M[m]?.d ?? 0);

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

// Redraw a part of the page only when its content changed: no flicker, no lost scroll position or focus
function paint(key, el, html, after) {
  if (!el || S.painted[key] === html) return false;
  S.painted[key] = html;
  el.innerHTML = html;
  if (after) after(el);
  return true;
}
function online(ok) { $("#offline").hidden = ok; }

// ---------- the alert tone: made in the browser (Web Audio), no sound file, no outside service ----------
const Sound = {
  ctx: null, timer: null,
  unlock() {
    try {
      if (!this.ctx) this.ctx = new (window.AudioContext || window.webkitAudioContext)();
      if (this.ctx.state === "suspended") this.ctx.resume().then(soundNote, soundNote);
    } catch { /* no audio on this device */ }
    soundNote();
  },
  running() { return !!this.ctx && this.ctx.state === "running"; },
  start(slow) {                                    // fast: the pop-up is open; slow: a reminder while the red bar shows
    const every = slow ? 20000 : 2600;
    if (this.timer && this.every === every) return;
    clearInterval(this.timer); this.every = every; this.unlock();
    if (!slow) this.beep();
    this.timer = setInterval(() => this.beep(), every);
  },
  stop() { clearInterval(this.timer); this.timer = null; this.every = null; },
  beep() {                                        // three short pulses, then a pause: a high-priority pattern
    soundNote();
    if (!this.running()) return;
    const c = this.ctx, t0 = c.currentTime + 0.02;
    for (const off of [0, 0.22, 0.44]) {
      const o = c.createOscillator(), g = c.createGain();
      o.type = "triangle"; o.frequency.value = 880;
      g.gain.setValueAtTime(0.0001, t0 + off);
      g.gain.exponentialRampToValueAtTime(0.18, t0 + off + 0.02);
      g.gain.exponentialRampToValueAtTime(0.0001, t0 + off + 0.17);
      o.connect(g).connect(c.destination);
      o.start(t0 + off); o.stop(t0 + off + 0.2);
    }
  },
};
function soundNote() { const n = $("#em-sound"); if (n) n.hidden = !Sound.timer || Sound.running(); }
// browsers only allow sound after the user has clicked or typed: any click or key press switches it on
document.addEventListener("pointerdown", () => Sound.unlock(), true);
document.addEventListener("keydown", () => Sound.unlock(), true);

// ---------- log in / out ----------
function showApp() {
  $("#login").hidden = true; $("#app").hidden = false;
  $("#who").textContent = S.name || "";
  loadDemo();
  go();
}
function logout(message) {
  clearTimeout(S.timer); S.gen++;
  Sound.stop(); hideEmergency(); S.minimised = new Set(); renderBar([]);
  sessionStorage.clear(); S.token = null; S.painted = {}; S.ov = null; S.story = null; S.selected = null;
  $("#app").hidden = true; $("#login").hidden = false; $("#view").innerHTML = ""; $("#limits-modal").hidden = true;
  const note = $("#login-error");
  note.textContent = typeof message === "string" ? message : ""; note.hidden = typeof message !== "string";
  $("#username").focus();
}
$("#login-form").addEventListener("submit", async ev => {
  ev.preventDefault();
  Sound.unlock();                                 // the log-in click is the user action that allows the alert tone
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
$("#logout").addEventListener("click", () => logout());

// ---------- routing and the refresh loop ----------
function route() {
  const parts = location.hash.replace(/^#\/?/, "").split("/").filter(Boolean);
  if (!parts.length || parts[0] === "overview") return { view: "overview" };
  if (parts[0] === "patient" && parts[1]) return { view: "overview", id: decodeURIComponent(parts[1]) };
  return { view: VIEWS[parts[0]] ? parts[0] : "overview" };
}
function go() {
  clearTimeout(S.timer);
  const before = S.route, next = route();
  S.gen++; S.route = next;
  $$(".tabs a").forEach(a => a.dataset.nav === next.view ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current"));
  const stay = before?.view === "overview" && next.view === "overview" && $("#ws");
  if (next.view === "overview") {
    const chosen = next.id || null;                  // no patient in the address: the one who most needs attention
    if (chosen !== S.selected) { S.selected = chosen; S.hoverAt = null; S.painted = {}; S.storyKey = null; }
    if (!chosen) S.selected = null;
  }
  if (stay) {
    $("#ws").classList.add("switching");
  } else {
    S.painted = {};
    $("#view").innerHTML = '<div class="skeleton" aria-label="Loading"></div>';
    window.scrollTo(0, 0);
  }
  tick(S.gen);
}
async function tick(gen) {
  try {
    await refreshOverview();
    if (gen !== S.gen) return;
    await VIEWS[S.route.view](gen);
    if (gen === S.gen) online(true);
  } catch (e) {
    if (e.message === "logged out") return;
    if (gen === S.gen) online(false);
    console.warn(e);
  }
  if (gen === S.gen) S.timer = setTimeout(() => tick(gen), POLL);
}
function refreshNow() { clearTimeout(S.timer); S.gen++; tick(S.gen); }
window.addEventListener("hashchange", go);

// Every screen: the overview feeds the alert count, the live indicator and the emergency overlay
async function refreshOverview() {
  S.ov = await api("/overview");
  const open = S.ov.patients.filter(p => p.alert).length;
  $("#alert-count").hidden = !open; $("#alert-count").textContent = open;
  $("#alert-count").setAttribute("aria-label", `${open} open alert${open === 1 ? "" : "s"}`);
  const latest = S.ov.patients.map(p => p.last_reading).filter(Boolean).sort().pop();
  const on = latest && Date.now() - ms(latest) < 12 * 60000;
  $("#live").classList.toggle("on", !!on);
  $("#live-text").textContent = on ? `Live · ${new Date().toLocaleTimeString("en-GB")}` : "No live data";
  $("#live").title = $("#live-text").textContent;
  updateEmergency();
}

// Countdowns tick every second without redrawing anything else
function countdownText(deadline) {
  const left = deadline - Date.now();
  if (left <= 0) return `Escalated ${Math.floor(-left / 60000)} min ago`;
  const s = Math.ceil(left / 1000);
  return `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
}
function tickCountdowns() { $$("[data-deadline]").forEach(el => { el.textContent = countdownText(Number(el.dataset.deadline)); }); }
setInterval(tickCountdowns, 1000);
// The countdown's text is filled in by tickCountdowns, so the HTML around it stays the same and is not redrawn
// every refresh (a redraw would replace the Acknowledge button under the user's pointer).
const countdown = alert => `<span class="countdown" data-deadline="${ms(alert.created_at) + ESCALATE_MS}"></span>`;

let resizeTimer;
window.addEventListener("resize", () => {
  clearTimeout(resizeTimer);
  resizeTimer = setTimeout(() => {
    if (S.route?.view === "overview" && S.story) { S.painted.timeline = null; S.painted.selector = null; drawTimeline(S.story); renderSide(); }
  }, 150);
});

// ---------- the demo switch (shown only when the server has demo controls, DEMO_CONTROLS=1) ----------
function showDemo(d) {
  const b = $("#demo");
  b.hidden = !d.enabled;
  b.setAttribute("aria-checked", String(!!d.on));
  b.classList.toggle("on", !!d.on);
  $(".demo-label", b).textContent = d.on ? "Demo on" : "Demo";
}
async function loadDemo() {
  try { showDemo(await api("/demo")); } catch { $("#demo").hidden = true; }
}
function toast(text) {
  const t = $("#toast");
  t.textContent = text; t.hidden = false;
  clearTimeout(toast.timer); toast.timer = setTimeout(() => { t.hidden = true; }, 8000);
}
$("#demo").addEventListener("click", async () => {
  const b = $("#demo"), on = b.getAttribute("aria-checked") !== "true";
  b.disabled = true;
  try {
    const d = await api("/demo", { method: "POST", body: JSON.stringify({ on }) });
    showDemo(d);
    const name = id => S.ov?.patients.find(p => p.id === id)?.name || id;
    const who = d.patients.map(([id]) => name(id));
    toast(on ? `Demo on: ${who.join(", then ")} will deteriorate over the next few minutes. Their alerts arrive like real ones.`
             : "Demo off: the demo patients recover. An alert that was already raised still needs acknowledging.");
  } catch (e) {
    toast(e.status === 409 && e.body?.detail ? e.body.detail : "The demo switch did not respond: please try again.");
  } finally { b.disabled = false; }
});

// ---------- the emergency alert (Act now): a pop-up, or a red bar while the clinician looks at the patient ----------
// A new alert opens the pop-up. "View patient first" shrinks it to a red bar at the top of every page (the tone slows to
// a reminder every 20 s) so the clinician can check the readings before acknowledging. It goes only when acknowledged.
function emergencies() {
  return (S.ov?.patients || []).filter(p => p.alert)
    .sort((a, b) => (b.alert.escalated - a.alert.escalated) || (ms(a.alert.created_at) - ms(b.alert.created_at)));
}
function hideEmergency() {
  $("#emergency").hidden = true; $("#app").inert = false; S.emId = null; S.painted.em = null;
}
function renderBar(waiting) {
  const bar = $("#em-bar");
  if (!waiting.length) { bar.hidden = true; S.painted.bar = null; return; }
  const p = waiting[0], a = p.alert;
  const html = `<span class="em-bar-icon">${icon("alert")}</span>
    <div class="em-bar-text"><b>${a.escalated ? "ESCALATED" : "ACT NOW"} · ${esc(p.name)}</b><span>${esc(a.reason)}</span>
      <span class="em-bar-time">${a.escalated ? "Escalation" : "Escalates in"} ${countdown(a)}</span>${waiting.length > 1 ? `<span class="em-bar-more">+${waiting.length - 1} more</span>` : ""}</div>
    <a class="btn quiet" href="#/patient/${encodeURIComponent(p.id)}">Open patient</a>
    <button class="btn primary" type="button" data-ack="${a.id}">Acknowledge</button>`;
  bar.hidden = false;
  if (paint("bar", bar, html)) tickCountdowns();
}
function updateEmergency() {
  const queue = emergencies();
  const open = new Set(queue.map(p => p.alert.id));
  S.minimised = new Set([...S.minimised].filter(id => open.has(id)));   // acknowledged ones drop out
  const fresh = queue.filter(p => !S.minimised.has(p.alert.id));
  const waiting = queue.filter(p => S.minimised.has(p.alert.id));
  renderBar(waiting);
  if (!fresh.length) {
    if (S.emId != null) hideEmergency();
    if (waiting.length) Sound.start(true); else Sound.stop();
    soundNote(); return;
  }
  const p = fresh[0], a = p.alert, v = a.vitals || {};
  const limit = p.spo2_target;
  const fact = (k, val, unit, hot) => `<div class="em-fact ${hot ? "hot" : ""}"><div class="k">${esc(k)}</div><div class="v">${val}${unit ? `<small>${esc(unit)}</small>` : ""}</div></div>`;
  const facts = [
    v.spo2 != null ? fact("Oxygen", esc(Math.round(v.spo2)), "%", limit != null && v.spo2 < limit) : "",
    limit != null ? fact("Personal limit", esc(limit), "%", false) : "",
    v.heart_rate != null ? fact("Heart rate", esc(Math.round(v.heart_rate)), "bpm", points("heart_rate", v.heart_rate) >= 2) : "",
    v.systolic_bp != null ? fact("Blood pressure", esc(Math.round(v.systolic_bp)), "mmHg", points("systolic_bp", v.systolic_bp) >= 2) : "",
    fact("Started", esc(clock(a.measured_at)), "", false),
    fact(a.escalated ? "Escalation" : "Escalates in", countdown(a), "", true),
  ].filter(Boolean).slice(0, 6);
  const html = `<div class="em-eyebrow">${a.escalated ? "ESCALATED" : "ACT NOW"} · CLINICAL ALERT</div>
    <h2 class="em-title" id="em-title">${esc(p.name)} <span class="em-id">${esc(p.id)}</span></h2>
    <div class="em-sub">${esc(p.age_band)} · ${esc(conditions(p.conditions))} · ${esc(p.kit.join(" + "))}</div>
    <p class="em-reason" id="em-reason">${esc(a.reason)}.</p>
    <div class="em-facts">${facts.join("")}</div>
    ${fresh.length > 1 ? `<div class="em-queue">Alert 1 of ${fresh.length}</div>` : ""}`;
  const isNew = S.emId !== a.id;
  paint("em", $("#em-body"), html);
  tickCountdowns();
  S.emId = a.id;
  for (const b of [$("#em-ack"), $("#em-view")]) { b.dataset.alert = a.id; b.dataset.patient = p.id; }
  $("#em-ack").disabled = false; $("#em-ack").textContent = "Acknowledge alert";
  if (isNew) {
    $("#emergency").hidden = false;
    $("#app").inert = true; $("#limits-modal").hidden = true;
    $("#em-ack").focus();
  }
  Sound.start(false); soundNote();
}
$("#em-ack").addEventListener("click", async () => {
  const btn = $("#em-ack"), id = btn.dataset.alert, pid = btn.dataset.patient;
  btn.disabled = true; btn.textContent = "Acknowledging…";
  try { await api(`/alerts/${id}/acknowledge`, { method: "POST" }); }
  catch { btn.disabled = false; btn.textContent = "Not saved: try again"; return; }
  const p = S.ov.patients.find(x => x.id === pid); if (p) p.alert = null;
  hideEmergency(); updateEmergency();
  if (location.hash !== `#/patient/${pid}`) location.hash = `#/patient/${encodeURIComponent(pid)}`;
  else { S.storyKey = null; S.painted = {}; refreshNow(); }
});
function viewPatientFirst() {                         // not a dismissal: the alert stays as a red bar until acknowledged
  const btn = $("#em-view"), pid = btn.dataset.patient;
  S.minimised.add(Number(btn.dataset.alert));
  hideEmergency(); updateEmergency();
  if (location.hash !== `#/patient/${pid}`) location.hash = `#/patient/${encodeURIComponent(pid)}`;
}
$("#em-view").addEventListener("click", viewPatientFirst);
$("#em-sound").addEventListener("click", () => Sound.unlock());
document.addEventListener("keydown", ev => {
  if ($("#emergency").hidden) return;
  if (ev.key === "Escape") { ev.preventDefault(); viewPatientFirst(); }
  if (ev.key === "Tab") {                             // keep focus on the pop-up's two buttons
    ev.preventDefault();
    (document.activeElement === $("#em-ack") ? $("#em-view") : $("#em-ack")).focus();
  }
});

// ---------- Overview: the selected patient's workspace ----------
function mostUrgent() {
  return [...(S.ov?.patients || [])].sort((a, b) => rank(a) - rank(b) || a.id.localeCompare(b.id))[0];
}
function selectedCard() { return S.ov?.patients.find(p => p.id === S.selected); }

VIEWS.overview = async function overview(gen) {
  if (!S.ov.patients.length) { paint("none", $("#view"), '<div class="glass panel empty">No patients are assigned to you.</div>'); return; }
  if (!selectedCard()) {
    S.selected = mostUrgent().id; S.painted = {}; S.storyKey = null;
    history.replaceState(null, "", `#/patient/${encodeURIComponent(S.selected)}`);
  }
  if (!$("#ws")) {
    $("#view").innerHTML = `<div class="ov">
      <section class="ws" id="ws" aria-live="off"><div id="ws-head"></div><div id="ws-status"></div>
        <div class="vitals" id="ws-vitals"></div>
        <section class="glass panel" id="ws-chart"><div class="chart-head"><h2 class="panel-title">History</h2><div class="chart-tools" id="chart-tools"></div></div>
          <div id="timeline"><div class="skeleton"></div></div>
          <div class="legend"><span><i class="line"></i>reading</span><span><i class="limit"></i>personal limit</span><span><i class="usual"></i>usual for this patient</span>
            <span><i class="band"></i>normal range</span><span>a break in a line = no readings</span><span>hover to read the values at one moment</span></div></section>
        <div id="ws-details"></div></section>
      <aside class="side" aria-label="Patients and monitoring kit"><section class="glass panel" id="selector"></section><section class="glass panel" id="kit"></section></aside></div>`;
  }
  renderSide();
  const key = `${S.selected}|${S.hours}`;
  if (S.storyKey !== key || Date.now() - S.storyAt > STORY_EVERY - 500) {
    const story = await api(`/patients/${encodeURIComponent(S.selected)}/story?hours=${S.hours}`);
    if (gen !== S.gen) return;
    S.story = story; S.storyKey = key; S.storyAt = Date.now();
  }
  if (!S.story || S.story.patient.id !== S.selected) return;
  renderWorkspace();
  $("#ws").classList.remove("switching");
};

function renderSide() {
  const groups = [["attention", "Needs attention"], ["stable", "Stable"], ["nosignal", "No signal"]];
  const row = p => {
    const s = st(p), L = p.latest;
    const key = L.spo2 ? `O₂ ${value("spo2", L)}%` : L.heart_rate ? `♥ ${value("heart_rate", L)}` : "";
    const keyTone = L.spo2 ? tone("spo2", L.spo2.value, p.spo2_target) : L.heart_rate ? tone("heart_rate", L.heart_rate.value) : "";
    const val = s.cls === "nosig" && p.last_reading ? `last ${clock(p.last_reading)}` : key;
    return `<a class="sel-row" href="#/patient/${encodeURIComponent(p.id)}" ${p.id === S.selected ? 'aria-current="true"' : ""}
        aria-label="${esc(p.name)}, ${esc(s.word)}"><span class="sel-icon i-${s.cls}">${icon(s.icon)}</span>
      <span><span class="sel-name">${esc(p.name)}</span><br><span class="sel-id">${esc(p.id)} · ${esc(s.word)}</span></span>
      <span class="sel-val ${keyTone === "crit" ? "v-act-text" : keyTone === "warn" ? "v-eye-text" : ""}">${esc(val)}</span></a>`;
  };
  const body = groups.map(([g, title]) => {
    const list = S.ov.patients.filter(p => st(p).group === g).sort((a, b) => rank(a) - rank(b) || a.id.localeCompare(b.id));
    if (!list.length && g !== "attention") return "";
    return `<div class="sel-group"><div class="sel-head"><span>${title}</span><span>${list.length}</span></div>
      ${list.length ? list.map(row).join("") : '<div class="sel-empty">Nobody needs you right now.</div>'}</div>`;
  }).join("");
  const phone = matchMedia("(max-width: 900px)").matches;
  const me = selectedCard();
  const html = phone
    ? `<details class="selector-fold"><summary class="panel-title"><span>${esc(me?.name || "")} · change patient</span><span>${S.ov.patients.length} ▾</span></summary>${body}</details>`
    : `<h2 class="panel-title"><span>Your patients</span><span>${S.ov.patients.length}</span></h2>${body}`;
  const wasOpen = $("#selector details")?.open;
  paint("selector", $("#selector"), html, el => { if (wasOpen) el.querySelector("details").open = true; });
  if (me) {
    const devices = me.kit.map(name => {
      const m = name === "BP bracelet" ? "systolic_bp" : name === "Glucose sensor" ? "glucose" : "heart_rate";
      const at = me.latest[m]?.at;
      const fresh = at && Date.now() - ms(at) < (m === "systolic_bp" ? 4 * 3600e3 : 15 * 60e3);
      const ic = name === "BP bracelet" ? "bracelet" : name === "Glucose sensor" ? "sensor" : name === "Bedside monitor" ? "monitor" : "watch";
      return `<div class="device ${fresh ? "" : "off"}"><span class="sel-icon">${icon(ic)}</span><div><b>${esc(name)}</b><span>${at ? "Last reading " + esc(ago(at)) : "No recent reading"}</span></div></div>`;
    });
    if (me.device !== "hospital monitor") {
      const live = me.last_reading && Date.now() - ms(me.last_reading) < 12 * 60000;
      devices.push(`<div class="device ${live ? "" : "off"}"><span class="sel-icon">${icon("phone")}</span><div><b>Phone gateway</b><span>${live ? "Connected" : "No signal: readings are kept on the phone and sent later"}</span></div></div>`);
    }
    paint("kit", $("#kit"), `<h2 class="panel-title">Monitoring kit</h2>${devices.join("")}`);
  }
}

function statusPanel(p, story) {
  const s = st(p), a = p.alert, L = story.limits;
  const change = cls => `<button class="btn ${cls}" type="button" data-limits>${icon("sliders")}Change limits</button>`;
  let text, facts = [], actions;
  if (a) {
    text = esc(a.reason);
    facts = [`Started <b>${esc(clock(a.measured_at))}</b>`, `Readings outside limit <b>${esc(a.readings_in_episode)}</b>`,
             `${a.escalated ? "Escalation" : "Escalates in"} ${countdown(a)}`];
    actions = `<button class="btn primary" type="button" data-ack="${a.id}">Acknowledge alert</button>${change("quiet")}`;
  } else {
    const changes = p.changes.map(c => esc(c.text));
    if (p.state === "Stable") text = changes.length ? "Within limits. Compared with usual: " + changes.join("; ") + "." : "No significant changes from this patient's usual measurements.";
    else if (p.state === "Keep an eye") {
      text = esc(p.why) + ".";
      facts = changes.map(c => `<b>${c}</b>`);
      if (L.spo2_low != null) facts.push(`Personal oxygen limit <b>${esc(L.spo2_low)}%</b>`);
    } else {
      text = esc(p.why) + ".";
      if (p.last_reading) facts = [`Last reading <b>${esc(clock(p.last_reading))}</b> (${esc(ago(p.last_reading))})`,
                                   Object.keys(p.latest).length ? "Values below are the last received, not live" : "Old values are not shown as current"];
    }
    actions = change("");
  }
  return `<section class="status glass s-${s.cls}" aria-label="Clinical status">
    <div class="status-icon">${icon(s.icon)}</div>
    <div><div class="status-word">${esc(s.word.toUpperCase())}</div><div class="status-text">${text}</div>
      ${facts.length ? `<div class="status-facts">${facts.map(f => `<span>${f}</span>`).join("")}</div>` : ""}</div>
    <div class="status-actions">${actions}</div></section>`;
}

function vitalTiles(p, story) {
  const L = p.latest, usual = story.usual, limits = story.limits, stale = p.state === "No signal";
  const order = ["spo2", "heart_rate", "resp_rate", "systolic_bp", "glucose", "temperature", "skin_temp_change"]
    .filter(m => story.every[m] != null);
  const tiles = order.map(m => {
    const x = L[m], v = x ? x.value : null;
    let t = tone(m, v, p.spo2_target);
    if (outside(m, v, limits)) t = "crit";
    const band = normalBand(m);
    const dir = m === "skin_temp_change" ? "Changed" : m === "spo2" ? "Low" : band && v > band[1] ? "High" : "Low";
    const status = x == null ? "" : t === "crit" ? pill("act", dir) : t === "warn" ? pill("eye", dir) : pill("ok", "Normal");
    const sparse = (story.every[m] || 1) >= 60 || (x && Date.now() - ms(x.at) > 15 * 60000);
    const u = usual[m] != null ? `usual ${fmt(m, usual[m])}` : "usual not known yet";
    const when = x && (sparse || stale) ? ` · ${stale ? "last received" : "measured"} ${clock(x.at)}` : "";
    const cls = x == null ? "v-none" : t === "crit" ? "v-act" : t === "warn" ? "v-eye" : "";
    return `<article class="vital glass ${cls} ${stale ? "stale" : ""}" aria-label="${esc(M[m].k)}">
      <div class="vital-top"><span class="name">${icon(M[m].icon)}${esc(M[m].k)}</span>${status}</div>
      <div class="vital-value">${x ? esc(value(m, L)) : "–"}<span class="unit">${x ? esc(m === "skin_temp_change" ? "°C" : M[m].u) : ""}</span></div>
      <div class="vital-usual">${esc(u + when)}</div></article>`;
  });
  if (story.every.irregular_rhythm != null) {
    const r = L.irregular_rhythm, irregular = r && r.value;
    tiles.push(`<article class="vital glass ${r ? (irregular ? "v-eye" : "") : "v-none"} ${stale ? "stale" : ""}" aria-label="Heart rhythm">
      <div class="vital-top"><span class="name">${icon("rhythm")}Heart rhythm</span>${r ? (irregular ? pill("eye", "Irregular") : pill("ok", "Normal")) : ""}</div>
      <div class="vital-value word">${r ? (irregular ? "Irregular" : "Regular") : "–"}</div>
      <div class="vital-usual">${r ? `checked ${esc(clock(r.at))}` : ""}</div></article>`);
  }
  return tiles.join("");
}

const LIMIT_FIELDS = [["spo2_low", "Oxygen below", "%"], ["hr_low", "Heart rate below", "bpm"], ["hr_high", "Heart rate above", "bpm"],
  ["sbp_low", "Systolic BP below", "mmHg"], ["sbp_high", "Systolic BP above", "mmHg"], ["temp_high", "Temperature above", "°C"],
  ["glucose_low", "Glucose below", "mg/dL"], ["glucose_high", "Glucose above", "mg/dL"]];

const DETAIL_TABS = [["events", "What happened"], ["why", "Why this status"], ["limits", "Personal limits"]];

// One panel, three tabs: what happened, why the status is what it is, and the patient's own limits
function detailPanels(p, story) {
  const sc = story.score, L = p.latest;
  const tab = DETAIL_TABS.some(([k]) => k === S.detailTab) ? S.detailTab : "events";
  let body;
  if (tab === "why") {
    const parts = sc.parts.map(x => `<div class="kv"><span>${esc(x.name)} ${esc(value(x.measure, L) ?? x.value)}</span><span class="pts p${x.points}">+${x.points}</span></div>`).join("");
    const note = sc.threshold ? `Alerts when the score is ${sc.threshold} or more on 2 readings in a row, or a reading crosses a personal limit.` :
                 "Bedside monitor: every reading is judged on all vital signs; the points show which ones drive it.";
    body = `<div class="kv"><span><b>Early-warning score</b></span><span><b>${sc.total ?? "–"}</b></span></div>${parts || '<p class="faint">No fresh readings.</p>'}
      <p class="note">${esc(note)} Breathing, skin temperature and rhythm are shown, not scored.</p>`;
  } else if (tab === "limits") {
    const set = LIMIT_FIELDS.filter(([k]) => story.limits[k] != null)
      .map(([k, t, u]) => `<div class="kv"><span>${esc(t)}</span><span>${esc(story.limits[k])} ${esc(u)}</span></div>`).join("");
    body = `${set || '<p class="faint">No personal limits set.</p>'}
      <p class="note">Only this patient's own clinician can change them, with a reason. Impossible values are refused.</p>`;
  } else {
    const events = story.events.slice(0, 40).map(e => `<li class="ev-${esc(e.kind)}"><time datetime="${esc(e.at)}">${clock(e.at)}</time><span>${esc(e.text)}</span></li>`).join("");
    body = events ? `<ul class="events">${events}</ul>` : '<p class="faint">Nothing to report in this period.</p>';
  }
  return `<section class="glass panel" aria-label="Details"><div class="detail-tabs seg" role="group" aria-label="Details">${DETAIL_TABS.map(([k, t]) =>
      `<button type="button" data-detail="${k}" aria-pressed="${k === tab}">${t}</button>`).join("")}</div>${body}</section>`;
}

function renderWorkspace() {
  const story = S.story, p = selectedCard() || story.patient;
  const s = st(p);
  const live = p.last_reading && Date.now() - ms(p.last_reading) < 12 * 60000;
  const head = `<div class="p-head"><div><div class="p-name">${esc(p.name)}</div>
      <div class="p-meta"><span class="chip">${icon("person")}${esc(p.id)}</span><span class="chip">${esc(p.age_band)}</span>
        <span class="chip">${esc(conditions(p.conditions))}</span><span class="chip">${icon(p.device === "hospital monitor" ? "monitor" : "watch")}${esc(p.kit.join(" + "))}</span>
        <span class="chip">${esc(place(p))}</span></div></div>
      <div class="p-live"><span class="live ${live ? "on" : ""}"><span class="dot"></span>${live ? "Live connection" : esc(s.word)}</span>
        <b>${p.last_reading ? "Last reading " + esc(clockS(p.last_reading)) : "No readings yet"}</b></div></div>`;
  paint("head", $("#ws-head"), head);
  const statusChanged = paint("status", $("#ws-status"), statusPanel(p, story));
  if (statusChanged) tickCountdowns();
  paint("vitals", $("#ws-vitals"), p.last_reading ? vitalTiles(p, story)
        : '<div class="glass panel empty">Waiting for the first readings from this patient\'s kit. Nothing is shown until real readings arrive.</div>');
  paint("tools", $("#chart-tools"), `<div class="seg" role="group" aria-label="Time range">${[6, 24, 72].map(h => `<button type="button" data-hours="${h}" aria-pressed="${h === S.hours}">${h === 72 ? "3 days" : h + " h"}</button>`).join("")}</div>
      <button class="btn quiet" type="button" data-showall aria-pressed="${S.showAll}">${S.showAll ? "Oxygen and heart rate only" : "Show every measurement"}</button>`);
  drawTimeline(story);
  paint("details", $("#ws-details"), detailPanels(p, story));
}

// The history chart: oxygen and heart rate (or every measurement) on one shared time axis, with a synchronised hover line
function drawTimeline(story) {
  const holder = $("#timeline");
  if (!holder) return;
  const from = ms(story.from), to = ms(story.now);
  const W = Math.max(260, (holder.clientWidth || 800) - 150), H = 76;
  const t = story.series.t.map(ms);
  const x = time => ((time - from) / (to - from)) * W;
  const target = story.limits.spo2_low;
  const rows = [];
  const actColour = { sleeping: "rgba(217,200,245,.10)", resting: "rgba(217,200,245,.16)", working: "rgba(244,182,196,.18)",
                      walking: "rgba(244,182,196,.26)", exercise: "rgba(255,181,71,.26)" };
  const segs = story.activity.map(s => {
    const a = Math.max(0, x(ms(s.start))), b = Math.min(W, x(ms(s.end)) + W / (story.hours * 60));
    const label = b - a > 70 ? `<text x="${a + 7}" y="19" fill="#f3dbe2" font-size="11">${esc(ACTIVITY[s.activity] || s.activity)}</text>` : "";
    return `<rect x="${a.toFixed(1)}" y="2" width="${Math.max(1, b - a).toFixed(1)}" height="26" rx="6" fill="${actColour[s.activity] || "rgba(255,255,255,.06)"}"/>${label}`;
  }).join("");
  rows.push(`<div class="tl-label"><div class="k">Doing</div></div><div class="tl-row band tl-plot"><svg class="tl-svg" viewBox="0 0 ${W} 30" width="${W}" height="30" role="img" aria-label="What the patient was doing">${segs}</svg></div>`);

  const alertLines = story.alerts.map(a => x(ms(a.measured_at))).filter(v => v >= 0 && v <= W);
  const wanted = S.showAll ? Object.keys(M) : ["spo2", "heart_rate"];
  const measures = wanted.filter(m => story.every[m] != null && story.series[m].some(v => v != null));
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
    if (usual != null) svg += `<line x1="0" x2="${W}" y1="${y(usual).toFixed(1)}" y2="${y(usual).toFixed(1)}" stroke="#aab4cc" stroke-dasharray="1 4" opacity=".7"/>`;
    for (const l of limits) svg += `<line x1="0" x2="${W}" y1="${y(l).toFixed(1)}" y2="${y(l).toFixed(1)}" stroke="#ff7a66" stroke-dasharray="5 4" opacity=".85"/>`;
    for (const ax of alertLines) svg += `<line x1="${ax.toFixed(1)}" x2="${ax.toFixed(1)}" y1="0" y2="${H}" stroke="#ff7a66" stroke-width="1.5" opacity=".8"/>`;
    if (every >= 60 || known.length < 40) {
      svg += known.map(([tt, v]) => `<circle cx="${x(tt).toFixed(1)}" cy="${y(v).toFixed(1)}" r="3.5" fill="#d9c8f5"/>`).join("");
    } else {
      const gap = Math.max(3 * every, 15) * 60000;
      let run = [], prev = null;
      const runs = [];
      for (const [tt, v] of known) {
        if (prev != null && tt - prev > gap) { runs.push(run); run = []; }
        run.push(`${x(tt).toFixed(1)},${y(v).toFixed(1)}`); prev = tt;
      }
      runs.push(run);
      svg += runs.map(r => r.length > 1 ? `<polyline points="${r.join(" ")}" fill="none" stroke="#d9c8f5" stroke-width="1.6" stroke-linejoin="round"/>`
                                        : `<circle cx="${r[0].split(",")[0]}" cy="${r[0].split(",")[1]}" r="2" fill="#d9c8f5"/>`).join("");
    }
    if (m === "heart_rate" || m === "spo2") {
      svg += vals.map((v, i) => v != null && (story.series.status[i] === "Warning" || story.series.status[i] === "Critical")
        ? `<circle cx="${x(t[i]).toFixed(1)}" cy="${y(v).toFixed(1)}" r="3" fill="${story.series.status[i] === "Critical" ? "#ff7a66" : "#ffb547"}"/>` : "").join("");
    }
    const L = story.patient.latest;
    const now = L[m] ? value(m, L) : null;
    rows.push(`<div class="tl-label" data-m="${m}"><div class="k">${esc(M[m].k)}</div>
        <div class="v ${L[m] ? tone(m, L[m].value, target) : "none"}">${now == null ? "–" : esc(now)} <span class="faint small">${esc(M[m].u)}</span></div>
        <div class="at"></div></div>
      <div class="tl-row tl-plot"><svg class="tl-svg" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" role="img" aria-label="${esc(M[m].k)} over the period">${svg}</svg></div>`);
  }
  if (S.showAll && story.every.irregular_rhythm != null) {
    const r = story.series.irregular_rhythm;
    const blocks = r.map((v, i) => v === 1 ? `<rect x="${x(t[i]).toFixed(1)}" y="6" width="${Math.max(2, W / (story.hours * 4)).toFixed(1)}" height="18" fill="#ffb547"/>` : "").join("");
    rows.push(`<div class="tl-label" data-m="irregular_rhythm"><div class="k">Heart rhythm</div><div class="v small">${r.some(v => v === 1) ? "Irregular episodes" : "Regular"}</div><div class="at"></div></div>
      <div class="tl-row band tl-plot"><svg class="tl-svg" viewBox="0 0 ${W} 30" width="${W}" height="30" role="img" aria-label="Irregular rhythm episodes">
        <line x1="0" x2="${W}" y1="15" y2="15" stroke="rgba(255,255,255,.08)"/>${blocks}</svg></div>`);
  }
  if (!measures.length) rows.push('<div></div><p class="faint">No readings in this period.</p>');
  const stepH = (story.hours <= 6 ? 1 : story.hours <= 24 ? 3 : 12) * (W < 420 ? 2 : 1);   // fewer labels on a narrow chart
  const first = Math.ceil(from / (stepH * 3600e3)) * stepH * 3600e3;
  const ticks = [];
  for (let tt = first; tt <= to; tt += stepH * 3600e3) ticks.push(tt);
  const html = `<div class="tl-grid" id="tl-grid">${rows.join("")}<div></div><div class="tl-axis" id="tl-axis"></div><div class="cross" id="cross" hidden><span class="cross-time" id="cross-time"></span></div></div>`;
  const changed = paint("timeline", holder, html, () => {
    const axisEl = $("#tl-axis");
    for (const tt of ticks) {                       // positioned from script: the page's policy allows no inline styles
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
  const plot = grid && $(".tl-plot", grid);
  if (!grid || !plot) return;
  const nearest = target => {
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
  if (S.hoverAt != null && S.hoverAt >= from && S.hoverAt <= to) show(S.hoverAt);
  function show(when) {
    S.hoverAt = when;
    const box = plot.getBoundingClientRect(), gridBox = grid.getBoundingClientRect();
    cross.hidden = false;
    cross.style.left = `${box.left - gridBox.left + ((when - from) / (to - from)) * box.width}px`;
    label.textContent = new Date(when).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
    const i = nearest(when);
    for (const el of $$(".tl-label[data-m]", grid)) {
      const m = el.dataset.m, series = story.series[m];
      const reach = Math.max(3, (story.every[m] || 1) * 1.5) * 60000;
      let best = null;
      for (let k = Math.max(0, i - 400); k < Math.min(t.length, i + 400); k++) {
        if (series[k] != null && Math.abs(t[k] - when) <= reach && (best == null || Math.abs(t[k] - when) < Math.abs(t[best] - when))) best = k;
      }
      const at = el.querySelector(".at");
      if (best == null) { at.textContent = "no reading"; continue; }
      const v = series[best];
      at.textContent = m === "irregular_rhythm" ? (v ? "irregular" : "regular") : `${fmt(m, v)} at ${clock(story.series.t[best])}`;
    }
  }
}

// ---------- Patients: everyone, grouped by state ----------
VIEWS.patients = async function patients() {
  const groups = [["Alert", "Act now"], ["Keep an eye", "Keep an eye"], ["Stable", "Stable"], ["nosig", "No signal"]];
  const card = p => {
    const s = st(p), L = p.latest;
    const nums = ["spo2", "heart_rate", "systolic_bp"].filter(m => L[m]).slice(0, 2).map(m => {
      const t = tone(m, L[m].value, p.spo2_target);
      return `<div><span class="k">${esc(M[m].k)}</span><span class="v ${t === "crit" ? "v-act-text" : t === "warn" ? "v-eye-text" : ""}">${esc(value(m, L))}<span class="faint small"> ${esc(M[m].u)}</span></span></div>`;
    }).join("");
    const why = p.alert ? p.alert.reason : p.state !== "Stable" ? p.why : "";
    return `<a class="pcard glass c-${s.cls}" href="#/patient/${encodeURIComponent(p.id)}" aria-label="${esc(p.name)}, ${esc(s.word)}">
      <div class="pcard-top"><div><div class="pcard-name">${esc(p.name)}</div><div class="pcard-meta">${esc(p.id)} · ${esc(p.age_band)} · ${esc(conditions(p.conditions))}</div></div>
        ${pill(s.cls, s.word, s.icon)}</div>
      <div class="pcard-meta">${esc(p.kit.join(" + "))} · ${esc(place(p))}</div>
      <div class="pcard-nums">${nums || '<span class="faint small">No recent readings</span>'}</div>
      ${why ? `<div class="pcard-why">${esc(why)}</div>` : ""}</a>`;
  };
  const body = groups.map(([key, title]) => {
    const list = S.ov.patients.filter(p => key === "nosig" ? st(p).group === "nosignal" : p.state === key);
    if (!list.length) return "";
    return `<h2 class="group-title"><span>${title}</span><span class="n">${list.length}</span></h2><div class="pgrid">${list.map(card).join("")}</div>`;
  }).join("");
  paint("patients", $("#view"), `<div class="page-head"><div><h1>Patients</h1><p>${S.ov.patients.length} patients assigned to you. Choose one to open their monitoring workspace.</p></div></div>${body}`);
};

// ---------- Alerts ----------
VIEWS.alerts = async function alerts(gen) {
  const list = await api("/alerts?status=all");
  if (gen !== S.gen) return;
  const people = Object.fromEntries(S.ov.patients.map(p => [p.id, p]));
  const f = S.alertsFilter;
  const shown = list.filter(a => f === "all" || (f === "open" ? a.status === "open" : a.status !== "open"));
  const vit = a => {
    const v = a.vitals || {}, out = [];
    if (v.spo2 != null) out.push(`Oxygen <b>${Math.round(v.spo2)}%</b>`);
    if (v.heart_rate != null) out.push(`Heart rate <b>${Math.round(v.heart_rate)} bpm</b>`);
    if (v.systolic_bp != null) out.push(`Systolic BP <b>${Math.round(v.systolic_bp)}</b>`);
    return out;
  };
  const rows = shown.map(a => {
    const open = a.status === "open", p = people[a.patient_id];
    const state = open ? (a.escalated ? pill("act", "Escalated") : pill("act", "Open")) : pill("ok", "Acknowledged");
    const limit = p?.spo2_target != null && a.vitals?.spo2 != null ? [`Personal oxygen limit <b>${esc(p.spo2_target)}%</b>`] : [];
    const facts = [...vit(a), ...limit, `Triggered <b>${esc(dayClock(a.measured_at))}</b>`, `Readings <b>${esc(a.readings_in_episode)}</b>`,
                   open ? `${a.escalated ? "Escalation" : "Escalates in"} ${countdown(a)}` : `Acknowledged <b>${esc(a.acknowledged_at ? dayClock(a.acknowledged_at) : "")}</b>`];
    return `<article class="arow glass ${open ? "a-open" : "a-done"}"><span class="sel-icon ${open ? "i-act" : "i-ok"}">${icon(open ? "alert" : "check")}</span>
      <div><div class="arow-title"><a href="#/patient/${encodeURIComponent(a.patient_id)}">${esc(p?.name || a.patient_id)}</a><span class="faint small">${esc(a.patient_id)}</span>${state}</div>
        <div class="arow-reason">${esc(a.reason)}</div>
        <div class="arow-facts">${facts.map(x => `<span>${x}</span>`).join("")}${a.location ? "<span>Location shared (emergency only)</span>" : ""}</div></div>
      ${open ? `<button class="btn act-outline" type="button" data-ack="${a.id}">Acknowledge</button>` : ""}</article>`;
  }).join("");
  const counts = { open: list.filter(a => a.status === "open").length, acknowledged: list.filter(a => a.status !== "open").length, all: list.length };
  const empty = f === "open" ? `<div class="glass panel empty">${icon("check")}<div>No open alerts. All your patients are being monitored.</div></div>`
                             : '<div class="glass panel empty">No alerts here yet.</div>';
  const html = `<div class="page-head"><div><h1>Alerts</h1><p>One alert per episode. An alert nobody acknowledges for 10 minutes is escalated.</p></div>
      <div class="seg" role="group" aria-label="Which alerts">${[["open", "Open"], ["acknowledged", "Acknowledged"], ["all", "All"]].map(([k, t]) =>
        `<button type="button" data-alerts="${k}" aria-pressed="${f === k}">${t} · ${counts[k]}</button>`).join("")}</div></div>
    <div class="alist">${rows || empty}</div>`;
  if (paint("alerts", $("#view"), html)) tickCountdowns();
};

// ---------- Accuracy ----------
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
const bar = share => `<svg class="bar-svg" viewBox="0 0 100 8" preserveAspectRatio="none" aria-hidden="true"><rect width="100" height="8" fill="rgba(255,255,255,.07)"/>
  <rect width="${Math.max(0, Math.min(100, share * 100)).toFixed(1)}" height="8" fill="#f4b6c4"/></svg>`;

VIEWS.accuracy = async function accuracy(gen) {
  if (!S.accuracy) { const r = await api("/accuracy"); if (gen !== S.gen) return; S.accuracy = r; }
  const r = S.accuracy, sets = Object.keys(r.tests), watch = r.smartwatch;
  S.accuracySet = S.accuracySet && sets.includes(S.accuracySet) ? S.accuracySet : sets[0];
  const set = S.accuracySet;
  const kitCard = (title, what, rowFor) => `<section class="glass panel kit-card"><h3>${esc(title)}</h3><p class="what">${esc(what)}</p>
      <div class="bars">${sets.map(name => { const [caught, sub] = rowFor(name);
        return `<div class="bar-row"><div class="bar-top"><span>${esc(name)}</span><b>${pct(caught)}</b></div>${bar(caught)}<div class="sub">${esc(sub)}</div></div>`; }).join("")}</div></section>`;
  const kits = [
    kitCard("Hospital bedside monitor", `Every vital sign, judged by gradient boosting trained on real ICU records; alerts at a risk of ${Math.round(r.critical_threshold * 100)}% or more.`,
      n => [r.tests[n].recall_critical, `${pct(r.tests[n].precision_critical)} of alerts right · F1 ${f1(r.tests[n].precision_critical, r.tests[n].recall_critical).toFixed(2)}`]),
    kitCard("Smartwatch only", `Early-warning points of heart rate and oxygen, flag at ${watch.alert_score}. A watch alone cannot see blood pressure or temperature.`,
      n => [watch.tests[n].recall_critical, `${pct(watch.tests[n].flagged_warning_or_critical)} of flags needed attention · ${(watch.tests[n].hours_flagged * 100).toFixed(1)}% of hours flagged`]),
    kitCard("Smartwatch + BP bracelet", `Adds blood pressure from a cuffless bracelet (a few readings a day), flag at ${watch.bp_bracelet_alert_score}.`,
      n => [watch.tests[n].with_bp_bracelet.recall_critical, `${pct(watch.tests[n].with_bp_bracelet.flagged_warning_or_critical)} of flags needed attention · ${(watch.tests[n].with_bp_bracelet.hours_flagged * 100).toFixed(1)}% of hours flagged`]),
  ].join("");
  const compare = watch.comparison.filter(c => c["test set"] === set).map(c => `<tr><td>${esc(c.approach)}</td><td>${pct(c["recall: Critical"])}</td>
      <td>${pct(c["precision: Critical"])}</td><td>${pct(c["flagged Warning or Critical"])}</td><td>${(c["hours flagged"] * 100).toFixed(1)}%</td></tr>`).join("");
  const html = `<div class="page-head"><div><h1>Accuracy</h1><p>Share of deteriorations (Critical hours) each kit catches, on patients the system never saw while it was built.</p></div></div>
    <p class="lead">Measured on real, anonymous ICU records: PhysioNet Challenge 2019 hospitals A and B, and the eICU demo database. A missed emergency is the dangerous mistake, so the large number is how many Critical hours were caught.</p>
    <div class="kits">${kits}</div>
    <h2 class="section-title"><span>Confusion matrices</span><span class="seg" role="group" aria-label="Test set">${sets.map(s => `<button type="button" data-set="${esc(s)}" aria-pressed="${s === set}">${esc(s)}</button>`).join("")}</span></h2>
    <div class="matrices">
      <section class="glass panel"><h3 class="panel-title">Bedside monitor</h3>${matrix(r.tests[set].confusion, ["Normal", "Warning", "Critical"])}<p class="note">Rows: what the hour really was. Columns: what the system said.</p></section>
      <section class="glass panel"><h3 class="panel-title">Smartwatch only</h3>${matrix(watch.tests[set].confusion, ["Not flagged", "Flagged"])}</section>
      <section class="glass panel"><h3 class="panel-title">Smartwatch + BP bracelet</h3>${matrix(watch.tests[set].with_bp_bracelet.confusion, ["Not flagged", "Flagged"])}</section></div>
    <h2 class="section-title"><span>Every approach compared · ${esc(set)}</span></h2>
    <section class="glass panel"><div class="table-wrap"><table class="t"><thead><tr><th>Approach</th><th>Critical caught</th><th>Flags that were Critical</th><th>Flags needing attention</th><th>Hours flagged</th></tr></thead><tbody>${compare}</tbody></table></div>
      <p class="note">Breathing rate is not scored: against these labels, which were built without it, adding it raises false alarms, so this data cannot show a benefit. Source: experiments/watch_model.py.</p></section>`;
  paint("accuracy", $("#view"), html);
};

// ---------- Activity log (quieter on purpose) ----------
VIEWS.log = async function log(gen) {
  if (!S.logRows || Date.now() - S.logAt > LOG_EVERY - 500) {
    const rows = await api("/audit");
    if (gen !== S.gen) return;
    S.logRows = rows; S.logAt = Date.now();
  }
  const rows = S.logRows, actions = [...new Set(rows.map(r => r.action))].sort();
  const shown = rows.filter(r => !S.logFilter || r.action === S.logFilter);
  const html = `<div class="page-head"><div><h1>Activity log</h1><p>Every log-in, patient view, refused access, limit change and acknowledgement, with who and when.</p></div>
      <label class="muted small">Show <select id="log-filter" class="filter"><option value="">everything</option>${actions.map(a => `<option ${a === S.logFilter ? "selected" : ""}>${esc(a)}</option>`).join("")}</select></label></div>
    <section class="glass log-panel"><div class="table-wrap"><table class="t"><thead><tr><th>When</th><th>Action</th><th>Patient</th><th>Detail</th></tr></thead>
      <tbody>${shown.map(r => `<tr><td>${esc(new Date(r.at).toLocaleString("en-GB"))}</td><td>${esc(r.action)}</td><td>${esc(r.patient_id || "")}</td><td>${esc(r.detail || "")}</td></tr>`).join("") ||
        '<tr><td colspan="4" class="faint">Nothing recorded yet.</td></tr>'}</tbody></table></div></section>`;
  if (!$("#log-filter") || document.activeElement !== $("#log-filter")) paint("log", $("#view"), html);
};

// ---------- Change limits (centred glass modal) ----------
let limitsReturn = null;
async function openLimits() {
  const id = S.selected;
  const limits = S.story?.patient.id === id ? S.story.limits : await api(`/patients/${encodeURIComponent(id)}/thresholds`);
  const p = selectedCard();
  $("#limits-who").textContent = `${p?.name || id} · ${id}. Leave a box empty for no limit.`;
  $("#limits-fields").innerHTML = LIMIT_FIELDS.map(([k, t, u]) => `<label>${esc(t)} (${esc(u)}) <span class="now">now ${limits[k] ?? "none"}</span>
      <input name="${k}" inputmode="decimal" autocomplete="off" value="${esc(limits[k] ?? "")}"></label>`).join("");
  $("#limits-reason").value = ""; $("#limits-msg").textContent = ""; $("#limits-msg").className = "small";
  limitsReturn = document.activeElement;
  $("#limits-modal").hidden = false;
  $("#limits-form input").focus();
}
function closeLimits() { $("#limits-modal").hidden = true; if (limitsReturn?.focus) limitsReturn.focus(); }
$("#limits-form").addEventListener("submit", async ev => {
  ev.preventDefault();
  const form = new FormData(ev.target), msg = $("#limits-msg");
  const body = { reason: String(form.get("reason") || "").trim() };
  if (!body.reason) { msg.className = "small error"; msg.textContent = "Enter a reason for the change: it is saved in the activity log."; $("#limits-reason").focus(); return; }
  for (const [k, t] of LIMIT_FIELDS) {
    const raw = String(form.get(k) || "").trim();
    if (raw && Number.isNaN(Number(raw))) { msg.className = "small error"; msg.textContent = `${t}: enter a number, or leave it empty.`; return; }
    body[k] = raw ? Number(raw) : null;
  }
  try {
    await api(`/patients/${encodeURIComponent(S.selected)}/thresholds`, { method: "PUT", body: JSON.stringify(body) });
    msg.className = "small ok"; msg.textContent = "Saved, and recorded in the activity log.";
    S.storyKey = null;
    setTimeout(() => { closeLimits(); refreshNow(); }, 900);
  } catch (e) {
    msg.className = "small error";
    const named = text => LIMIT_FIELDS.reduce((s, [k, label]) => s.replaceAll(k + ":", label + ":"), String(text));
    msg.textContent = e.status === 422 ? "Not saved, the value is not possible. " + e.body.detail.problems.map(named).join("; ") :
                      e.status === 403 ? "Only this patient's own clinician can change their limits." : "Not saved: please try again.";
  }
});
document.addEventListener("keydown", ev => { if (ev.key === "Escape" && !$("#limits-modal").hidden && $("#emergency").hidden) closeLimits(); });

// ---------- clicks (one listener for the whole page) ----------
document.addEventListener("click", async ev => {
  if (ev.target.closest("[data-close-limits]")) { closeLimits(); return; }
  if (ev.target.closest("[data-limits]")) { openLimits().catch(() => {}); return; }
  const ack = ev.target.closest("[data-ack]");
  if (ack) {
    ev.preventDefault(); ack.disabled = true; ack.textContent = "Acknowledging…";
    try { await api(`/alerts/${ack.dataset.ack}/acknowledge`, { method: "POST" }); } catch { ack.textContent = "Try again"; ack.disabled = false; return; }
    S.storyKey = null; S.painted = {}; refreshNow();
    return;
  }
  const hours = ev.target.closest("[data-hours]");
  if (hours) { S.hours = Number(hours.dataset.hours); S.hoverAt = null; refreshNow(); return; }
  const detail = ev.target.closest("[data-detail]");
  if (detail) { S.detailTab = detail.dataset.detail; S.painted.details = null; renderWorkspace(); return; }
  if (ev.target.closest("[data-showall]")) { S.showAll = !S.showAll; S.painted.timeline = null; S.painted.tools = null; renderWorkspace(); return; }
  const filter = ev.target.closest("[data-alerts]");
  if (filter) { S.alertsFilter = filter.dataset.alerts; refreshNow(); return; }
  const set = ev.target.closest("[data-set]");
  if (set) { S.accuracySet = set.dataset.set; refreshNow(); }
});
document.addEventListener("change", ev => {
  if (ev.target.id === "log-filter") { S.logFilter = ev.target.value; S.painted.log = null; ev.target.blur(); refreshNow(); }
});

fillIcons();
(function start() {
  if (!S.token) { $("#login").hidden = false; return; }
  showApp();
})();
