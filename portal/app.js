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
            hours: 24, metric: null, alertsFilter: "open", logFilter: "", accuracySet: null, logAt: 0, accuracy: null,
            emId: null, hoverAt: null, folds: { history: false, events: false }, entered: null, minimised: new Set() };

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
  play: '<circle cx="12" cy="12" r="9"/><path d="M10 8.5v7l5.5-3.5z"/>',
  chevron: '<path d="m6 9 6 6 6-6"/>',
};
const icon = name => `<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">${ICONS[name] || ""}</svg>`;
function fillIcons(root = document) { $$("[data-icon]", root).forEach(el => { if (!el.firstElementChild) el.innerHTML = icon(el.dataset.icon); }); }

// ---------- the logo: the pulse icon's heartbeat drawn in pixels on a dark orange tile ----------
// The 26 pixel positions are the pulse line (M8 22h7l4-9 6 18 4-9h7) snapped to a 2.5-unit grid.
const LOGO_PX = [[0, 0], [1, 0], [2, 0], [3, 0], [3, -1], [3, -2], [4, -2], [4, -3], [4, -4], [5, -3], [5, -2], [5, -1], [5, 0], [6, 0], [6, 1],
                 [6, 2], [6, 3], [7, 3], [7, 4], [7, 2], [8, 2], [8, 1], [8, 0], [9, 0], [10, 0], [11, 0]];
let logoCount = 0;
function fillLogos() {
  $$("[data-logo]").forEach(el => {
    if (el.firstElementChild) return;
    const id = `logo-fill-${++logoCount}`;
    el.innerHTML = `<svg viewBox="0 0 44 44" aria-hidden="true" focusable="false"><defs><linearGradient id="${id}" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#ff7a2e"/><stop offset="1" stop-color="#8a2c08"/></linearGradient></defs>
      <rect x="2" y="2" width="40" height="40" rx="12" fill="url(#${id})"/>
      ${LOGO_PX.map(([c, r]) => `<rect class="px" x="${(7.2 + c * 2.5).toFixed(2)}" y="${(20.9 + r * 2.5).toFixed(2)}" width="2.2" height="2.2" rx=".4"/>`).join("")}</svg>`;
    // a light runs along the line, pixel by pixel (set from the script: the page's policy allows no inline styles)
    $$(".px", el).forEach((px, i) => { px.style.animationDelay = `${(i * 0.055).toFixed(3)}s`; });
  });
}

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
  const words = (S.name || "").split(" ").filter(Boolean);          // "Community clinician 1" -> "C1"
  const last = words.length > 1 ? words[words.length - 1] : "";
  $("#me-initials").textContent = ((words[0] || "?")[0] + (/^\d+$/.test(last) ? last : (last[0] || ""))).toUpperCase();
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
  $$(".rail [data-nav]").forEach(a => a.dataset.nav === next.view ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current"));
  const stay = before?.view === "overview" && next.view === "overview" && $("#ws");
  if (next.view === "overview") {
    const chosen = next.id || null;                  // no patient in the address: the one who most needs attention
    if (chosen !== S.selected) { S.selected = chosen; S.hoverAt = null; S.painted = {}; S.storyKey = null; }
    if (!chosen) S.selected = null;
  }
  if (stay) {
    $("#ws").classList.add("switching");
  } else {
    S.painted = {}; S.entered = null;              // arriving on the page: the cards animate in again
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
  $("#live-text").textContent = on ? `Live · ${new Date().toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" })}` : "No live data";
  $("#live").title = $("#live-text").textContent;
  $("#me-initials").title = `${S.name || ""} · ${$("#live-text").textContent}`;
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
    if (S.route?.view === "overview" && S.story) { S.painted.hist = null; S.painted.selector = null; drawHistory(S.story); renderSide(); }
  }, 150);
});

// ---------- the demo switch (shown only when the server has demo controls, DEMO_CONTROLS=1) ----------
function showDemo(d) {
  const b = $("#demo");
  b.hidden = !d.enabled;
  b.setAttribute("aria-checked", String(!!d.on));
  b.classList.toggle("on", !!d.on);
  $(".demo-label", b).textContent = d.on ? "Demo on" : "Demo mode";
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
  const fact = (k, val, unit, hot) => `<div class="em-fact ${hot ? "hot" : ""}"><div class="k">${esc(k)}</div><div class="fv">${val}${unit ? `<small>${esc(unit)}</small>` : ""}</div></div>`;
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
const SHORT = { systolic_bp: "Blood pressure", skin_temp_change: "Skin temp" };
const withUnit = (m, v) => `${fmt(m, v)}${M[m].u === "%" ? "%" : m === "skin_temp_change" ? " °C" : " " + M[m].u}`;
const rangeText = () => S.hours === 72 ? "last 3 days" : `last ${S.hours} h`;

// A folded section: closed until clicked, then it slides open (it remembers being open while you move between patients)
const fold = (key, title) => `<section class="fold ${S.folds[key] ? "open" : ""}" id="fold-${key}">
    <button class="fold-head" type="button" data-fold="${key}" aria-expanded="${S.folds[key]}" aria-controls="fold-${key}-body">
      <span class="ttl">${title}</span><span class="sum" id="fold-${key}-sum"></span>${icon("chevron").replace('class="icon"', 'class="icon chev"')}</button>
    <div class="fold-body" id="fold-${key}-body"><div class="fold-inner"><div class="fold-pad" id="fold-${key}-pad"></div></div></div></section>`;

VIEWS.overview = async function overview(gen) {
  if (!S.ov.patients.length) { paint("none", $("#view"), '<div class="glass panel empty">No patients are assigned to you.</div>'); return; }
  if (!selectedCard()) {
    S.selected = mostUrgent().id; S.painted = {}; S.storyKey = null;
    history.replaceState(null, "", `#/patient/${encodeURIComponent(S.selected)}`);
  }
  if (!$("#ws")) {
    $("#view").innerHTML = `<div class="ov">
      <section class="ws" id="ws" aria-live="off"><div id="ws-head"></div><div id="ws-status"></div>
        <div class="vitals" id="ws-vitals"></div>${fold("history", "Monitoring history")}${fold("events", "Patient history")}</section>
      <aside class="side" aria-label="Your patients"><section class="glass panel" id="selector"></section></aside></div>`;
    $("#fold-history-pad").innerHTML = '<div class="hist-tools" id="hist-tools"></div><div class="hist" id="hist"></div>';
    $("#fold-events-pad").innerHTML = '<div id="events"></div>';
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

// The patient list: who needs attention first, one line each
function renderSide() {
  const groups = [["attention", "Needs attention"], ["stable", "Stable"], ["nosignal", "No signal"]];
  const row = p => {
    const s = st(p), L = p.latest;
    const key = L.spo2 ? `O₂ ${value("spo2", L)}` : L.heart_rate ? `♥ ${value("heart_rate", L)}` : "";
    const keyTone = L.spo2 ? tone("spo2", L.spo2.value, p.spo2_target) : L.heart_rate ? tone("heart_rate", L.heart_rate.value) : "";
    const val = s.cls === "nosig" && p.last_reading ? `last ${clock(p.last_reading)}` : key;
    return `<a class="sel-row" href="#/patient/${encodeURIComponent(p.id)}" ${p.id === S.selected ? 'aria-current="true"' : ""}
        aria-label="${esc(p.name)}, ${esc(s.word)}"><span class="dot d-${s.cls}"></span><span class="sel-name">${esc(p.name)}</span>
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
    : `<h2 class="panel-title"><span>Patients</span><span>${S.ov.patients.length}</span></h2>${body}`;
  const wasOpen = $("#selector details")?.open;
  paint("selector", $("#selector"), html, el => { if (wasOpen) el.querySelector("details").open = true; });
}

// The status strip: one word, one sentence, and the one action that matters now
function statusPanel(p) {
  const s = st(p), a = p.alert;
  const change = '<button class="btn ghost" type="button" data-limits>Change limits</button>';
  let text, facts = [], actions = change;
  if (a) {
    text = esc(a.reason);
    facts = [`Started <b>${esc(clock(a.measured_at))}</b>`, `${a.escalated ? "Escalation" : "Escalates in"} ${countdown(a)}`];
    actions = `${change}<button class="btn primary" type="button" data-ack="${a.id}">Acknowledge alert</button>`;
  } else if (p.state === "Stable") {
    const changes = p.changes.map(c => esc(c.text));
    text = changes.length ? "Within limits. Compared with usual: " + changes.join("; ") + "." : "Within limits, and no significant change from this patient's usual readings.";
  } else {
    text = esc(p.why) + ".";
    if (p.state !== "Keep an eye" && p.last_reading) {
      facts = [`Last reading <b>${esc(clock(p.last_reading))}</b> (${esc(ago(p.last_reading))})`,
               Object.keys(p.latest).length ? "the values below are the last received, not live" : "old values are not shown as current"];
    }
  }
  return `<section class="status s-${s.cls}" aria-label="Clinical status"><span class="status-dot"></span><span class="status-word">${esc(s.word)}</span>
    <div class="status-main"><div class="status-text">${text}</div>${facts.length ? `<div class="status-facts">${facts.map(f => `<span>${f}</span>`).join("")}</div>` : ""}</div>
    <div class="status-actions">${actions}</div></section>`;
}

// A small trend line of the latest readings (the last two hours, or the last few readings of a sparse measurement)
function spark(m, story, cls) {
  const t = story.series.t, vals = story.series[m] || [];
  const known = [];
  for (let i = 0; i < vals.length; i++) if (vals[i] != null) known.push([ms(t[i]), vals[i]]);
  if (known.length < 2) return '<svg class="spark" viewBox="0 0 120 28" aria-hidden="true"></svg>';
  const end = known[known.length - 1][0], every = story.every[m] || 1;
  let pts = known.filter(([tt]) => tt >= end - Math.max(2 * 3600e3, every * 8 * 60000));
  if (pts.length < 2) pts = known.slice(-8);
  if (pts.length > 40) {                                    // minute-by-minute readings: average them into 30 steps, so the trend shows
    const a = pts[0][0], size = (end - a) / 30 || 1, sums = new Map();
    for (const [tt, v] of pts) { const k = Math.min(29, Math.floor((tt - a) / size)), b = sums.get(k) || [0, 0, 0]; sums.set(k, [b[0] + tt, b[1] + v, b[2] + 1]); }
    pts = [...sums.values()].map(([st_, sv, n]) => [st_ / n, sv / n]);
  }
  const t0 = pts[0][0], t1 = pts[pts.length - 1][0];
  let lo = Math.min(...pts.map(q => q[1])), hi = Math.max(...pts.map(q => q[1]));
  const least = (M[m]?.span || 1) / 4;                       // do not magnify tiny wobbles into big swings
  if (hi - lo < least) { const mid = (hi + lo) / 2; lo = mid - least / 2; hi = mid + least / 2; }
  const X = tt => t1 === t0 ? 60 : ((tt - t0) / (t1 - t0)) * 120;
  const Y = v => 25 - ((v - lo) / (hi - lo)) * 22;
  const d = pts.map(([tt, v], i) => `${i ? "L" : "M"}${X(tt).toFixed(1)} ${Y(v).toFixed(1)}`).join(" ");
  return `<svg class="spark ${cls}" viewBox="0 0 120 28" preserveAspectRatio="none" aria-hidden="true"><path pathLength="1" d="${d}"/></svg>`;
}

function vitalTiles(p, story, enter) {
  const L = p.latest, usual = story.usual, limits = story.limits, stale = p.state === "No signal";
  const order = ["spo2", "heart_rate", "resp_rate", "systolic_bp", "glucose", "temperature", "skin_temp_change"]
    .filter(m => story.every[m] != null);
  const tiles = order.map(m => {
    const x = L[m], v = x ? x.value : null;
    let t = tone(m, v, p.spo2_target);
    if (outside(m, v, limits)) t = "crit";
    const band = normalBand(m);
    const dir = m === "skin_temp_change" ? "Changed" : m === "spo2" ? "Low" : band && v > band[1] ? "High" : "Low";
    const flag = x && (t === "crit" || t === "warn") ? `<span class="flag">${dir}</span>` : "";
    const sparse = (story.every[m] || 1) >= 60 || (x && Date.now() - ms(x.at) > 15 * 60000);
    const u = usual[m] != null ? `usual ${fmt(m, usual[m])}` : "usual not known yet";
    const when = x && (sparse || stale) ? ` · ${clock(x.at)}` : "";
    const cls = x == null ? "v-none" : t === "crit" ? "v-act" : t === "warn" ? "v-eye" : "";
    const shown = x ? value(m, L) : "–";
    const countTo = enter && x && /^[+-]?\d+(\.\d+)?$/.test(shown) ? ` data-to="${esc(shown)}"` : "";
    const unit = x ? (m === "skin_temp_change" ? "°C" : M[m].u) : "", long = shown.length > 4;   // 148/93: the unit moves up beside the name
    return `<article class="v ${cls} ${stale ? "stale" : ""}" aria-label="${esc(M[m].k)}">
      <div class="v-top">${long && unit ? `${m === "systolic_bp" ? "BP" : esc(SHORT[m] || M[m].k)} <span class="faint">${esc(unit)}</span>` : esc(SHORT[m] || M[m].k)}</div>
      <div class="v-val ${long ? "long" : ""}"><span${countTo}>${esc(shown)}</span>${long ? "" : `<span class="unit">${esc(unit)}</span>`}</div>
      ${spark(m, story, t === "crit" ? "sp-act" : t === "warn" ? "sp-eye" : x ? "" : "sp-none")}
      <div class="v-foot"><span>${esc(u + when)}</span>${flag}</div></article>`;
  });
  if (story.every.irregular_rhythm != null) {
    const r = L.irregular_rhythm, irregular = r && r.value;
    tiles.push(`<article class="v ${r ? (irregular ? "v-eye" : "") : "v-none"} ${stale ? "stale" : ""}" aria-label="Heart rhythm">
      <div class="v-top">Rhythm</div><div class="v-val txt">${r ? (irregular ? "Irregular" : "Regular") : "–"}</div>
      ${spark("irregular_rhythm", story, irregular ? "sp-eye" : r ? "" : "sp-none")}
      <div class="v-foot"><span>${r ? `checked ${esc(clock(r.at))}` : ""}</span></div></article>`);
  }
  return tiles.join("");
}

// Numbers count up when a patient's cards first arrive
function countUp(root) {
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  $$("[data-to]", root).forEach((el, k) => {
    const text = el.dataset.to, to = parseFloat(text), places = (text.split(".")[1] || "").length, plus = text.startsWith("+");
    const t0 = performance.now() + 200 + k * 90;
    const step = now => {
      const q = Math.min(1, Math.max(0, (now - t0) / 1000)), v = to * (1 - Math.pow(1 - q, 3));
      el.textContent = q >= 1 ? text : `${plus && v >= 0 ? "+" : ""}${v.toFixed(places)}`;
      if (q < 1) requestAnimationFrame(step);
    };
    el.textContent = `${plus ? "+" : ""}${(0).toFixed(places)}`;
    requestAnimationFrame(step);
  });
}

const LIMIT_FIELDS = [["spo2_low", "Oxygen below", "%"], ["hr_low", "Heart rate below", "bpm"], ["hr_high", "Heart rate above", "bpm"],
  ["sbp_low", "Systolic BP below", "mmHg"], ["sbp_high", "Systolic BP above", "mmHg"], ["temp_high", "Temperature above", "°C"],
  ["glucose_low", "Glucose below", "mg/dL"], ["glucose_high", "Glucose above", "mg/dL"]];

function renderWorkspace() {
  const story = S.story, p = selectedCard() || story.patient;
  const name = esc(p.name).replace(/(\S+)$/, "<em>$1</em>");
  paint("head", $("#ws-head"), `<div class="p-head"><h1 class="p-name">${name}</h1><span class="p-meta">${esc(p.id)} · ${esc(conditions(p.conditions))}</span></div>`);
  if (paint("status", $("#ws-status"), statusPanel(p))) tickCountdowns();
  const enter = S.entered !== p.id, vit = $("#ws-vitals");
  const drawn = paint("vitals", vit, p.last_reading ? vitalTiles(p, story, enter)
        : '<div class="glass panel empty">Waiting for the first readings from this patient\'s kit. Nothing is shown until real readings arrive.</div>');
  if (drawn) {
    vit.classList.toggle("enter", enter);
    if (enter) {
      $$(".v", vit).forEach((card, i) => { card.style.animationDelay = `${i * 70}ms`; });   // set from the script: no inline styles
      countUp(vit);
    }
  }
  if (p.last_reading) S.entered = p.id;
  const m = pickMetric(story);
  paint("sum-history", $("#fold-history-sum"), m ? `${esc(M[m].k)} · ${rangeText()}` : "No readings yet");
  paint("tools", $("#hist-tools"), histTools(story));
  drawHistory(story);
  const n = story.events.length;
  paint("sum-events", $("#fold-events-sum"), `${n ? n : "No"} event${n === 1 ? "" : "s"} · ${rangeText()}`);
  paint("events", $("#events"), eventsList(story));
}

// ---------- Monitoring history: one measurement at a time, labelled on the chart itself (no legend to decode) ----------
function measuresIn(story) { return Object.keys(M).filter(m => story.every[m] != null && story.series[m]?.some(v => v != null)); }
function pickMetric(story) {
  const avail = measuresIn(story);
  if (!avail.includes(S.metric)) S.metric = avail.includes("spo2") ? "spo2" : avail[0] || null;
  return S.metric;
}
function histTools(story) {
  return `<div class="seg" role="group" aria-label="Measurement">${measuresIn(story).map(m =>
      `<button type="button" data-metric="${m}" aria-pressed="${m === S.metric}">${esc(SHORT[m] || M[m].k)}</button>`).join("")}</div>
    <div class="seg" role="group" aria-label="Time range">${[6, 24, 72].map(h =>
      `<button type="button" data-hours="${h}" aria-pressed="${h === S.hours}">${h === 72 ? "3 days" : h + " h"}</button>`).join("")}</div>`;
}

function drawHistory(story) {
  const holder = $("#hist");
  if (!holder) return;
  const m = pickMetric(story);
  if (!m) { paint("hist", holder, '<p class="faint">No readings in this period.</p>'); return; }
  const W = Math.max(280, Math.round(holder.clientWidth || 700)), H = 222, top = 24, bottom = 196;
  const from = ms(story.from), to = ms(story.now);
  const t = story.series.t.map(ms), vals = story.series[m], every = story.every[m] || 1;
  const x = time => ((time - from) / (to - from)) * W;
  const known = vals.map((v, i) => [t[i], v]).filter(([, v]) => v != null);
  const usual = story.usual[m], Lm = story.limits;
  const limits = ({ spo2: [["personal limit", Lm.spo2_low]], heart_rate: [["low limit", Lm.hr_low], ["high limit", Lm.hr_high]],
                    systolic_bp: [["low limit", Lm.sbp_low], ["high limit", Lm.sbp_high]], glucose: [["low limit", Lm.glucose_low], ["high limit", Lm.glucose_high]],
                    temperature: [["high limit", Lm.temp_high]] }[m] || []).filter(([, v]) => v != null);
  let lo = Math.min(...known.map(k => k[1]), ...limits.map(l => l[1]), usual ?? Infinity);
  let hi = Math.max(...known.map(k => k[1]), ...limits.map(l => l[1]), usual ?? -Infinity);
  if (hi - lo < M[m].span) { const mid = (hi + lo) / 2; lo = mid - M[m].span / 2; hi = mid + M[m].span / 2; }
  if (M[m].max != null && hi > M[m].max) { lo -= hi - M[m].max; hi = M[m].max; }
  const pad = (hi - lo) * 0.12; lo -= pad; hi += pad;
  const y = v => bottom - ((v - lo) / (hi - lo)) * (bottom - top);
  let svg = `<line class="base" x1="0" x2="${W}" y1="${bottom}" y2="${bottom}"/>`;
  for (const [label, v] of limits) {               // the patient's own limits: dashed red, named on the line
    const yy = y(v), below = usual != null ? v < usual : yy < (top + bottom) / 2;
    svg += `<line class="limit" x1="0" x2="${W}" y1="${yy.toFixed(1)}" y2="${yy.toFixed(1)}"/>
      <text class="limit-t" x="4" y="${(below ? yy + 15 : yy - 6).toFixed(1)}">${esc(label)} ${esc(withUnit(m, v))}</text>`;
  }
  if (usual != null) {                              // the patient's usual value: dotted, named on the line
    const yy = y(usual);
    svg += `<line class="usual" x1="0" x2="${W}" y1="${yy.toFixed(1)}" y2="${yy.toFixed(1)}"/>
      <text x="4" y="${(yy - 6).toFixed(1)}">usual ${esc(withUnit(m, usual))}</text>`;
  }
  for (const a of story.alerts) {                   // when an alert was raised
    const ax = x(ms(a.measured_at));
    if (ax < 0 || ax > W) continue;
    svg += `<line class="alarm" x1="${ax.toFixed(1)}" x2="${ax.toFixed(1)}" y1="${top}" y2="${bottom}"/>
      <text class="alarm-t" x="${Math.min(Math.max(ax, 16), W - 16).toFixed(1)}" y="${top - 8}" text-anchor="middle">alert</text>`;
  }
  if (every >= 60 || known.length < 40) {           // sparse measurements: one dot per reading
    svg += known.map(([tt, v]) => `<circle class="pt" cx="${x(tt).toFixed(1)}" cy="${y(v).toFixed(1)}" r="3.5"/>`).join("");
  } else {                                          // frequent ones: a line, broken where there were no readings
    const gap = Math.max(3 * every, 15) * 60000, runs = [];
    let run = [], prev = null;
    for (const [tt, v] of known) {
      if (prev != null && tt - prev > gap) { runs.push(run); run = []; }
      run.push([x(tt), y(v)]); prev = tt;
    }
    runs.push(run);
    svg += runs.map(r => r.length > 1
      ? `<path class="ln" pathLength="1" d="${r.map(([px, py], i) => `${i ? "L" : "M"}${px.toFixed(1)} ${py.toFixed(1)}`).join(" ")}"/>`
      : `<circle class="pt" cx="${r[0][0].toFixed(1)}" cy="${r[0][1].toFixed(1)}" r="2"/>`).join("");
  }
  if (m === "heart_rate" || m === "spo2") {         // readings the server judged concerning, in the status colours
    svg += vals.map((v, i) => v != null && (story.series.status[i] === "Warning" || story.series.status[i] === "Critical")
      ? `<circle class="${story.series.status[i] === "Critical" ? "crit" : "warn"}" cx="${x(t[i]).toFixed(1)}" cy="${y(v).toFixed(1)}" r="2.6"/>` : "").join("");
  }
  const stepH = (story.hours <= 6 ? 1 : story.hours <= 24 ? 3 : 12) * (W < 520 ? 2 : 1);
  for (let tt = Math.ceil(from / (stepH * 3600e3)) * stepH * 3600e3; tt <= to; tt += stepH * 3600e3) {
    const tx = x(tt), anchor = tx < 24 ? "start" : tx > W - 24 ? "end" : "middle";
    svg += `<text x="${tx.toFixed(1)}" y="${H - 4}" text-anchor="${anchor}">${esc(story.hours > 24 ? dayClock(new Date(tt).toISOString()) : clock(new Date(tt).toISOString()))}</text>`;
  }
  const html = `<svg class="hist-svg" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" role="img" aria-label="${esc(M[m].k)}, ${rangeText()}">${svg}</svg>
    <div class="hist-cross" id="hist-cross" hidden></div><div class="hist-tip" id="hist-tip" hidden></div>`;
  if (paint("hist", holder, html)) histHover(story, m, t, from, to);
}

// Hover the chart to read the value at one moment
function histHover(story, m, t, from, to) {
  const holder = $("#hist"), svg = $(".hist-svg", holder), cross = $("#hist-cross"), tip = $("#hist-tip");
  if (!svg) return;
  const series = story.series[m], reach = Math.max(3, (story.every[m] || 1) * 1.5) * 60000;
  const clear = () => { S.hoverAt = null; cross.hidden = true; tip.hidden = true; };
  const show = when => {
    S.hoverAt = when;
    const box = svg.getBoundingClientRect(), px = ((when - from) / (to - from)) * box.width;
    let lo = 0, hi = t.length - 1;
    while (lo < hi) { const mid = (lo + hi) >> 1; if (t[mid] < when) lo = mid + 1; else hi = mid; }
    let best = null;
    for (let k = Math.max(0, lo - 400); k < Math.min(t.length, lo + 400); k++) {
      if (series[k] != null && Math.abs(t[k] - when) <= reach && (best == null || Math.abs(t[k] - when) < Math.abs(t[best] - when))) best = k;
    }
    cross.hidden = false; tip.hidden = false;
    cross.style.left = `${px}px`;                     // positioned from the script: the page's policy allows no inline styles
    tip.style.left = `${Math.min(Math.max(px, 70), box.width - 70)}px`;
    tip.textContent = best == null ? `no reading · ${clock(new Date(when).toISOString())}` : `${withUnit(m, series[best])} · ${clock(story.series.t[best])}`;
  };
  svg.addEventListener("mouseleave", clear);
  svg.addEventListener("mousemove", ev => {
    const box = svg.getBoundingClientRect(), px = ev.clientX - box.left;
    if (px < 0 || px > box.width || !t.length) { clear(); return; }
    show(from + (px / box.width) * (to - from));
  });
  if (S.hoverAt != null && S.hoverAt >= from && S.hoverAt <= to) show(S.hoverAt);
}

// Patient history: what happened, newest first
function eventsList(story) {
  const when = story.hours > 24 ? dayClock : clock;
  const items = story.events.slice(0, 60).map(e => `<li class="ev-${esc(e.kind)}"><time datetime="${esc(e.at)}">${esc(when(e.at))}</time><span class="d"></span><span>${esc(e.text)}</span></li>`).join("");
  return items ? `<ul class="events">${items}</ul>` : '<p class="faint">Nothing to report in this period.</p>';
}

// ---------- Patients: everyone, grouped by state ----------
VIEWS.patients = async function patients() {
  const groups = [["Alert", "Act now"], ["Keep an eye", "Keep an eye"], ["Stable", "Stable"], ["nosig", "No signal"]];
  const card = p => {
    const s = st(p), L = p.latest;
    const nums = ["spo2", "heart_rate", "systolic_bp"].filter(m => L[m]).slice(0, 2).map(m => {
      const t = tone(m, L[m].value, p.spo2_target);
      return `<div><span class="k">${esc(M[m].k)}</span><span class="pv ${t === "crit" ? "v-act-text" : t === "warn" ? "v-eye-text" : ""}">${esc(value(m, L))}<span class="faint small"> ${esc(M[m].u)}</span></span></div>`;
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
  <rect width="${Math.max(0, Math.min(100, share * 100)).toFixed(1)}" height="8" fill="#ff7a2e"/></svg>`;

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

// The history line draws itself when the section opens or the measurement changes (not on every refresh)
function drawIn() {
  const h = $("#hist");
  if (!h) return;
  h.classList.remove("drawing"); void h.offsetWidth; h.classList.add("drawing");
  clearTimeout(drawIn.timer); drawIn.timer = setTimeout(() => h.classList.remove("drawing"), 1800);
}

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
  const folder = ev.target.closest("[data-fold]");
  if (folder) {
    const key = folder.dataset.fold, open = !S.folds[key];
    S.folds[key] = open;
    $(`#fold-${key}`).classList.toggle("open", open); folder.setAttribute("aria-expanded", String(open));
    if (open && key === "history") drawIn();
    return;
  }
  const metric = ev.target.closest("[data-metric]");
  if (metric) {
    S.metric = metric.dataset.metric; S.hoverAt = null;
    S.painted.hist = S.painted.tools = S.painted["sum-history"] = null;
    renderWorkspace(); drawIn(); return;
  }
  const filter = ev.target.closest("[data-alerts]");
  if (filter) { S.alertsFilter = filter.dataset.alerts; refreshNow(); return; }
  const set = ev.target.closest("[data-set]");
  if (set) { S.accuracySet = set.dataset.set; refreshNow(); }
});
document.addEventListener("change", ev => {
  if (ev.target.id === "log-filter") { S.logFilter = ev.target.value; S.painted.log = null; ev.target.blur(); refreshNow(); }
});

fillIcons(); fillLogos();
(function start() {
  if (!S.token) { $("#login").hidden = false; return; }
  showApp();
})();
