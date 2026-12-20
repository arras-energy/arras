// Arras Energy page (UIDESIGN.md; arras decisions 16.14 to 16.21): the top bar,
// the Project tab, and the frames of the module editors, whose tabs, solvers,
// results, and issues arrive through the page protocol (arras.editor docs).
// Vanilla JS, no build step (decision 16.4, from eudoxys/pptools). The server
// is the only model of the projects: every change reloads the project.
"use strict";

const PROTOCOL = 1;
const STANDARD_TABS = [
  ["results", "Results", "What the active module editor reported after it loaded, saved, or solved the model"],
  ["issues", "Issues", "Errors and warnings of the active module editor"],
  ["agent", "Agent", "Agent sessions of the active module editor"],
  ["settings", "Settings", "Module settings, globals, display precision, data import, and agents"],
];
const SAVE_TIMEOUT = 300000;  // ms a module editor may take to save (save_model() limit, 300 s)
const READY_TIMEOUT = 60000;  // ms a module editor page may take to load (EditorServers.STARTUP_TIMEOUT)
const PROGRESS_KEEP = { done: 4000, error: 10000 };  // ms a finished status stays in the top bar
const SPLASH_MIN = 3000;  // ms the start screen shows at least, counted from the start of the page load (16.25)
const SETTINGS_KEY = "arras.settings", ROOTS_KEY = "arras.roots", PROJECT_KEY = "arras.project";
const AGENT_DEFAULTS = { agent: "claude", keySource: "default", key: "", keyFile: "" };
const AGENT_NAMES = { claude: "Claude (Anthropic)" };
const DROPNA_CHOICES = [["", "Keep them"], ["rows", "Drop rows (steps) with any missing value"],
  ["columns", "Drop columns with any missing value"], ["empty-rows", "Drop only empty rows (steps)"],
  ["empty-columns", "Drop only empty columns"]];

const S = {
  meta: null,
  projects: [],
  project: null,       // the open project (GET /api/projects/<name>)
  folder: "models",    // folder shown on the Project tab
  tab: "project",      // tab shown: project, a module tab id, results, issues, agent, settings
  frames: new Map(),   // key project|file|module -> frame (openFrame)
  active: null,        // key of the active module editor's frame
  info: {},            // module (or "arras") -> module_info() of the active model (Settings globals)
  infoError: {},       // module -> error reading it
  globalsEdit: {},     // module -> {global name -> value typed and not applied}
  globalsTab: null,    // module whose globals the Settings tab shows ("arras": the globals of no module)
  globalsFilter: "",   // text filtering the globals shown
  globalsSort: 0,      // order of the globals shown: 0 as defined, 1 by name ascending, -1 by name descending
  browse: null,        // projects folder chooser: {path, parent, folders, projects}
  settings: loadSettings(),
  resSort: {},         // Results table title -> {col, dir}
  resView: {},         // Results table title -> "plot" when its plot is shown instead of its rows
  nextId: 1,
  replies: new Map(),  // command id -> {resolve, reject, timer}
  progress: null,      // top bar progress: {text, status: busy|done|error, step?, total?, percent?, started}
  qsts: null,          // the open project's QSTS run: {project, run} (GET .../qsts), or null
  loading: 0,          // number of the project load in progress (a newer load stops an older one)
};

// ---- helpers ---------------------------------------------------------------

const $ = (sel, el = document) => el.querySelector(sel);
const $$ = (sel, el = document) => [...el.querySelectorAll(sel)];

function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "class") el.className = v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const kid of kids.flat(Infinity)) {
    if (kid === null || kid === undefined || kid === false) continue;
    el.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
  }
  return el;
}

async function api(path, body, form) {
  const opts = body === undefined && !form ? {} : {
    method: "POST",
    headers: form ? { "X-Arras": "1" } : { "X-Arras": "1", "Content-Type": "application/json" },
    body: form || JSON.stringify(body || {}),
  };
  const res = await fetch(path, opts);
  let data = {};
  try { data = await res.json(); } catch (e) { /* not JSON */ }
  if (!res.ok) throw Object.assign(new Error(data.error || `${res.status} ${res.statusText}`), { data, status: res.status });
  return data;
}

let toastTimer = null;
function toast(msg, error) {
  const t = $("#toast");
  t.textContent = msg;
  t.className = "toast" + (error ? " error" : "");
  t.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { t.hidden = true; }, error ? 6000 : 2500);
}

async function guarded(fn) {
  try { return await fn(); } catch (err) { toast(err.message, true); return null; }
}

function size(n) {
  if (n < 1024) return `${n} B`;
  const units = ["kB", "MB", "GB"];
  let u = -1;
  do { n /= 1024; u++; } while (n >= 1024 && u < units.length - 1);
  return `${n.toFixed(n < 10 ? 1 : 0)} ${units[u]}`;
}

function when(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  return isNaN(d) ? iso : d.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}

const enc = encodeURIComponent;
const projectApi = (path = "") => `/api/projects/${enc(S.project.name)}${path}`;

function store(key, value) { try { localStorage.setItem(key, JSON.stringify(value)); } catch (_) { /* no storage */ } }
function recall(key, fallback) {
  try { const v = localStorage.getItem(key); return v === null ? fallback : JSON.parse(v); } catch (_) { return fallback; }
}
function loadSettings() {
  const s = recall(SETTINGS_KEY, {}) || {};
  return { precision: s.precision || {}, dropna: s.dropna || "", agent: { ...AGENT_DEFAULTS, ...(s.agent || {}) } };
}

// ---- progress (top bar) ------------------------------------------------------
// One status in the top bar, after the solvers: loading a project, its modules,
// and their editors, and running a solver. While busy it shows a pulsing dot,
// the step (with a bar) when there are several, and the elapsed time; when
// finished it shows done (or failed) for a few seconds.

let progressTimer = null, progressTick = null;
function progress(text, { status = "busy", step, total, percent } = {}) {
  clearTimeout(progressTimer);
  const started = status === "busy" && S.progress && S.progress.status === "busy" ? S.progress.started : Date.now();
  S.progress = { text, status, step, total, percent, started };
  if (status === "busy") {
    if (!progressTick) progressTick = setInterval(renderProgress, 1000);
  } else {
    clearInterval(progressTick); progressTick = null;
    progressTimer = setTimeout(() => { S.progress = null; renderProgress(); }, PROGRESS_KEEP[status] || PROGRESS_KEEP.done);
  }
  renderProgress();
  splashProgress(text, { status, step, total });
}

function renderProgress() {
  const el = $("#progress"), p = S.progress;
  el.hidden = !p;
  if (!p) return;
  el.className = `progress ${p.status}`;
  const secs = Math.round((Date.now() - p.started) / 1000);
  const several = p.total > 1 && p.status === "busy";
  const percent = p.status === "busy" && typeof p.percent === "number" ? p.percent : null;  // a QSTS timeseries run
  el.title = p.text;
  el.replaceChildren(...[
    h("span", { class: "dot" }, p.status === "busy" ? "●" : p.status === "done" ? "✓" : "✕"),
    several || percent !== null ? h("span", { class: "bar" }, h("span", { style: `width:${percent !== null ? Math.round(percent) : Math.round(100 * (p.step - 1) / p.total)}%` })) : null,
    h("span", { class: "ptext" }, several ? `${p.step}/${p.total} ` : percent !== null ? `${Math.round(percent)}% ` : "", p.text),
    p.status === "busy" && secs >= 2 ? h("span", { class: "elapsed" }, `${secs} s`) : null].filter(Boolean));
}

// Start screen (16.25): index.html shows it before this script runs; it shows
// each initialization step (and the steps of the first project load, through
// progress()) until start() ends and SPLASH_MIN has passed since the page
// started loading, then fades out. An error stays on it until it closes.
let splashOpen = true, splashStatus = "busy";
function splashProgress(text, { status = "busy", step, total } = {}) {
  const el = $("#splash");
  if (!splashOpen || !el || splashStatus === "error") return;  // an error stays shown
  splashStatus = status;
  el.classList.toggle("error", status === "error");
  el.classList.toggle("done", status === "done");
  $("#splash-status").textContent = text;
  const bar = $(".splash-bar", el), fill = $("#splash-fill");
  const several = status === "busy" && total > 1;
  bar.classList.toggle("indeterminate", status === "busy" && !several);
  fill.style.width = several ? `${Math.round(100 * (step - 1) / total)}%` : status === "busy" ? "" : "100%";
}

async function closeSplash() {
  const el = $("#splash");
  if (!splashOpen || !el) return;
  const wait = SPLASH_MIN - performance.now();  // performance.now() counts from the start of the page load
  if (wait > 0) await new Promise(resolve => setTimeout(resolve, wait));
  splashOpen = false;
  hideSplash();
}

function hideSplash() {
  const el = $("#splash");
  el.classList.add("closing");
  setTimeout(() => { el.hidden = true; el.classList.remove("closing", "about"); }, 450);
}

// About box (16.26): the brand shows the start screen again, without the
// progress, with a table of the loaded modules (those of the open project, or
// every installed module when no project is open) and the version, copyright,
// and license of arras and of each module's distribution (GET /api/about).
// Close, Escape, or a click outside it closes it.
async function openAbout() {
  if (splashOpen) return;
  const el = $("#splash"), box = $("#splash-about");
  closeMenus();
  box.replaceChildren(h("p", { class: "caption" }, "Reading the modules…"));
  box.hidden = false;
  $(".splash-buttons", el).hidden = false;
  el.classList.remove("closing", "error", "done");
  el.classList.add("about");
  el.hidden = false;
  $("#splash-close").focus();
  let data;
  try {
    data = await api(`/api/about${S.project ? `?project=${enc(S.project.name)}` : ""}`);
  } catch (err) {
    box.replaceChildren(h("p", { class: "caption" }, `Modules not read: ${err.message}`));
    return;
  }
  const cell = (v, cls = "") => v ? h("td", { class: cls }, v) : h("td", { class: "none" }, "–");
  const row = (name, a, extra) => h("tr", {},
    h("td", {}, a.homepage ? h("a", { href: a.homepage, target: "_blank", rel: "noopener" }, name) : name, extra ? ` (${extra})` : ""),
    cell(a.distribution, "mono"), cell(a.version, "mono"), cell(a.license), cell(a.copyright));
  const rows = [row("arras", data.application, "core")].concat(data.modules.map(m =>
    row(m.module, m, m.installed ? (m.editor ? `editor: ${m.editor}` : "") : "not installed")));
  box.replaceChildren(
    h("p", { class: "caption" }, data.project
      ? `Modules of project ${data.project} (${data.modules.length})`
      : `Installed modules (${data.modules.length}); no project is open`),
    h("table", {}, h("thead", {}, h("tr", {}, ...["Module", "Distribution", "Version", "License", "Copyright"].map(t => h("th", {}, t)))),
      h("tbody", {}, ...rows)));
}

function closeAbout() {
  const el = $("#splash");
  if (splashOpen || el.hidden || !el.classList.contains("about")) return;
  hideSplash();
  $(".brand").focus();
}

// Solver progress: started when a solver is clicked or the module reports it
// busy, finished when it is no longer busy or the module sends its results
function solveStarted(f, label) {
  f.solving = label;
  f.solved = null;
  progress(`${f.title}: ${label}`);
}

function solveFinished(f, failed) {
  const label = f.solving || f.solved;
  if (!label) return;
  f.solving = null;
  f.solved = label;  // results that arrive after it went idle can still say it failed
  clearTimeout(f.solvedTimer);
  f.solvedTimer = setTimeout(() => { f.solved = null; }, PROGRESS_KEEP.error);
  progress(`${f.title}: ${label} ${failed ? "failed" : "done"}`, { status: failed ? "error" : "done" });
}

// ---- dialog ----------------------------------------------------------------

// Show a modal form; `fields` build the inputs, `submit(values)` may throw to
// keep the dialog open with the error shown.
function dialog(title, fields, okLabel, submit, danger) {
  const dlg = $("#dialog"), form = $("#dialog-form");
  const err = h("div", { class: "err" });
  form.replaceChildren(
    h("h2", {}, title), ...fields, err,
    h("div", { class: "buttons" },
      h("button", { type: "button", onclick: () => dlg.close() }, "Cancel"),
      h("button", { type: "submit", class: danger ? "primary danger-fill" : "primary" }, okLabel)));
  form.onsubmit = async (ev) => {
    ev.preventDefault();
    const values = Object.fromEntries(new FormData(form).entries());
    const ok = form.querySelector("button[type=submit]");
    ok.disabled = true;
    try { await submit(values); dlg.close(); } catch (e) { err.textContent = e.message; } finally { ok.disabled = false; }
  };
  dlg.showModal();
  const first = form.querySelector("input,select,textarea");
  if (first) first.focus();
}

// ---- module editor frames (page protocol) ------------------------------------

const frameKey = (project, file, module) => `${project}|${file}|${module}`;
const activeFrame = () => S.frames.get(S.active) || null;
const projectFrames = () => [...S.frames.values()].filter(f => S.project && f.project === S.project.name);
const dirtyFrames = () => projectFrames().filter(f => f.state && f.state.dirty);

function post(frame, msg) {
  if (!frame || !frame.el.contentWindow) return;
  frame.el.contentWindow.postMessage({ arras: PROTOCOL, ...msg }, frame.origin);
}

// Send a command that the module page answers with `reply`
function command(frame, msg, timeout = SAVE_TIMEOUT) {
  return new Promise((resolve, reject) => {
    const id = S.nextId++;
    const timer = setTimeout(() => { S.replies.delete(id); reject(new Error(`${frame.title} did not answer`)); }, timeout);
    S.replies.set(id, { resolve, reject, timer });
    post(frame, { ...msg, id });
  });
}

function settingsMessage() {
  const s = S.settings;
  return { type: "settings", precision: s.precision, dropna: s.dropna, agent: s.agent };
}

// Open the editor of `module` for the active model of the open project (or
// reuse its frame), and make it the active frame unless `activate` is false.
// `frame.loaded` resolves when its page is ready: when an embedded page sends
// `ui`, or when the frame of an editor with its own page has loaded.
async function openFrame(module, { activate = true } = {}) {
  const p = S.project;
  let res;
  try { res = await api("/api/editor/open", { project: p.name, module, parent: location.origin }); }
  catch (err) {
    if (!err.data || !err.data.convert) throw err;
    return convertFrame(p, module, err.data, activate);
  }
  if (!S.project || S.project.name !== p.name) throw new Error(`project ${p.name} is no longer open`);
  const key = frameKey(p.name, res.file, module);
  let frame = S.frames.get(key);
  if (!frame) {
    const url = res.embeds ? res.embed_url : res.url;
    const el = h("iframe", { class: "editor-frame", src: url, title: res.title, allow: "clipboard-write" });
    frame = { key, el, origin: new URL(url).origin, project: p.name, file: res.file, module, title: res.title,
      embeds: res.embeds, ui: null, state: null, results: null, issues: [], height: 0 };
    frame.loaded = new Promise((resolve) => { frame.markLoaded = resolve; });
    if (!res.embeds) el.addEventListener("load", () => frame.markLoaded(true), { once: true });
    el.hidden = !activate;
    S.frames.set(key, frame);
    $("#frames").append(el);
  }
  if (activate) S.active = key;
  return frame;
}

// The default editor edits .glm and .json models only (decision 16.37): for
// an active model of another format (e.g. a PYPOWER .py case), its "frame"
// is a notice with a button that converts the model to models/STEM.glm,
// which becomes the active model
function convertFrame(p, module, info, activate) {
  const { file, target, exists } = info.convert;
  const key = frameKey(p.name, file, module);
  let frame = S.frames.get(key);
  if (!frame) {
    const go = async (btn) => {
      if (!confirm(`Convert models/${file} to models/${target} and make it the active model?\n\n`
        + `Every object that arras.model reads from ${file} is written to ${target}. Data that it does not read from the case `
        + `(for example Arras PyPower's time series, costs, and geodata) is not in ${target}. ${file} is kept unchanged.`
        + (exists ? `\n\nmodels/${target} exists and will be replaced.` : ""))) return;
      if (dirtyFrames().length && !(await saveAll())) return;
      btn.disabled = true;
      progress(`Converting models/${file} to models/${target}`);
      try {
        const r = await api(projectApi("/models/convert"), { file, overwrite: !!exists });
        S.project = r.project;
        progress(`Converted models/${file} to models/${target} (${r.objects} objects)`, { status: "done" });
        await reloadEditors();
      } catch (err) {
        btn.disabled = false;
        progress(`Conversion failed: ${err.message}`, { status: "error" });
        toast(err.message, true);
      }
    };
    const btn = h("button", { class: "primary", onclick: () => go(btn) }, `Convert to ${target}`);
    const el = h("div", { class: "editor-frame convert-frame" },
      h("h2", {}, info.title),
      h("p", {}, `${info.error}. Objects of module ${module} need a .glm or .json model.`),
      h("p", {}, btn),
      h("p", { class: "muted" }, `The conversion writes models/${target} with every object that arras.model reads from models/${file} `
        + `and makes it the project's active model; ${file} is kept. Data that arras.model does not read from the case `
        + `(for example Arras PyPower's time series, costs, and geodata) is not in ${target}.`
        + (exists ? ` models/${target} exists and is replaced.` : "")));
    frame = { key, el, origin: null, project: p.name, file, module, title: info.title, embeds: false, ui: null,
      state: null, results: null, issues: [], height: 0, ready: true, notice: true };
    frame.loaded = Promise.resolve(true);
    el.hidden = !activate;
    S.frames.set(key, frame);
    $("#frames").append(el);
  }
  if (activate) S.active = key;
  return frame;
}

// Wait until `frame` is ready; false when it is not within READY_TIMEOUT
function frameLoaded(frame) {
  return Promise.race([frame.loaded, new Promise((resolve) => setTimeout(() => resolve(false), READY_TIMEOUT))]);
}

function closeFrames(projectName) {
  for (const [key, f] of [...S.frames]) {
    if (projectName && f.project !== projectName) continue;
    f.el.remove();
    S.frames.delete(key);
  }
  if (!S.frames.has(S.active)) S.active = null;
}

// Messages from the module pages: only from a frame we opened, at its origin
window.addEventListener("message", (ev) => {
  const frame = [...S.frames.values()].find(f => f.el.contentWindow === ev.source);
  const m = ev.data;
  if (!frame || ev.origin !== frame.origin || !m || m.arras !== PROTOCOL) return;
  const isActive = frame.key === S.active;
  switch (m.type) {
    case "ui": {
      const wasBusy = !!(frame.ui && frame.ui.solvers.some(s => s.busy));
      frame.ui = { tabs: m.tabs || [], solvers: m.solvers || [], units: m.units || [], settings: !!m.settings,
        agent: !!m.agent, agents: m.agents || null };
      const busy = frame.ui.solvers.find(s => s.busy);
      if (busy && !wasBusy && !frame.solving) solveStarted(frame, busy.title);
      else if (!busy && wasBusy) solveFinished(frame, false);
      if (!frame.ready) {
        frame.ready = true;
        frame.markLoaded(true);
        post(frame, settingsMessage());
        if (isActive) { render(); showTab(S.tab); return; }
      }
      break;
    }
    case "state": frame.state = m; break;
    case "results":
      frame.results = m.results || null;
      if (frame.solving || frame.solved) {
        solveFinished(frame, !!(frame.results && frame.results.status === "fail"));
        frame.solved = null;
      }
      break;
    case "issues": frame.issues = m.issues || []; break;
    case "height": frame.height = Math.max(0, Math.round(m.height || 0)); break;
    case "tab": if (isActive && m.page) { S.tab = m.page; } break;
    case "reply": {
      const r = S.replies.get(m.id);
      if (r) { clearTimeout(r.timer); S.replies.delete(m.id); m.ok ? r.resolve(m) : r.reject(Object.assign(new Error(m.error || "failed"), { reply: m })); }
      return;
    }
    default: return;
  }
  renderChrome();
  if (isActive && ["results", "issues"].includes(S.tab) && ["results", "issues"].includes(m.type)) renderPage();
  if (isActive && S.tab === "settings" && ["ui", "height"].includes(m.type)) layoutFrames();
  if (isActive && m.type === "tab") showTab(S.tab, { silent: true });
});

// ---- data ------------------------------------------------------------------

async function loadMeta() {
  S.meta = await api("/api/meta");
  $("#version").textContent = `v${S.meta.version}`;
  rememberRoot(S.meta.root);
}

async function loadProjects() {
  S.projects = (await api("/api/projects")).projects;
}

// Show project `name` in the address bar without adding a history entry: a
// tab whose history has one entry can be closed by the page (Exit)
function setHash(name) { history.replaceState(null, "", name ? `#${enc(name)}` : location.pathname); }

// Open project `name` ("" for none), after its unsaved edits are dealt with
function go(name) { return openProject(name); }

async function openProject(name) {
  if (S.project && S.project.name !== name) {
    if (!(await leaveProject())) { setHash(S.project.name); return; }
  }
  setHash(name);
  clearTimeout(qstsTimer); S.qsts = null;
  if (!name) { S.loading++; S.project = null; S.tab = "project"; render(); return; }
  progress(`Loading project ${name}`);
  try {
    S.project = await api(`/api/projects/${enc(name)}`);
  } catch (err) {
    S.project = null;
    progress(`Project ${name} not loaded: ${err.message}`, { status: "error" });
    toast(err.message, true);
    render();
    return;
  }
  store(PROJECT_KEY, name);
  S.info = {}; S.infoError = {}; S.globalsEdit = {}; S.globalsTab = null; S.globalsFilter = ""; S.globalsSort = 0;
  render();
  qstsPoll();  // a run of the project may be running (the page was reloaded)
  await loadModules();
}

// Load the modules of the open project so that they are available at once:
// install the distribution of each module that its active model uses (or its
// record lists) when none is installed and installs are on (POST
// .../modules/import), then open the editor of the active module and of every
// other module whose editor edits the active model, each in its own frame, so
// that choosing one of them in the module dropdown shows it at once. Each step
// and the final status (done, or the problems) show in the top bar.
async function loadModules() {
  const load = ++S.loading;
  let p = S.project;
  if (!p) return;
  const name = p.name;
  const stale = () => load !== S.loading || !S.project || S.project.name !== name;
  const problems = [];
  const toOpen = () => {
    const model = (p.folders.models || []).find(f => f.name === p.model);
    const edits = new Set(model ? model.editors : []);
    return p.modules.filter(m => m.editor && (m.name === p.module || (m.used && edits.has(m.name))))
      .sort((a, b) => (b.name === p.module) - (a.name === p.module));  // the active module first
  };
  // 1. modules without an installed distribution
  const missing = p.modules.filter(m => !m.installed);
  const imports = S.meta.installs ? missing : [];
  if (!S.meta.installs) problems.push(...missing.map(m => `module ${m.name} is not installed (module installs are off)`));
  let step = 0, total = imports.length + toOpen().length;
  for (const m of imports) {
    progress(`Loading ${name}: installing module ${m.name}`, { step: ++step, total });
    try { S.project = p = await api(projectApi("/modules/import"), { module: m.name }); }
    catch (err) { problems.push(`module ${m.name}: ${err.message}`); }
    if (stale()) return;
  }
  if (imports.length) {
    S.meta = await api("/api/meta").catch(() => S.meta);  // newly installed editors
    if (stale()) return;
    render();
  }
  // 2. the module editors of the active model, the active module's first
  const opens = toOpen();
  total = step + opens.length;
  const activeRow = p.modules.find(m => m.name === p.module);
  if (!activeRow || !activeRow.editor) {
    S.active = null;
    if (S.tab !== "project" && !STANDARD_TABS.some(([id]) => id === S.tab)) S.tab = "project";
    render();
  }
  let opened = 0;
  for (const m of opens) {
    const active = m.name === p.module;
    progress(`Loading ${name}: starting ${m.title} (module ${m.name})`, { step: ++step, total });
    try {
      const frame = await openFrame(m.name, { activate: active });
      if (stale()) return;
      render();
      if (await frameLoaded(frame)) opened++;
      else problems.push(`${m.title} did not finish loading`);
    } catch (err) {
      if (active) S.active = null;
      problems.push(`${m.title}: ${err.message}`);
    }
    if (stale()) return;
  }
  render();
  if (problems.length) {
    progress(`Loaded ${name} with ${problems.length} problem${problems.length > 1 ? "s" : ""}: ${problems.join("; ")}`, { status: "error" });
    toast(problems.join("; "), true);
  } else {
    progress(`Loaded ${name}${opened ? `, ${opened} module editor${opened > 1 ? "s" : ""}` : ""}: done`, { status: "done" });
  }
}

function setProject(data) {
  S.project = data;
  render();
  loadProjects().then(render).catch(() => {});
}

async function reloadProject() {
  if (S.project) setProject(await api(projectApi()));
}

// Before leaving the open project: save, discard, or stay when editors have unsaved edits
function leaveProject() {
  const dirty = dirtyFrames();
  const done = async () => {
    const name = S.project.name;
    closeFrames(name);
    await api("/api/editor/stop", { project: name }).catch(() => {});
  };
  if (!dirty.length) return done().then(() => true);
  return new Promise((resolve) => {
    const dlg = $("#dialog"), form = $("#dialog-form");
    const finish = (value) => { dlg.close(); resolve(value); };
    form.replaceChildren(h("h2", {}, "Unsaved changes"),
      h("p", {}, `${dirty.map(f => `${f.title} (${f.file})`).join(", ")} ${dirty.length > 1 ? "have" : "has"} unsaved changes.`),
      h("div", { class: "buttons" },
        h("button", { type: "button", onclick: () => finish(false) }, "Stay"),
        h("button", { type: "button", class: "danger", onclick: async () => { await done(); finish(true); } }, "Discard"),
        h("button", { type: "button", class: "primary", onclick: async () => {
          if (await saveAll()) { await done(); finish(true); }
        } }, "Save")));
    form.onsubmit = (e) => e.preventDefault();
    dlg.showModal();
  });
}

// Make `module` the active module: open its editor on the active model
async function activateModule(module, { quiet = false } = {}) {
  const p = S.project;
  if (!p) return;
  if (!quiet && module !== p.module) {
    S.project = await api(projectApi("/active"), { module });
  }
  const row = p.modules.find(m => m.name === module);
  if (!module || !row || !row.editor) {
    S.active = null;
    if (S.tab !== "project" && !STANDARD_TABS.some(([id]) => id === S.tab)) S.tab = "project";
    render();
    return;
  }
  const fresh = ![...S.frames.values()].some(f => f.project === p.name && f.module === module);
  if (fresh) progress(`Starting ${row.title} (module ${module})`);
  try {
    const frame = await openFrame(module);
    render();
    if (fresh) {
      const ok = await frameLoaded(frame);
      if (frame.notice) progress(`${row.title}: the active model must be converted to GLM`, { status: "error" });
      else progress(ok ? `${row.title} loaded: done` : `${row.title} did not finish loading`, { status: ok ? "done" : "error" });
    }
  } catch (err) {
    S.active = null;
    if (fresh) progress(`${row.title} not loaded: ${err.message}`, { status: "error" });
    toast(err.message, true);
  }
  render();
}

// Restart the module editors of the open project (after its files changed under them)
async function reloadEditors() {
  closeFrames(S.project.name);
  await reloadProject();
  await loadModules();
}

// ---- project actions (Project tab, UIDESIGN.md item 2) ------------------------

function newProject() {
  dialog("New project", [
    h("label", {}, "Name (letters, digits, _ . -)", h("input", { name: "name", required: true, pattern: "[A-Za-z0-9][A-Za-z0-9_.\\-]{0,63}", autocomplete: "off" })),
    h("label", {}, "Description", h("input", { name: "description", autocomplete: "off" })),
  ], "Create", async (v) => {
    const data = await api("/api/projects/new", v);
    await loadProjects();
    await go(data.name);
  });
}

// Download a project from a URL (decision 16.27): an archive, a GitHub
// repository or folder, or one .glm or .json model
function downloadProject() {
  if (S.meta && S.meta.urls === false) return toast("URL access is turned off (ARRAS_URL_ACCESS)", true);
  dialog("Download a project", [
    h("p", { class: "muted" }, "Creates a project from a zip or tar archive, a GitHub repository or one of its folders (github.com/OWNER/REPO/tree/BRANCH/FOLDER), or a single .glm or .json model."),
    h("label", {}, "URL", h("input", { name: "url", type: "url", required: true, placeholder: "https://", autocomplete: "off" })),
    h("label", {}, "Project name (optional: made from the URL)", h("input", { name: "name", pattern: "[A-Za-z0-9][A-Za-z0-9_.\\-]{0,63}", autocomplete: "off" })),
  ], "Download", async (v) => {
    progress(`Downloading ${v.url}…`);
    let data;
    try { data = await api("/api/projects/download", v); }
    catch (err) { progress(`Download failed: ${err.message}`, { status: "error" }); throw err; }
    progress(`Downloaded project ${data.name}`, { status: "done" });
    await loadProjects();
    await go(data.name);
  });
}

// Every open module editor of the project saves its model; true when all saved
async function saveAll() {
  const frames = projectFrames().filter(f => f.ready && f.embeds);
  const other = projectFrames().filter(f => !f.embeds);
  let ok = true;
  for (const f of frames) {
    try {
      let r;
      try { r = await command(f, { type: "save" }); }
      catch (err) {  // the editor wants the save confirmed (e.g. over a GLM file with macros)
        if (!err.reply || !err.reply.confirm) throw err;
        if (!confirm(`${f.title} (${f.file}): ${err.message}.\n\nSave anyway?`)) { ok = false; continue; }
        r = await command(f, { type: "save", retry: err.reply.retry || { force: true } });
      }
      toast(r.notes && r.notes.length ? `Saved ${f.file}: ${r.notes.join("; ")}` : `Saved ${f.file} (${f.title})`, !!(r.notes && r.notes.length));
    } catch (err) {
      ok = false;
      toast(`${f.title}: ${err.message}`, true);
    }
  }
  if (other.length) toast(`${other.map(f => f.title).join(", ")}: save in the editor's own page`);
  else if (!frames.length) toast("Nothing to save: every file is saved when it changes");
  await reloadProject().catch(() => {});
  return ok;
}

function saveProjectAs() {
  const p = S.project;
  dialog(`Save project ${p.name} as`, [
    h("p", { class: "muted" }, "The open module editors save their models, then the project folder and every file in it are copied to a new project, which opens."),
    h("label", {}, "New project name", h("input", { name: "new", required: true, value: `${p.name}-copy`, pattern: "[A-Za-z0-9][A-Za-z0-9_.\\-]{0,63}", autocomplete: "off" })),
  ], "Save as", async (v) => {
    if (!(await saveAll())) throw new Error("a module editor could not save its model");
    const copy = await api(projectApi("/copy"), { new: v.new });
    await loadProjects();
    await go(copy.name);
  });
}

// Download a zip archive of the open project (decision 16.33); unsaved
// module editors save first
async function archiveProject() {
  const p = S.project;
  if (dirtyFrames().length && !(await saveAll())) return toast("Not archived: a module editor could not save its model", true);
  const link = h("a", { href: projectApi("/archive"), download: `${p.name}.zip`, hidden: true });
  document.body.append(link);
  link.click();
  link.remove();
  toast(`Downloading ${p.name}.zip`);
}

// Create a project from an uploaded zip archive and open it (decision 16.33)
function openArchive() {
  closeMenus();
  const name = h("input", { name: "name", pattern: "[A-Za-z0-9][A-Za-z0-9_.\\-]{0,63}", autocomplete: "off" });
  dialog("Open an archive", [
    h("p", { class: "muted" }, "Extracts a zip archive of a project (such as one that Archive downloaded) into a new project in the projects folder, and opens it."),
    h("label", {}, "Archive (.zip)", h("input", { name: "file", type: "file", accept: ".zip,application/zip", required: true,
      onchange: (e) => { const f = e.target.files[0]; if (f && !name.value) name.placeholder = f.name.replace(/\.zip$/i, ""); } })),
    h("label", {}, "Project name (optional: made from the file name)", name),
  ], "Open", async (v) => {
    const form = new FormData();
    form.append("file", v.file, v.file.name);
    if (v.name) form.append("name", v.name);
    progress(`Extracting ${v.file.name}…`);
    let data;
    try { data = await api("/api/projects/upload", undefined, form); }
    catch (err) { progress(`${v.file.name} not opened: ${err.message}`, { status: "error" }); throw err; }
    progress(`Created project ${data.name} from ${v.file.name}`, { status: "done" });
    await loadProjects();
    await go(data.name);
  });
}

function deleteProject() {
  const name = S.project.name;
  dialog(`Delete project ${name}?`, [
    h("p", {}, "This permanently deletes the project folder and every file in it:"),
    h("p", {}, h("code", {}, S.project.path)),
    h("label", {}, `Type ${name} to confirm`, h("input", { name: "confirm", required: true, autocomplete: "off" })),
  ], "Delete project", async (v) => {
    await api(projectApi("/delete"), v);
    closeFrames(name);
    S.project = null;
    toast(`Deleted ${name}`);
    await loadProjects();
    setHash("");
    render();
  }, true);
}

async function renameProject(value) {
  const p = S.project, name = value.trim();
  if (!p || !name || name === p.name) { renderChrome(); return; }
  if (dirtyFrames().length && !(await saveAll())) { renderChrome(); return; }
  try {
    const data = await api(projectApi("/rename-project"), { new: name });
    closeFrames(p.name);
    S.project = data;
    store(PROJECT_KEY, data.name);
    setHash(data.name);
    await loadProjects();
    toast(`Renamed ${p.name} to ${data.name}`);
    await loadModules();
  } catch (err) {
    toast(err.message, true);
    renderChrome();
  }
}

async function saveDescription(value) {
  if (value === (S.project.description || "")) return;
  await guarded(async () => setProject(await api(projectApi("/update"), { description: value })));
}

async function upload(files) {
  if (!files || !files.length) return;
  const exists = new Set(S.project.folders[S.folder].map((f) => f.name));
  const clash = [...files].filter((f) => exists.has(f.name)).map((f) => f.name);
  const send = async (overwrite) => {
    const form = new FormData();
    form.append("folder", S.folder);
    if (overwrite) form.append("overwrite", "1");
    for (const f of files) form.append("file", f, f.name);
    setProject(await api(projectApi("/upload"), undefined, form));
    toast(`Uploaded ${files.length} file${files.length > 1 ? "s" : ""} to ${S.folder}/`);
  };
  if (clash.length) {
    dialog("Replace existing files?", [h("p", {}, `${clash.join(", ")} already exist${clash.length > 1 ? "" : "s"} in ${S.folder}/.`)],
      "Replace", () => send(true), true);
  } else {
    await guarded(() => send(false));
  }
}

// Download a file from a URL into the open folder (decision 16.28)
function importUrl() {
  if (S.meta && S.meta.urls === false) return toast("URL access is turned off (ARRAS_URL_ACCESS)", true);
  const folder = S.folder;
  dialog(`Import a file from a URL into ${folder}/`, [
    h("label", {}, "URL", h("input", { name: "url", type: "url", required: true, placeholder: "https://", autocomplete: "off" })),
    h("label", {}, "File name (optional: the URL's file name)", h("input", { name: "file", pattern: "[A-Za-z0-9][A-Za-z0-9_.\\-]{0,63}", autocomplete: "off" })),
    h("label", { class: "check" }, h("input", { name: "overwrite", type: "checkbox", value: "1" }), " Replace a file with the same name"),
  ], "Import", async (v) => {
    toast(`Downloading ${v.url}…`);
    setProject(await api(projectApi("/import"), { folder, url: v.url, file: v.file || "", overwrite: !!v.overwrite }));
    toast(`Imported ${v.file || v.url.split(/[?#]/)[0].split("/").pop()} into ${folder}/`);
  });
}

function newModel() {
  const editors = ((S.meta && S.meta.editors) || []).filter((e) => (e.new_formats || []).length);
  const starts = [h("option", { value: "|glm" }, "Empty GLM model")];
  for (const e of editors) {
    starts.push(h("optgroup", { label: e.title },
      e.new_formats.map((f) => h("option", { value: `${e.module}|${f}|` }, `Empty .${f} model`)),
      (e.templates || []).map((t) => h("option", { value: `${e.module}|${e.new_formats[0]}|${t}` }, `${t} (.${e.new_formats[0]})`))));
  }
  dialog("New model", [
    h("label", {}, "File name (without extension)", h("input", { name: "base", required: true, pattern: "[A-Za-z0-9][A-Za-z0-9_.\\-]{0,58}", autocomplete: "off" })),
    h("label", {}, "Start from", h("select", { name: "start" }, starts)),
  ], "Create", async (v) => {
    const [module, fmt, template] = v.start.split("|");
    const file = `${v.base}.${fmt}`;
    const data = await api(projectApi("/models/new"), { file, editor: module, template: template || "" });
    closeFrames(S.project.name);  // the active model changed
    setProject(module && module !== data.module ? await api(projectApi("/active"), { module }) : data);
    await loadModules();
  });
}

async function setActiveModel(file) {
  if (file === S.project.model) return;
  if (dirtyFrames().length && !(await leaveProjectFrames())) return;
  closeFrames(S.project.name);
  setProject(await api(projectApi("/active"), { model: file }));
  await loadModules();
}

// Save or discard the open editors' edits before they stop; false to cancel
async function leaveProjectFrames() {
  const name = S.project.name;
  const left = await leaveProject();
  if (left) await api("/api/editor/stop", { project: name }).catch(() => {});
  return left;
}

function openText(folder, file) {
  const q = new URLSearchParams({ project: S.project.name, folder, file });
  window.open(`/text/?${q}`, "_blank");
}

function renameFile(file) {
  dialog(`Rename ${file}`, [
    h("label", {}, "New name", h("input", { name: "new", required: true, value: file, autocomplete: "off" })),
  ], "Rename", async (v) => {
    if (S.folder === "models") closeFrames(S.project.name);
    setProject(await api(projectApi("/rename"), { folder: S.folder, file, new: v.new }));
    if (S.folder === "models") await loadModules();
  });
}

function removeFile(file) {
  dialog(`Delete ${file}?`, [h("p", {}, `This permanently deletes ${S.folder}/${file}.`)], "Delete", async () => {
    if (S.folder === "models") closeFrames(S.project.name);
    setProject(await api(projectApi("/remove"), { folder: S.folder, file }));
    if (S.folder === "models") await loadModules();
  }, true);
}

// ---- modules (UIDESIGN.md items 3 and 4) -------------------------------------

function installModuleDialog() {
  if (!S.project) return toast("Open a project first", true);
  dialog("Install a module in the project", [
    h("p", { class: "muted" }, S.meta.installs
      ? "Adds the module to the project. When no installed distribution provides it, arras-NAME is installed from github.com/arras-energy with pip, as arras does when a model loads the module."
      : "Adds the module to the project. Module installs are turned off, so the module must already be installed."),
    h("label", {}, "Module name (e.g. pypower)", h("input", { name: "module", required: true, pattern: "[A-Za-z_][A-Za-z0-9_]*", autocomplete: "off" })),
    S.meta.installs && S.meta.urls !== false ? h("label", {}, "Install from URL (optional: a git repository, github.com/OWNER/REPO/tree/BRANCH, an archive, or a wheel)",
      h("input", { name: "url", placeholder: "https://", autocomplete: "off" })) : null,
  ], "Install", async (v) => {
    toast(`Installing module ${v.module}${v.url ? ` from ${v.url}` : ""}…`);
    const data = await api(projectApi("/modules/add"), { module: v.module, url: v.url || "" });
    S.meta = await api("/api/meta");
    setProject(data);
    toast(`Module ${v.module} added to ${data.name}`);
    await activateModule(v.module, { quiet: true });
  });
}

async function removeModule(module) {
  const p = S.project;
  const go = async (confirm) => {
    if (dirtyFrames().length && !(await saveAll())) throw new Error("a module editor could not save its model");
    const res = await api(projectApi("/modules/remove"), { module, confirm });
    if (res.confirm) return res;
    closeFrames(p.name);
    setProject(res);
    toast(`Removed module ${module} from ${p.name}`);
    await loadModules();
    return null;
  };
  try {
    const res = await go(false);
    if (!res) return;
    const total = Object.values(res.objects).reduce((n, x) => n + x.length, 0);
    dialog(`Remove module ${module}?`, [
      h("p", {}, `${total} object${total === 1 ? "" : "s"} need module ${module}: ${total === 1 ? "it" : "they"} and the objects that depend on ${total === 1 ? "it" : "them"} will be deleted from the models.`),
      h("div", { class: "object-list" }, Object.entries(res.objects).map(([file, names]) =>
        h("div", {}, h("strong", {}, `models/${file}`), ` (${names.length}): `, h("code", {}, names.slice(0, 50).join(", ") + (names.length > 50 ? `, … ${names.length - 50} more` : ""))))),
      h("p", { class: "muted" }, "The model files are rewritten by arras.model (comments and macros are not kept), and the module editors restart."),
    ], "Delete objects and remove", () => go(true), true);
  } catch (err) {
    toast(err.message, true);
  }
}

// ---- projects folder (top bar dropdown) ---------------------------------------

function rememberRoot(root) {
  const roots = [root, ...(recall(ROOTS_KEY, []) || []).filter(x => x !== root)].slice(0, 8);
  store(ROOTS_KEY, roots);
}

async function setRoot(root) {
  if (S.project && !(await leaveProject())) return;
  const res = await api("/api/root", { root });
  closeFrames();
  S.project = null;
  await loadMeta();
  await loadProjects();
  S.browse = null;
  closeMenus();
  setHash("");
  toast(`Projects folder ${res.root}`);
  render();
}

async function browse(path) {
  S.browse = await api("/api/folders", path ? { path } : {});
  renderRootMenu();
}

function renderRootMenu() {
  const menu = $("#root-menu");
  const root = S.meta ? S.meta.root : "";
  const roots = (recall(ROOTS_KEY, []) || []).filter(x => x !== root);
  const kids = [h("div", { class: "sep" }, "Projects folder"), h("div", { class: "current", title: root }, root)];
  if (roots.length) {
    kids.push(h("div", { class: "sep" }, "Recent"));
    for (const r of roots) kids.push(h("button", { title: r, onclick: () => guarded(() => setRoot(r)) }, r));
  }
  const b = S.browse;
  kids.push(h("div", { class: "sep" }, "Choose a folder"));
  if (!b) {
    kids.push(h("button", { onclick: (e) => { e.stopPropagation(); guarded(() => browse(root)); } }, "Browse…"));
  } else {
    kids.push(h("div", { class: "browse-path", title: b.path }, b.path),
      h("div", { class: "browse-list" },
        b.parent ? h("button", { onclick: (e) => { e.stopPropagation(); guarded(() => browse(b.parent)); } }, "↑ ..") : null,
        b.folders.map(f => h("button", { onclick: (e) => { e.stopPropagation(); guarded(() => browse(`${b.path}/${f}`)); } }, `📁 ${f}`)),
        b.folders.length ? null : h("div", { class: "note" }, "No subfolders")),
      h("div", { class: "browse-foot" },
        h("span", { class: "note" }, `${b.projects} project${b.projects === 1 ? "" : "s"} here`),
        h("button", { class: "primary small", onclick: () => guarded(() => setRoot(b.path)) }, "Use this folder")));
  }
  menu.replaceChildren(...kids);
}

// ---- top bar -------------------------------------------------------------------

function closeMenus() { $$(".dropdown.open").forEach(d => d.classList.remove("open")); }

function renderChrome() {
  const p = S.project, f = activeFrame();
  const name = $("#project-name");
  name.disabled = !p;
  if (document.activeElement !== name) name.value = p ? p.name : "";
  name.style.width = `${Math.max(4, Math.min(40, (name.value || name.placeholder).length)) + 1.5}ch`;  // the red unsaved dot sits right after the name
  $("#dirty").hidden = !dirtyFrames().length;
  const root = S.meta ? S.meta.root : "";
  $("#root-btn .path-text").textContent = "‎" + root + "‎";
  $("#root-btn").title = `Projects folder: ${root}\nClick to choose another`;
  const st = f && f.state;
  $("#undo-btn").disabled = !(st && st.can_undo);
  $("#redo-btn").disabled = !(st && st.can_redo);
  // module dropdown: the project's modules, then Install module… (item 3)
  const mb = $("#module-btn");
  mb.disabled = !p;
  const active = p && p.modules.find(m => m.name === p.module);
  $("#module-btn .module-text").textContent = active ? (active.title ? `${active.name} · ${active.title}` : active.name) : "No module";
  $("#module-menu").replaceChildren(...(p ? p.modules.map(m => h("button", {
      role: "menuitemradio", "aria-checked": String(m.name === p.module), class: m.name === p.module ? "checked" : null,
      title: !m.installed ? `module ${m.name}: no installed distribution provides it` : m.editor ? `${m.title} edits the active model` : (m.hint || `module ${m.name} has no editor`),
      onclick: () => { closeMenus(); guarded(() => activateModule(m.name)); } },
      h("span", { class: "mname" }, m.name), h("span", { class: "mtitle" }, !m.installed ? "not installed" : m.editor ? m.title : "no editor"))) : []),
    p && p.modules.length ? h("div", { class: "sep-line" }) : null,
    h("button", { class: "install", onclick: () => { closeMenus(); installModuleDialog(); } }, "Install module…"));
  renderSolvers(f);
  // tabs (items 4 and 5)
  const tabs = [h("button", { "data-tab": "project", title: "Project files, modules, New, Open, Save, Save as" }, "Project")];
  if (f) {
    if (f.ui) for (const t of f.ui.tabs) tabs.push(h("button", { "data-tab": t.id, title: t.tooltip || null }, t.title, t.count ? h("span", { class: "count" }, t.count) : null));
    else if (!f.embeds || f.ready === undefined) tabs.push(h("button", { "data-tab": "editor", title: `${f.title} (its own page)` }, f.title));
  }
  for (const [id, title, tip] of STANDARD_TABS) {
    let mark = null;
    const qrun = S.qsts && p && S.qsts.project === p.name ? S.qsts.run : null;
    if (id === "results" && f && f.results) mark = h("span", { class: "status-dot " + (f.results.status || "") });
    else if (id === "results" && qrun) mark = h("span", { class: "status-dot " + ({ done: "ok", fail: "fail", stopped: "warn" }[qrun.status] || "") });
    const issues = id === "issues" ? [...(f ? f.issues : []), ...qstsIssues()] : [];
    if (issues.length) {
      const errs = issues.filter(i => i.level === "error").length;
      mark = h("span", { class: "count issues " + (errs ? "has-err" : "has-warn"), title: `${errs} error(s), ${issues.length - errs} warning(s)` }, issues.length);
    }
    tabs.push(h("button", { "data-tab": id, title: tip }, title, mark));
  }
  $("#tabs").replaceChildren(...tabs);
  $$("#tabs > button").forEach(b => b.classList.toggle("active", b.dataset.tab === S.tab));
  document.title = p ? `${dirtyFrames().length ? "• " : ""}${p.name} · Arras Energy` : "Arras Energy";
}

// The Run ▾ dropdown (item 6, decision 16.35): one nested menu for every
// solver. The solvers the active module exports come first, each a submenu
// named for the solver without its leading "Run " (Arras PyPower's Run PF ▾
// and Run OPF ▾ are PF ▸ and OPF ▸), or an item when it has no items; then
// the QSTS ▸ submenu with Timeseries and Realtime, which run the project's
// active model (qstsStart()), and Stop while a QSTS run is running.
const solverLabel = (s) => s.title.replace(/^Run\s+/i, "") || s.title;

// A submenu of Run ▾: its label, ● while busy (else ▸), and its items, which
// open to the right on hover or on a click of the label
function runSubmenu(id, label, items, { off = false, busy = false, tooltip = null } = {}) {
  return h("div", { class: "submenu" + (off ? " disabled" : ""), title: tooltip },
    h("button", { role: "menuitem", "aria-haspopup": "menu", disabled: off,
      onclick: (e) => { e.stopPropagation(); const d = document.getElementById(id); const open = d.classList.contains("open");
        $$(".dropdown.sub.open").forEach(x => x.classList.remove("open")); if (!open) d.classList.add("open"); } },
      label, h("span", { class: "desc" + (busy ? " busy" : "") }, busy ? "●" : "▸")),
    h("div", { id, class: "dropdown sub", role: "menu", "aria-label": label }, items));
}

// What Run ▾ shows, so that the top bar's frequent renders (a QSTS run's
// state every second) rebuild it only when it changes and leave it open
let solversShown = null;

function renderSolvers(f) {
  const box = $("#solvers");
  if (!S.project) { box.replaceChildren(); solversShown = null; return; }
  const solvers = (f && f.ui && f.ui.solvers) || [];
  const run = S.qsts && S.qsts.project === S.project.name ? S.qsts.run : null;
  const qstsBusy = !!(run && run.status === "running");
  const busy = qstsBusy || solvers.some(s => s.busy);
  const shown = JSON.stringify([S.project.name, f ? f.key : null, solvers, qstsBusy, qstsBusy ? run.mode : null]);
  if (shown === solversShown && box.firstChild) return;
  solversShown = shown;
  const open = $$("#solvers .dropdown.open").map(d => d.id);  // kept open across a rebuild
  const entries = solvers.map(s => {
    const label = solverLabel(s), off = !!s.disabled || !!s.busy;
    if (!s.items) {
      return h("button", { role: "menuitem", disabled: off, title: s.tooltip || null,
        onclick: () => { closeMenus(); solveStarted(f, s.title); post(f, { type: "solve", solver: s.id, item: null }); } },
        label, s.busy ? h("span", { class: "desc busy" }, "●") : null);
    }
    const id = `solver-menu-${s.id}`;
    let group = null;
    const items = [];
    for (const it of s.items) {
      if (it.group && it.group !== group) { group = it.group; items.push(h("div", { class: "sep" }, group)); }
      items.push(h("button", { role: "menuitem", disabled: !!it.disabled, title: it.tooltip || null,
        onclick: () => { closeMenus(); solveStarted(f, `${s.title} · ${it.title}`); post(f, { type: "solve", solver: s.id, item: it.id }); } }, it.title));
    }
    return runSubmenu(id, label, items, { off, busy: !!s.busy, tooltip: s.tooltip || null });
  });
  const qstsItems = [h("button", { role: "menuitem", disabled: qstsBusy, title: QSTS_TIPS.timeseries,
      onclick: () => { closeMenus(); guarded(() => qstsStart("timeseries")); } }, "Timeseries"),
    h("button", { role: "menuitem", disabled: qstsBusy, title: QSTS_TIPS.realtime,
      onclick: () => { closeMenus(); guarded(() => qstsStart("realtime")); } }, "Realtime")];
  if (qstsBusy) qstsItems.push(h("button", { role: "menuitem", class: "stop", title: `Stop the ${run.mode} run at its next time step`,
    onclick: () => { closeMenus(); guarded(qstsStop); } }, "Stop", h("span", { class: "desc" }, run.mode)));
  box.replaceChildren(h("div", { class: "menu" },
    h("button", { id: "run-btn", class: "primary" + (busy ? " solving" : ""), "data-menu": "run-menu",
      title: "Run a solver of the active module, or a time series of the active model" },
      "Run ", h("span", { class: "caret" }, busy ? "●" : "▾")),
    h("div", { id: "run-menu", class: "dropdown run", role: "menu", "aria-label": "Run" },
      entries, runSubmenu("solver-menu-qsts", "QSTS", qstsItems,
        { busy: qstsBusy, tooltip: "Quasi-steady time series of the project's active model" }))));
  for (const id of open) { const d = document.getElementById(id); if (d) d.classList.add("open"); }
}

// ---- QSTS runs (Run ▾ › QSTS, decision 16.35) --------------------------------------
// The page server runs the project's active model in a separate process
// (POST .../qsts); the page polls its state every second while it runs and
// shows it in the top bar, on Results, and on Issues.

const QSTS_TIPS = {
  timeseries: "Run the time series of the active model from starttime to stoptime, from one event to the next (dynamic time steps), as GridLAB-D does",
  realtime: "Run the time series of the active model starting now, with 1-second time steps locked to the wall clock, until stoptime or Stop",
};
const QSTS_POLL = 1000;  // ms between polls while a run runs
let qstsTimer = null;

async function qstsStart(mode) {
  const p = S.project;
  if (!p) return;
  if (dirtyFrames().length) {
    const go = await new Promise(resolve => {
      dialog("Save before running?", [h("p", {}, "A module editor has unsaved changes. The run reads the saved model file: save every model first?")],
        "Save and run", async () => { resolve(true); });
      $("#dialog").addEventListener("close", () => resolve(false), { once: true });
    });
    if (!go) return;
    await saveAll();
  }
  const data = await api(projectApi("/qsts"), { mode });
  S.qsts = { project: p.name, run: data.run };
  qstsShow();
  qstsSchedule();
}

async function qstsStop() {
  if (!S.project) return;
  const data = await api(projectApi("/qsts/stop"), {});
  if (data.run) S.qsts = { project: S.project.name, run: data.run };
  qstsShow();
}

function qstsSchedule() {
  clearTimeout(qstsTimer);
  qstsTimer = setTimeout(qstsPoll, QSTS_POLL);
}

// Read the project's run; keeps polling while it runs
async function qstsPoll() {
  clearTimeout(qstsTimer);
  const p = S.project;
  if (!p) { S.qsts = null; return; }
  let data;
  try { data = await api(projectApi("/qsts")); } catch (_) { qstsSchedule(); return; }
  if (!S.project || S.project.name !== p.name) return;
  const was = S.qsts && S.qsts.project === p.name && S.qsts.run ? S.qsts.run.status : null;
  S.qsts = { project: p.name, run: data.run };
  if (!data.run) { renderChrome(); return; }
  if (data.run.status === "running") { qstsShow(); qstsSchedule(); return; }
  if (was === "running") {  // it just ended
    qstsShow();
    reloadProject().catch(() => {});  // its output file is in runs/
  } else {
    renderChrome();
  }
}

// The run's state in the top bar, and the Results and Issues tabs when shown
function qstsShow() {
  const run = S.qsts && S.qsts.run;
  if (!run) return;
  const what = `QSTS ${run.mode}`;
  if (run.status === "running") {
    const at = run.clock ? `at ${run.clock}` : "initializing";
    const metric = run.mode === "realtime" && run.metric !== null && run.metric !== undefined ? ` (realtime metric ${(+run.metric).toFixed(2)})` : "";
    progress(`${what} ${at}${metric}`, { percent: run.mode === "timeseries" ? run.percent : null });
  } else if (run.status === "done") {
    progress(`${what} done: ${run.steps} time step(s)${run.clock ? `, ended at ${run.clock}` : ""}`, { status: "done" });
  } else if (run.status === "stopped") {
    progress(`${what} stopped${run.clock ? ` at ${run.clock}` : ""} after ${run.steps} time step(s)`, { status: "done" });
  } else {
    progress(`${what} failed: see Issues`, { status: "error" });
  }
  renderChrome();
  if (["results", "issues"].includes(S.tab)) renderPage();
}

// The run's messages as issues: ERROR and WARNING lines of its stderr (the
// "simulation stopped" line of a run that Stop ended is not one)
function qstsIssues() {
  const run = S.qsts && S.project && S.qsts.project === S.project.name ? S.qsts.run : null;
  if (!run) return [];
  return run.stderr.map(line => {
    const m = /^(ERROR|WARNING)\s*\[([^\]]*)\]:\s*(.*)$/.exec(line);
    if (!m || (run.status === "stopped" && /^simulation stopped at /.test(m[3]))) return null;
    return { level: m[1].toLowerCase(), where: `QSTS ${run.mode} · ${m[2]}`, message: m[3] };
  }).filter(Boolean);
}

// The run on the Results tab: its state, the output file, and the output lines
function qstsResults() {
  const run = S.qsts && S.project && S.qsts.project === S.project.name ? S.qsts.run : null;
  if (!run) return null;
  const status = { running: "running", done: "done", stopped: "stopped", fail: "failed" }[run.status] || run.status;
  const cls = { done: "ok", fail: "fail", stopped: "warn" }[run.status] || "";
  const cards = [["Mode", run.mode === "realtime" ? "Realtime" : "Timeseries"], ["Status", status, cls],
    ["Clock", run.clock || "–"], ["Time steps", String(run.steps || 0)]];
  if (run.mode === "timeseries" && run.percent !== null && run.percent !== undefined) cards.push(["Done", `${(+run.percent).toFixed(1)}%`]);
  if (run.mode === "realtime" && run.metric !== null && run.metric !== undefined) cards.push(["Realtime metric", (+run.metric).toFixed(3)]);
  const log = [...run.stderr, ...run.stdout];
  return h("div", { class: "qsts-results" },
    h("h2", { class: "res-title" }, `QSTS ${run.mode}`, h("span", { class: `status ${cls}` }, status),
      run.status === "running" ? h("button", { class: "stop", onclick: () => guarded(qstsStop), title: "Stop the run at its next time step" }, "Stop") : null),
    h("div", { class: "cards" }, cards.map(([k, v, c]) => h("div", { class: "card stat" }, h("div", { class: "k" }, k), h("div", { class: `v ${c || ""}` }, v)))),
    h("p", { class: "hint" }, `Model models/${run.model}`,
      run.runfile ? [" (run as ", h("a", { href: projectApi(`/file/runs/${enc(run.runfile)}`), download: run.runfile }, `runs/${run.runfile}`),
        ", the GLM file the run keeps converted from it)"] : "",
      run.players ? [`; its time series, ${run.players.steps} step(s) from ${run.players.first} to ${run.players.last}, played into ${run.players.objects} object(s) by the players in `,
        h("code", {}, `runs/${run.players.folder}/`)] : "",
      `, started ${when(run.started)}`, run.ended ? `, ended ${when(run.ended)}` : "",
      run.status !== "running" ? [". Output: ", h("a", { href: projectApi(`/file/runs/${enc(run.output)}`), download: run.output }, `runs/${run.output}`)] : ""),
    h("details", { open: run.status === "fail" }, h("summary", {}, `Simulation output (${log.length} line(s))`),
      h("pre", { class: "log" }, log.length ? log.join("\n") : "(no output)")));
}

// ---- tabs and pages --------------------------------------------------------------

function showTab(tab, { silent = false } = {}) {
  S.tab = tab;
  const f = activeFrame();
  if (f && f.embeds && f.ready && !silent) {
    const moduleTab = f.ui && f.ui.tabs.some(t => t.id === tab);
    if (moduleTab) post(f, { type: "show", page: tab });
    else if (tab === "settings" && f.ui.settings) post(f, { type: "show", page: "settings" });
    else if (tab === "agent" && f.ui.agent) post(f, { type: "show", page: "agent" });
  }
  renderChrome();
  renderPage();
  if (tab === "settings") loadInfo();
}

// Which frame shows, and how tall: module tabs and the agent page fill the
// main area; on Settings the module's section sits above the standard ones
function layoutFrames() {
  const f = activeFrame(), box = $("#frames"), page = $("#page");
  for (const x of S.frames.values()) x.el.hidden = !f || x.key !== f.key;
  let mode = "none";
  if (f) {
    const moduleTab = (f.ui && f.ui.tabs.some(t => t.id === S.tab)) || S.tab === "editor";
    if (moduleTab || (S.tab === "agent" && f.ui && f.ui.agent)) mode = "full";
    else if (S.tab === "settings" && f.ui && f.ui.settings) mode = "settings";
  }
  box.className = `frames ${mode}`;
  box.style.height = mode === "settings" ? `${Math.max(f.height, 40)}px` : "";
  page.hidden = mode === "full";
  $("#main").className = mode === "full" ? "fill" : "";
}

function renderPage() {
  layoutFrames();
  const page = $("#page");
  if (page.hidden) return;
  let kids;
  if (S.tab === "results") kids = resultsPage();
  else if (S.tab === "issues") kids = issuesPage();
  else if (S.tab === "agent") kids = agentPage();
  else if (S.tab === "settings") kids = settingsPage();
  else kids = projectPage();
  page.replaceChildren(...[kids].flat().filter(Boolean));
}

function render() {
  if (!S.project) S.active = null;
  const f = activeFrame();
  const known = ["project", ...STANDARD_TABS.map(([id]) => id)];
  if (!known.includes(S.tab) && !(f && ((f.ui && f.ui.tabs.some(t => t.id === S.tab)) || (S.tab === "editor" && !f.ui)))) {
    S.tab = f && f.ui && f.ui.tabs.length ? f.ui.tabs[0].id : "project";
  }
  renderChrome();
  renderPage();
}

// ---- Project tab -----------------------------------------------------------------

function projectActions() {
  const p = S.project;
  const projects = S.projects.filter(x => !p || x.name !== p.name);
  return h("div", { class: "project-actions" },
    h("button", { class: "primary", onclick: newProject, title: "Create a project in the projects folder" }, "New"),
    h("button", { onclick: downloadProject, disabled: S.meta && S.meta.urls === false, title: "Create a project from a URL: an archive, a GitHub repository or folder, or a model" }, "Download…"),
    h("div", { class: "menu" },
      h("button", { "data-menu": "open-menu", title: "Open a project of the projects folder" }, "Open ▾"),
      h("div", { id: "open-menu", class: "dropdown left", role: "menu" },
        projects.length ? projects.map(x => h("a", { href: `#${enc(x.name)}`, class: "item", title: x.error || x.description || x.name, onclick: (e) => { e.preventDefault(); closeMenus(); go(x.name); } },
          x.name, h("span", { class: "desc" }, x.error ? "unreadable record" : (x.description || ""))))
          : h("div", { class: "note" }, "No other project in this folder"),
        h("div", { class: "sep" }, "From a file"),
        h("a", { href: "#", class: "item", title: "Upload a zip archive of a project, extract it into a new project, and open it", onclick: (e) => { e.preventDefault(); openArchive(); } },
          "Archive…", h("span", { class: "desc" }, "open a project from a .zip file")))),
    h("button", { disabled: !p, onclick: () => guarded(saveAll), title: "Every open module editor saves its model (Ctrl+S)" }, "Save"),
    h("button", { disabled: !p, onclick: saveProjectAs, title: "Copy the project and its files to a new project" }, "Save as…"),
    h("button", { disabled: !p, onclick: () => guarded(archiveProject), title: "Download a zip archive of the project and its files" }, "Archive"),
    h("span", { class: "spacer" }),
    p ? h("button", { class: "small danger", onclick: deleteProject }, "Delete project") : null);
}

function welcome() {
  const root = S.meta ? S.meta.root : "";
  const eds = (S.meta && S.meta.editors) || [];
  return h("div", { class: "card welcome" },
    h("h1", {}, "Arras Energy"),
    h("p", {}, "Create and edit Arras Energy GridLAB-D models, and keep the files of each study together in a project."),
    h("ol", {},
      h("li", {}, "Create a project (", h("strong", {}, "New"), ") or open one (", h("strong", {}, "Open"), "). Each project is a folder in ", h("code", {}, root), " with ",
        h("code", {}, "models/"), ", ", h("code", {}, "data/"), ", ", h("code", {}, "runs/"), " and ", h("code", {}, "outputs/"), "."),
      h("li", {}, "Install the modules the project uses (the module dropdown in the top bar, or the module list below), and edit the active model in their editors."),
      h("li", {}, "Run the solvers of the active module from the top bar; see Results and Issues.")),
    h("p", { class: "muted" }, eds.length ? `Module editors installed: ${eds.map((e) => `${e.title} (module ${e.module})`).join(", ")}.`
      : "No module editor is installed."),
    S.projects.length ? h("div", { class: "project-list" }, h("h2", {}, "Projects"), S.projects.map(x =>
      h("a", { href: `#${enc(x.name)}`, title: x.error || x.description || x.name, onclick: (e) => { e.preventDefault(); go(x.name); } }, x.name, h("span", { class: "desc" }, x.error ? "unreadable record" : (x.description || ""))))) : null);
}

function modulesSection() {
  const p = S.project;
  const input = h("input", { placeholder: "module name", pattern: "[A-Za-z_][A-Za-z0-9_]*", "aria-label": "Module to install", size: 16 });
  const add = async () => {
    const module = input.value.trim();
    if (!module) return installModuleDialog();
    await guarded(async () => {
      toast(`Installing module ${module}…`);
      const data = await api(projectApi("/modules/add"), { module });
      S.meta = await api("/api/meta");
      setProject(data);
      await activateModule(module, { quiet: true });
    });
  };
  input.addEventListener("keydown", (e) => { if (e.key === "Enter") add(); });
  const rows = p.modules.map(m => h("tr", { class: m.name === p.module ? "active" : null },
    h("td", { class: "fname" }, m.name, m.name === p.module ? h("span", { class: "mod" }, "active") : null),
    h("td", {}, m.installed ? `${m.distribution}${m.version ? ` ${m.version}` : ""}` : h("span", { class: "err" }, "not installed")),
    h("td", {}, m.editor ? m.title : h("span", { class: "muted", title: m.hint || "" }, m.installed ? "no editor" : "–"),
      !m.editor && m.hint ? h("div", { class: "hint" }, m.hint) : null),
    h("td", {}, [m.used ? "used by the active model" : null, m.added ? "added" : null].filter(Boolean).join(", ")),
    h("td", { class: "actions" },
      m.editor && m.name !== p.module ? h("button", { class: "small", onclick: () => guarded(() => activateModule(m.name)) }, "Make active") : null,
      h("button", { class: "small link danger", onclick: () => removeModule(m.name), title: "Remove the module and the objects that need it from every model of the project" }, "Remove"))));
  return h("div", { class: "card" },
    h("h2", {}, "Modules"),
    p.modules.length ? h("table", { class: "files" },
      h("thead", {}, h("tr", {}, h("th", {}, "Module"), h("th", {}, "Distribution"), h("th", {}, "Editor"), h("th", {}, ""), h("th", {}, ""))),
      h("tbody", {}, rows)) : h("div", { class: "empty-folder" }, "No modules yet: install one to edit the model in its editor."),
    h("div", { class: "folder-bar" }, h("span", { class: "hint" }, S.meta.installs ? "Install a module: a missing distribution (arras-NAME) is installed with pip." : "Add an installed module (module installs are off)."), input,
      h("button", { class: "small primary", onclick: add }, "Install module")));
}

function editItems(f) {
  const p = S.project;
  const items = [];
  if (S.folder === "models") {
    for (const m of f.editors || []) {
      const row = p.modules.find(x => x.name === m);
      if (row) items.push({ label: `Edit in ${row.title}`, run: async () => { await setActiveModel(f.name); await activateModule(m); } });
    }
  }
  if (S.meta.text_formats.includes(f.ext)) items.push({ label: "Edit as text", run: () => openText(S.folder, f.name) });
  return items;
}

function fileRow(f) {
  const p = S.project;
  const href = projectApi(`/file/${S.folder}/${enc(f.name)}`);
  const menu = editItems(f);
  let edit = null;
  if (menu.length === 1) edit = h("button", { class: "small", onclick: menu[0].run, title: menu[0].label }, menu[0].label);
  else if (menu.length > 1) {
    edit = h("select", { class: "edit-menu", title: "Choose an editor", onchange: (e) => { const i = e.target.value; e.target.value = ""; if (i !== "") menu[+i].run(); } },
      h("option", { value: "" }, "Edit…"), menu.map((m, i) => h("option", { value: i }, m.label)));
  }
  const isModel = S.folder === "models";
  const mods = isModel && (f.modules || []).length ?
    h("span", { class: "mods" }, f.modules.map((m) => h("span", { class: `mod${(f.missing || []).includes(m) ? " missing" : ""}`,
      title: (f.missing || []).includes(m) ? `module ${m}: arras-${m} is not installed` : `module ${m}` }, m))) : null;
  return h("tr", { class: isModel && f.name === p.model ? "active" : null },
    isModel ? h("td", { class: "pick" }, h("input", { type: "radio", name: "active-model", checked: f.name === p.model, title: "Active model: the module editors edit it",
      onchange: () => guarded(() => setActiveModel(f.name)) })) : null,
    h("td", { class: "fname" }, f.name, mods),
    h("td", { class: "num" }, size(f.size)),
    h("td", {}, when(f.modified)),
    h("td", { class: "actions" }, edit,
      // download: no page navigation, so the browser does not ask to leave
      h("a", { href: `${href}?download=1`, download: f.name }, h("button", { class: "link small", title: "Download" }, "Download")),
      h("button", { class: "link small", onclick: () => renameFile(f.name) }, "Rename"),
      h("button", { class: "link small danger", onclick: () => removeFile(f.name) }, "Delete")));
}

function filesSection() {
  const p = S.project;
  const folders = S.meta.folders;
  const files = p.folders[S.folder] || [];
  const input = h("input", { type: "file", multiple: true, hidden: true, onchange: (e) => upload(e.target.files) });
  const isModel = S.folder === "models";
  const box = h("div", { class: "folder" },
    h("div", { class: "folder-bar" },
      h("span", { class: "hint" }, folders[S.folder], isModel ? " — the checked model is the active model" : "", " — drop files here to upload"),
      isModel ? h("button", { class: "small", onclick: newModel }, "New model") : null,
      h("button", { class: "small", onclick: () => input.click() }, "Upload…"), input,
      h("button", { class: "small", onclick: importUrl, disabled: S.meta.urls === false, title: `Download a file from a URL into ${S.folder}/` }, "Import URL…")),
    files.length ?
      h("table", { class: "files" },
        h("thead", {}, h("tr", {}, isModel ? h("th", { title: "Active model" }, "Active") : null, h("th", {}, "File"), h("th", { style: "text-align:right" }, "Size"), h("th", {}, "Modified"), h("th", {}, ""))),
        h("tbody", {}, files.map(fileRow))) :
      h("div", { class: "empty-folder" }, `No files in ${S.folder}/ yet.` + (isModel ? " Installing a module creates the model." : "")));
  box.addEventListener("dragover", (e) => { e.preventDefault(); box.classList.add("drag"); });
  box.addEventListener("dragleave", () => box.classList.remove("drag"));
  box.addEventListener("drop", (e) => { e.preventDefault(); box.classList.remove("drag"); upload(e.dataTransfer.files); });
  const planned = (S.meta.tools || []).filter(t => t.status === "planned");
  return h("div", { class: "files-section" },
    h("div", { class: "tabs" }, Object.keys(folders).map((name) =>
      h("button", { class: name === S.folder ? "active" : null, onclick: () => { S.folder = name; renderPage(); } },
        `${name}/`, h("span", { class: "count" }, (p.folders[name] || []).length)))),
    box,
    planned.length ? h("p", { class: "muted tools-note" }, "Planned tools: ", planned.map((t, i) => [i ? ", " : "",
      // location.replace(): no history entry, so that Exit can still close the window (16.22)
      h("a", { href: `/${t.name}/?project=${enc(p.name)}`, title: t.summary,
        onclick: (e) => { e.preventDefault(); S.navigating = true; location.replace(e.currentTarget.href); } }, t.title)])) : null);
}

function projectPage() {
  const p = S.project;
  if (!p || !S.meta) return [projectActions(), welcome()];
  const desc = h("input", { class: "desc-input", value: p.description || "", placeholder: "Add a description…",
    onchange: (e) => saveDescription(e.target.value), onkeydown: (e) => { if (e.key === "Enter") e.target.blur(); } });
  return [projectActions(),
    h("div", { class: "project-head" },
      h("div", { class: "title" }, h("h1", {}, p.name), desc,
        h("div", { class: "meta" }, h("code", {}, p.path), ` · created ${when(p.created)} · modified ${when(p.modified)}`,
          p.model ? [" · active model ", h("code", {}, `models/${p.model}`)] : " · no model yet"))),
    modulesSection(),
    filesSection()];
}

// ---- Results and Issues (sent by the active module) ---------------------------------

function noModule(what) {
  const f = activeFrame();
  if (!S.project) return h("div", { class: "empty" }, h("div", { class: "big" }, "No project"), "Create or open a project on the Project tab.");
  if (!f) return h("div", { class: "empty" }, h("div", { class: "big" }, "No module editor"), `Install a module with an editor to see ${what}.`);
  if (!f.embeds) return h("div", { class: "empty" }, h("div", { class: "big" }, f.title), `${f.title} shows ${what} in its own page (the ${f.title} tab).`);
  return null;
}

function sortedTable(t) {
  const st = S.resSort[t.title];
  const keyOf = (v) => { const x = typeof v === "number" ? v : parseFloat(v); return Number.isFinite(x) ? x : (v === null || v === "" || v === "–" ? null : String(v)); };
  const rows = t.rows.map((r, i) => ({ r, i, keys: r.map(keyOf) }));
  if (st) rows.sort((a, b) => {
    const p = a.keys[st.col], q = b.keys[st.col];
    if (p === null || q === null) return (p === null) - (q === null) || a.i - b.i;
    const c = typeof p === "number" && typeof q === "number" ? p - q : String(p).localeCompare(String(q), undefined, { numeric: true });
    return st.dir * c || a.i - b.i;
  });
  const ths = t.columns.map((c, j) => h("th", { class: "sortable" + (st && st.col === j ? (st.dir > 0 ? " asc" : " desc") : ""),
    title: "Sort by this column (click again to reverse, a third time to restore)",
    onclick: () => { const cur = S.resSort[t.title]; S.resSort[t.title] = !cur || cur.col !== j ? { col: j, dir: 1 } : cur.dir === 1 ? { col: j, dir: -1 } : null; renderPage(); } }, c));
  return h("div", { class: "res-block" + (t.wide ? " wide" : "") }, h("h3", {}, t.title),
    h("div", { class: "scroll" }, h("table", {}, h("thead", {}, h("tr", {}, ths)),
      h("tbody", {}, rows.map(x => h("tr", {}, x.r.map(v => h("td", {}, v === null || v === undefined ? "–" : String(v)))))))));
}

// ---- Results plots ---------------------------------------------------------------
// A results `plots` entry (arras.editor docs, decision 16.19) is drawn with the
// vendored Plotly (static/vendor/plotly-basic.min.js, MIT), loaded on first use.
let plotlyLoad = null;
function loadPlotly() {
  if (window.Plotly) return Promise.resolve(window.Plotly);
  plotlyLoad = plotlyLoad || new Promise((ok, fail) => {
    const s = document.createElement("script");
    s.src = "/static/vendor/plotly-basic.min.js";
    s.onload = () => ok(window.Plotly);
    s.onerror = () => { plotlyLoad = null; fail(new Error("could not load the plotting library")); };
    document.head.append(s);
  });
  return plotlyLoad;
}

// The plot elements are kept across renders (by frame and plot title), so that
// Plotly.react keeps the zoom (uirevision) when the step or the results change.
const plotEls = new Map();
function plotView(f, r, p) {
  const key = `${f.key}|${p.title}`;
  let el = plotEls.get(key);
  if (!el) { el = h("div", { class: "res-plot" }); plotEls.set(key, el); }
  const axes = p.axes && p.axes.length ? p.axes : [""], n = Math.min(axes.length, 3), extra = Math.max(0, n - 2);
  const traces = p.series.map(sr => ({ type: "scatter", mode: "lines+markers", marker: { size: 4 }, name: sr.name, x: p.x.values, y: sr.values,
    ...(sr.axis > 1 && sr.axis <= n ? { yaxis: `y${sr.axis}` } : {}), ...(sr.dash ? { line: { dash: sr.dash } } : {}) }));
  const layout = {
    uirevision: p.title, height: 380, margin: { l: 60, r: n > 1 ? 60 + 50 * extra : 20, t: 10, b: 50 },
    hovermode: "x unified", legend: { orientation: "h", y: -0.2 },
    xaxis: { title: { text: p.x.title || "" }, type: p.x.date ? "date" : "linear", domain: [0, extra ? 0.9 : 1] },
    yaxis: { title: { text: axes[0] }, zeroline: true },
    ...(n > 1 ? { yaxis2: { title: { text: axes[1] }, overlaying: "y", side: "right", showgrid: false } } : {}),
    ...(n > 2 ? { yaxis3: { title: { text: axes[2] }, overlaying: "y", side: "right", anchor: "free", position: 1, showgrid: false } } : {}),
  };
  const cur = p.current !== undefined && p.current !== null ? p.x.values[p.current] : undefined;
  if (cur !== undefined) layout.shapes = [{ type: "line", xref: "x", yref: "paper", x0: cur, x1: cur, y0: 0, y1: 1, line: { color: "#c47f17", width: 1.5, dash: "dot" } }];
  const name = (p.filename || p.title || "plot").replace(/[^\w.-]+/g, "_");
  // no "Share chart" (it uploads the data to Chart Studio) and no selection tools
  const config = { responsive: true, displaylogo: false, scrollZoom: true, showSendToCloud: false,
    modeBarButtonsToRemove: ["sendDataToCloud", "select2d", "lasso2d"], toImageButtonOptions: { format: "png", filename: name, scale: 2 } };
  const steps = !!(r.steps && r.steps.labels && r.steps.labels.length === p.x.values.length);
  loadPlotly().then(P => {
    P.react(el, traces, layout, config);
    el.onPick = steps ? (i => post(f, { type: "step", step: i })) : null;
    if (!el.dataset.bound) {  // a click on a point chooses that step
      el.dataset.bound = "1";
      el.on("plotly_click", ev => { const pt = ev.points && ev.points[0]; if (pt && el.onPick) el.onPick(pt.pointIndex); });
    }
  }).catch(err => { el.replaceChildren(h("div", { class: "empty" }, `No plot: ${err.message}`)); });
  return h("div", { class: "res-plot-wrap" }, el,
    h("div", { class: "hint" }, "Drag to zoom, double-click to reset; the toolbar pans, zooms and saves the plot as a PNG. "
      + (steps ? "Click a point to show that step. " : "") + "Click a legend entry to hide or show it."));
}
function plotBlock(f, r, p) {
  return h("div", { class: "res-block wide" }, h("h3", {}, p.title), plotView(f, r, p));
}
// a table with a plot: Data/Plot tabs choose its rows or its plot
function tablePlotBlock(f, r, t, p) {
  const view = S.resView[t.title] === "plot" ? "plot" : "data";
  const tab = (key, text) => h("button", { role: "tab", class: "res-tab" + (view === key ? " active" : ""), "aria-selected": String(view === key),
    onclick: () => { S.resView[t.title] = key; renderPage(); } }, text);
  const bar = h("span", { class: "res-tabs", role: "tablist", "aria-label": `${t.title} view` }, tab("data", "Data"), tab("plot", "Plot"));
  if (view === "data") {
    const block = sortedTable(t);
    block.querySelector("h3").append(bar);
    return block;
  }
  return h("div", { class: "res-block wide" }, h("h3", {}, t.title, bar), plotView(f, r, p));
}

function resultsPage() {
  const qsts = qstsResults();
  const none = noModule("results");
  if (none) return qsts || none;
  const f = activeFrame(), r = f.results;
  if (!r) return qsts ? [qsts] : h("div", { class: "empty" }, h("div", { class: "big" }, "No results yet"), `Run a solver of ${f.title} from Run ▾ on the top bar. Any edit clears the results.`);
  const kids = [qsts, h("h2", { class: "res-title" }, r.title || "Results", r.status_text ? h("span", { class: `status ${r.status || ""}` }, r.status_text) : null)];
  if (r.steps && r.steps.labels && r.steps.labels.length) {
    const n = r.steps.labels.length, k = r.steps.current || 0;
    kids.push(h("div", { class: "step-picker" }, h("span", {}, "Step"),
      h("button", { disabled: k === 0, onclick: () => post(f, { type: "step", step: k - 1 }) }, "◀"),
      h("select", { onchange: (e) => post(f, { type: "step", step: +e.target.value }) },
        r.steps.labels.map((l, i) => h("option", { value: i, selected: i === k }, `${i + 1}: ${l}`))),
      h("button", { disabled: k === n - 1, onclick: () => post(f, { type: "step", step: k + 1 }) }, "▶"),
      h("span", { class: "hint" }, `of ${n}`)));
  }
  if (r.cards && r.cards.length) kids.push(h("div", { class: "cards" }, r.cards.map(c =>
    h("div", { class: "card stat" }, h("div", { class: "k" }, c.label), h("div", { class: `v ${c.status || ""}` }, c.value)))));
  if (r.actions && r.actions.length) kids.push(h("div", { class: "res-actions" }, r.actions.map(a =>
    h("button", { title: a.tooltip || null, onclick: () => post(f, { type: "action", id: a.id }) }, a.title))));
  // a plot with `table` is the Plot view of that table (Data/Plot tabs); the others follow the tables
  const plots = (r.plots || []).filter(p => p && p.x && p.series), tables = r.tables || [];
  const linked = new Map(plots.filter(p => p.table && tables.some(t => t.title === p.table)).map(p => [p.table, p]));
  const blocks = tables.map(t => linked.has(t.title) ? tablePlotBlock(f, r, t, linked.get(t.title)) : sortedTable(t))
    .concat(plots.filter(p => !linked.has(p.table) || linked.get(p.table) !== p).map(p => plotBlock(f, r, p)));
  if (blocks.length) kids.push(h("div", { class: "res-grid" }, blocks));
  if (r.log !== undefined && r.log !== null) kids.push(h("details", { open: r.status === "fail" }, h("summary", {}, "Solver report"), h("pre", { class: "log" }, r.log || "(no output)")));
  for (const n of r.notes || []) kids.push(h("div", { class: "res-block notes" }, h("h3", {}, n.title), n.items && n.items.length ? h("ul", {}, n.items.map(x => h("li", {}, x))) : null));
  return kids;
}

function gotoIssue(f, target) {
  post(f, { type: "goto", goto: target });
}

function issuesPage() {
  const qsts = qstsIssues();
  const none = noModule("issues");
  if (none && !qsts.length) return none;
  const f = none ? null : activeFrame();
  const all = [...(f ? f.issues : []), ...qsts];
  if (!all.length) return h("div", { class: "empty" }, h("div", { class: "big" }, "No issues found"), `${f.title} reports no errors or warnings.`);
  const sorted = [...all].sort((a, b) => (a.level === b.level ? 0 : a.level === "error" ? -1 : 1));
  return sorted.map(is => {
    const row = h("div", { class: "issue" + (is.goto || is.detail ? " link" : ""), onclick: () => {
        if (is.detail) { is.open = !is.open; renderPage(); } else if (is.goto) gotoIssue(f, is.goto);
      } },
      h("span", { class: `lvl ${is.level}` }, is.level), h("span", { class: "where" }, is.where || ""), h("span", {}, is.message));
    if (!is.detail || !is.open) return row;
    const d = is.detail;
    return [row, h("div", { class: "issue-detail" }, h("p", {}, d.explain || ""),
      d.constraints && d.constraints.length ? h("table", { class: "constraints" },
        h("thead", {}, h("tr", {}, h("th", {}, "Element"), h("th", {}, "Constraint"), h("th", {}, "Value"))),
        h("tbody", {}, d.constraints.map(c => h("tr", {},
          h("td", {}, c.goto ? h("a", { href: "#", onclick: (e) => { e.preventDefault(); gotoIssue(f, c.goto); } }, c.element || "") : (c.element || "")),
          h("td", {}, c.constraint || ""), h("td", { class: "num" }, c.value || ""))))) : null,
      d.more ? h("div", { class: "muted" }, `${d.more} more not listed`) : null)];
  });
}

function agentPage() {
  const none = noModule("agent sessions");
  if (none) return none;
  const f = activeFrame();
  return h("div", { class: "empty" }, h("div", { class: "big" }, "No agent"), `${f.title} has no agent sessions. The agent settings are on the Settings tab.`);
}

// ---- Settings (module settings above the standard ones) ---------------------------------

// The globals of `module` (default: the active module, for its units) in the active model
async function loadInfo(module) {
  const p = S.project;
  module = module || (p && p.module);
  if (!p || !module || S.info[module] || S.infoError[module]) return;
  try {
    S.info[module] = await api(projectApi(`/globals?module=${enc(module)}`));
  } catch (err) {
    S.infoError[module] = err.message;
  }
  if (S.tab === "settings") renderPage();
}

function saveSettings() {
  store(SETTINGS_KEY, S.settings);
  for (const f of S.frames.values()) if (f.ready) post(f, settingsMessage());
}

const CORE = "arras";  // the globals that belong to no module, which every project has

function globalInput(module, g, locked) {
  const edits = S.globalsEdit[module] || (S.globalsEdit[module] = {});
  const value = g.name in edits ? edits[g.name] : g.value ?? "";
  const set = (v) => { if (v === (g.value ?? "")) delete edits[g.name]; else edits[g.name] = v; renderPage(); };
  const readonly = locked || !["PUBLIC", "REFERENCE"].includes(g.access);
  if (g.type === "enumeration" && g.keywords.length) {
    return h("select", { disabled: readonly, onchange: (e) => set(e.target.value) }, g.keywords.map(k => h("option", { value: k, selected: k === value }, k)));
  }
  if (g.type === "bool") {
    return h("select", { disabled: readonly, onchange: (e) => set(e.target.value) }, ["TRUE", "FALSE"].map(k => h("option", { value: k, selected: k === String(value).toUpperCase() }, k)));
  }
  const shown = g.unit && typeof value === "string" ? value.replace(new RegExp(`\\s*${g.unit.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}$`), "").replace(/^\+/, "") : value;
  return h("input", { value: shown, disabled: readonly, size: g.type.startsWith("char") || g.type === "timestamp" ? 30 : 12, spellcheck: "false",
    onchange: (e) => set(e.target.value.trim() === "" ? "" : (g.unit && g.type === "double" ? `${e.target.value.trim()} ${g.unit}` : e.target.value.trim())) });
}

async function applyGlobals(module) {
  const p = S.project, values = { ...(S.globalsEdit[module] || {}) };
  if (!Object.keys(values).length) return;
  if (dirtyFrames().length && !(await saveAll())) return;
  try {
    S.info[module] = await api(projectApi("/globals"), { module, values });
    S.globalsEdit[module] = {};
    S.info = { [module]: S.info[module] };  // the other tabs read the rewritten model again
    S.infoError = {};
    toast(`Changed ${Object.keys(values).join(", ")} in models/${S.project.model || ""}`);
    await reloadEditors();
  } catch (err) {
    toast(err.message, true);
  }
}

// The Global column heading, with the button that sorts the globals by name (#161):
// as defined, then ascending, then descending, then as defined again
function globalsNameHeading() {
  const dir = S.globalsSort;
  const next = dir === 0 ? "ascending" : dir > 0 ? "descending" : "in the order defined";
  return h("th", { class: "sortable" + (dir > 0 ? " asc" : dir < 0 ? " desc" : ""), "aria-sort": dir > 0 ? "ascending" : dir < 0 ? "descending" : "none" },
    h("button", { class: "sort-button", title: `Sort the globals by name ${next}`, "aria-label": `Sort the globals by name ${next}`,
      onclick: () => { S.globalsSort = dir === 0 ? 1 : dir > 0 ? -1 : 0; renderPage(); } },
      "Global", h("span", { class: "sort-mark", "aria-hidden": "true" }, dir > 0 ? "▲" : dir < 0 ? "▼" : "⇅")));
}

// Globals by module, one tab each: arras (the globals of no module) and the project's modules
function globalsGroup() {
  const p = S.project;
  if (!p) return [h("h2", {}, "Globals"), h("div", { class: "hint" }, "No project.")];
  const modules = [CORE, ...p.modules.filter(m => m.installed).map(m => m.name)];
  if (!modules.includes(S.globalsTab)) S.globalsTab = p.module && modules.includes(p.module) ? p.module : CORE;
  const module = S.globalsTab;
  loadInfo(module);
  const edits = S.globalsEdit[module] || {};
  const tabs = h("div", { class: "tabs globals-tabs", role: "tablist" }, modules.map(m => {
    const n = Object.keys(S.globalsEdit[m] || {}).length;
    return h("button", { role: "tab", "aria-selected": String(m === module), class: m === module ? "active" : null,
      title: m === CORE ? "The globals of arras that belong to no module (clock, start and stop times, ...), in every project" : `The globals of module ${m}`,
      onclick: () => { S.globalsTab = m; renderPage(); } }, m, n ? h("span", { class: "count changed-count" }, n) : null);
  }));
  const head = [h("h2", {}, "Globals"), tabs];
  const info = S.info[module];
  if (S.infoError[module]) return [...head, h("div", { class: "err" }, S.infoError[module])];
  if (!info) return [...head, h("div", { class: "hint" }, "Reading the model…")];
  const changed = Object.keys(edits).length;
  const q = S.globalsFilter.toLowerCase();
  const shown = info.globals.filter(g => !q || g.name.toLowerCase().includes(q) || (g.description || "").toLowerCase().includes(q));
  if (S.globalsSort) shown.sort((a, b) => S.globalsSort * a.name.localeCompare(b.name, undefined, { numeric: true, sensitivity: "base" }));
  const filter = h("input", { type: "search", class: "globals-filter", placeholder: `Filter ${info.globals.length} globals`, value: S.globalsFilter,
    "aria-label": "Filter the globals", oninput: (e) => { S.globalsFilter = e.target.value; renderPage(); const el = $(".globals-filter"); if (el) { el.focus(); el.setSelectionRange(el.value.length, el.value.length); } } });
  const locked = !!info.warning;  // arras.model cannot read the model: defaults, read-only
  return [...head,
    locked ? h("div", { class: "err globals-warning" }, `models/${p.model}: ${info.warning}`) :
    h("div", { class: "hint" }, !p.model ? "Default values: the project has no model yet."
      : info.runfile ? `Values in runs/${info.runfile}, the GLM file that QSTS runs, converted from models/${p.model}. Applied values are also kept in the project, and set again whenever the file is converted anew after the model changes; models/${p.model} itself is not changed.`
      : `Values in models/${p.model}. Applying rewrites the model file with arras.model (comments and macros are not kept) and restarts the module editors.`),
    filter,
    h("table", { class: "globals" },
      h("thead", {}, h("tr", {}, globalsNameHeading(), h("th", {}, "Value"), h("th", {}, "Unit"), h("th", {}, "Description"))),
      h("tbody", {}, shown.map(g => h("tr", { class: g.name in edits ? "changed" : null },
        h("td", { class: "fname", title: `${module === CORE ? "" : `${module}::`}${g.name} (${g.type}, ${g.access.toLowerCase()})` }, g.name),
        h("td", {}, globalInput(module, g, locked)), h("td", { class: "muted" }, g.unit || ""), h("td", { class: "muted" }, g.description))))),
    shown.length ? null : h("div", { class: "hint" }, "No global matches the filter."),
    h("div", { class: "row-buttons" },
      h("button", { class: "primary", disabled: !changed, onclick: () => applyGlobals(module) }, changed ? `Apply ${changed} change${changed > 1 ? "s" : ""}` : "Apply"),
      h("button", { disabled: !changed, onclick: () => { S.globalsEdit[module] = {}; renderPage(); } }, "Revert"))];
}

function precisionGroup() {
  const p = S.project, f = activeFrame();
  const units = [...((f && f.ui && f.ui.units) || [])];
  const info = p && p.module && S.info[p.module];
  for (const u of (info && info.units) || []) if (!units.some(x => x.key === u)) units.push({ key: u, label: u, default: null });
  const prec = S.settings.precision;
  const rows = units.map(u => h("label", {}, h("span", { title: u.key }, u.label),
    h("input", { type: "number", min: 0, max: 15, step: 1, class: "num", placeholder: u.default === null || u.default === undefined ? "full" : String(u.default),
      value: u.key in prec ? (prec[u.key] ?? "") : "", "aria-label": `Decimal places for ${u.label}`,
      onchange: (e) => {
        const t = e.target.value.trim(), n = Math.round(Number(t));
        if (t === "") delete prec[u.key]; else prec[u.key] = Number.isFinite(n) ? Math.min(15, Math.max(0, n)) : null;
        saveSettings();
      } })));
  return [h("h2", {}, "Display precision"),
    units.length ? h("div", { class: "settings-group" }, rows) : h("div", { class: "hint" }, "No units: open a module editor."),
    h("div", { class: "hint" }, "Decimal places shown for values in each unit used by the classes of the active module; blank uses the module editor's default (the placeholder)."),
    h("div", {}, h("button", { onclick: () => { S.settings.precision = {}; saveSettings(); renderPage(); } }, "Reset to defaults"))];
}

function importGroup() {
  return [h("h2", {}, "Data import"),
    h("div", { class: "settings-group" }, h("label", {}, h("span", {}, "Missing values"),
      h("select", { "aria-label": "Missing values when importing", onchange: (e) => { S.settings.dropna = e.target.value; saveSettings(); } },
        DROPNA_CHOICES.map(([v, t]) => h("option", { value: v, selected: v === S.settings.dropna }, t))))),
    h("div", { class: "hint" }, "Applied when a module editor reads table rows, series, or panels from data files, before the data is checked.")];
}

function agentGroup() {
  const f = activeFrame(), a = S.settings.agent;
  const set = (key, value) => { a[key] = value; saveSettings(); renderPage(); };
  const agents = (f && f.ui && f.ui.agents) || Object.keys(AGENT_NAMES);
  const rows = [
    h("label", {}, h("span", {}, "Agent"), h("select", { "aria-label": "Agent", onchange: (e) => set("agent", e.target.value) },
      agents.map(x => h("option", { value: x, selected: a.agent === x }, AGENT_NAMES[x] || x)))),
    h("label", {}, h("span", {}, "API key"), h("select", { "aria-label": "API key source", onchange: (e) => set("keySource", e.target.value) },
      h("option", { value: "default", selected: a.keySource === "default" }, "Server default (ANTHROPIC_API_KEY or ~/.anthropic)"),
      h("option", { value: "text", selected: a.keySource === "text" }, "Key text"),
      h("option", { value: "file", selected: a.keySource === "file" }, "Key file on the server")))];
  if (a.keySource === "text") rows.push(h("label", {}, h("span", {}, "Key text"), h("input", { type: "password", class: "wide", value: a.key, autocomplete: "off",
    spellcheck: "false", placeholder: "sk-ant-…", onchange: (e) => { a.key = e.target.value.trim(); saveSettings(); } })));
  else if (a.keySource === "file") rows.push(h("label", {}, h("span", {}, "Key file"), h("input", { class: "wide", value: a.keyFile, spellcheck: "false",
    placeholder: "e.g. ~/.anthropic-arras", onchange: (e) => { a.keyFile = e.target.value.trim(); saveSettings(); } })));
  return [h("h2", {}, "Agents"), h("div", { class: "settings-group" }, rows),
    h("div", { class: "hint" }, "Used by new agent sessions of the module editors. Key text is kept in this browser's storage in plain text; a key file keeps it on the server machine."),
    h("div", {}, h("button", { onclick: () => { S.settings.agent = { ...AGENT_DEFAULTS }; saveSettings(); renderPage(); } }, "Reset to defaults"))];
}

function settingsPage() {
  const f = activeFrame();
  return h("div", { class: "settings" },
    f && f.ui && !f.ui.settings ? h("div", { class: "hint" }, `${f.title} has no settings of its own.`) : null,
    globalsGroup(), precisionGroup(), importGroup(), agentGroup());
}

// ---- exit ------------------------------------------------------------------------

// Exit: after the user confirms ("Exit without saving changes?" when a module
// editor has unsaved changes), stop the server and every module editor it
// started, and close the window. Browsers let a page close only a tab whose
// history has one entry (or that a script opened): the page never adds
// entries (setHash), and otherwise says that the tab can be closed.
function exitServer() {
  const stop = async () => {
    S.exited = true;
    try { await api("/api/exit", {}); } catch (_) { /* already stopped */ }
    stopped("exit");
  };
  const dirty = [...S.frames.values()].filter(f => f.state && f.state.dirty);
  const dlg = $("#dialog"), form = $("#dialog-form");
  form.replaceChildren(h("h2", {}, dirty.length ? "Exit without saving changes?" : "Exit Arras Energy?"),
    h("p", {}, dirty.length
      ? `${dirty.map(f => `${f.title} (${f.file})`).join(", ")} ${dirty.length > 1 ? "have" : "has"} unsaved changes, which are lost.`
      : "This stops the Arras Energy server and every module editor it started, and closes this window."),
    h("div", { class: "buttons" },
      h("button", { type: "button", class: "primary", onclick: () => dlg.close() }, "No"),
      h("button", { type: "button", class: "primary danger-fill", onclick: () => { dlg.close(); guarded(stop); } }, "Yes")));
  form.onsubmit = (e) => e.preventDefault();
  dlg.showModal();
}

// After the server stopped ("exit", or "quit" from the terminal) or the
// terminal closed the page ("close", 16.34): close the window, or say that
// the tab can be closed. S.exited keeps the page from asking to leave and
// from stopping the server (the beacon).
function stopped(how) {
  S.exited = true;
  closeFrames();
  window.close();
  $("#tabs").replaceChildren();
  $("#solvers").replaceChildren();
  S.loading++;
  clearInterval(progressTick); clearTimeout(progressTimer);
  S.progress = null; renderProgress();
  $("#main").className = "";
  $("#page").hidden = false;
  $("#page").replaceChildren(how === "close"
    ? h("div", { class: "card" }, h("h1", {}, "Arras Energy page closed"),
      h("p", { class: "muted" }, "The page was closed from the terminal, and the server is still running. You can close this tab; type open in the terminal to open the page again."))
    : h("div", { class: "card" }, h("h1", {}, "Arras Energy stopped"),
      h("p", { class: "muted" }, `${how === "quit" ? "The server was stopped from the terminal. " : ""}You can close this tab. Run arras to start Arras Energy again.`)));
}

// ---- terminal commands (16.34) ----------------------------------------------------
// When the server takes terminal commands (meta.console), the page polls
// GET /api/commands (a long poll) and answers each command with
// POST /api/commands/reply: "state" (the module editors with unsaved
// changes), "save" (saveAll, then Save as when a name is given), "close"
// (stop the project's editors and close the page; the server keeps running),
// and "exit" (the server stops).

const CLIENT = `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`;

async function pollCommands() {
  let after = null;
  while (!S.exited) {
    try {
      const data = await api(`/api/commands?client=${enc(CLIENT)}${after === null ? "" : `&after=${after}`}`);
      after = data.last;
      for (const c of data.commands) {
        if (S.exited) break;
        await runCommand(c);
      }
    } catch (_) {
      await new Promise((resolve) => setTimeout(resolve, 2000));  // the server is busy or stopped
    }
  }
}

async function runCommand(c) {
  let reply, then = null;
  try {
    if (c.type === "close" || c.type === "exit") {
      if (c.type === "close" && S.project) await api("/api/editor/stop", { project: S.project.name }).catch(() => {});
      reply = { ok: true };
      then = () => stopped(c.type === "exit" ? "quit" : "close");
    } else {
      reply = { ok: true, ...(await terminalCommand(c)) };
    }
  } catch (err) {
    reply = { ok: false, error: err.message };
  }
  await api("/api/commands/reply", { client: CLIENT, id: c.id, reply }).catch(() => {});
  if (then) then();
}

async function terminalCommand(c) {
  const p = S.project;
  if (c.type === "state") return { project: p ? p.name : null, dirty: dirtyFrames().map(f => `${f.title} (${f.file})`) };
  if (c.type !== "save") throw new Error(`unknown command ${c.type}`);
  if (!p) return { project: null };
  if (!(await saveAll())) throw new Error(`project ${p.name}: a module editor could not save its model`);
  if (!c.name) return { project: p.name };
  const copy = await api(projectApi("/copy"), { new: c.name });
  await loadProjects();
  await go(copy.name);
  return { project: p.name, copy: copy.name };
}

// Closing the window does what Exit does (16.22): the browser asks first (in
// its own words: browsers do not show a page's text), and when the user
// leaves, the page sends POST /api/exit/beacon and the server stops after a
// short wait, so a reload keeps it running. The planned tools' links
// (S.navigating) leave without asking.
function closing() { return !S.exited && !S.navigating; }

// ---- start -----------------------------------------------------------------------

async function start() {
  document.addEventListener("click", (e) => {
    const m = e.target.closest("[data-menu]");
    if (m) {
      const d = document.getElementById(m.dataset.menu), open = d.classList.contains("open");
      closeMenus();
      if (!open) { if (d.id === "root-menu") { S.browse = null; renderRootMenu(); } d.classList.add("open"); }
      return;
    }
    const tab = e.target.closest("#tabs [data-tab]");
    if (tab) { closeMenus(); return showTab(tab.dataset.tab); }
    if (!e.target.closest(".dropdown")) closeMenus();
  });
  $("#exit-btn").onclick = exitServer;
  // the brand shows the About box (16.26)
  $(".brand").onclick = (e) => { e.preventDefault(); openAbout(); };
  $("#splash-close").onclick = closeAbout;
  $("#splash").addEventListener("click", (e) => { if (e.target.id === "splash") closeAbout(); });
  $("#undo-btn").onclick = () => post(activeFrame(), { type: "undo" });
  $("#redo-btn").onclick = () => post(activeFrame(), { type: "redo" });
  const name = $("#project-name");
  name.addEventListener("change", () => renameProject(name.value));
  name.addEventListener("keydown", (e) => { if (e.key === "Enter") name.blur(); if (e.key === "Escape") { name.value = S.project ? S.project.name : ""; name.blur(); } });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !$("#splash").hidden) return closeAbout();
    const mod = e.ctrlKey || e.metaKey;
    if (mod && e.key.toLowerCase() === "s" && S.project) { e.preventDefault(); guarded(saveAll); }
    const inField = ["INPUT", "SELECT", "TEXTAREA"].includes(document.activeElement.tagName);
    if (mod && e.key.toLowerCase() === "z" && !inField && activeFrame()) { e.preventDefault(); post(activeFrame(), { type: e.shiftKey ? "redo" : "undo" }); }
  });
  window.addEventListener("beforeunload", (e) => { if (closing()) { e.preventDefault(); e.returnValue = ""; } });
  window.addEventListener("pagehide", () => {  // the page no longer takes terminal commands (16.34)
    if (S.meta && S.meta.console && S.meta.exit_token) {
      navigator.sendBeacon("/api/commands/leave", new Blob([JSON.stringify({ token: S.meta.exit_token, client: CLIENT })], { type: "application/json" }));
    }
  });
  window.addEventListener("pagehide", () => {  // reached only after the user chose to leave
    if (!S.exited && S.meta && S.meta.exit_token) {
      navigator.sendBeacon("/api/exit/beacon", new Blob([JSON.stringify({ token: S.meta.exit_token })], { type: "application/json" }));
    }
  });
  window.addEventListener("pageshow", (e) => { if (e.persisted) S.navigating = false; });  // back from the back-forward cache
  try {
    splashProgress("Reading the server information", { step: 1, total: 3 });
    await loadMeta();
    $("#splash-version").textContent = `arras ${S.meta.version}`;
    splashProgress("Reading the projects", { step: 2, total: 3 });
    await loadProjects();
  } catch (err) {
    splashProgress(`Not initialized: ${err.message}`, { status: "error" });
    toast(err.message, true);
  }
  render();
  window.addEventListener("hashchange", () => openProject(decodeURIComponent(location.hash.slice(1))));
  let first = decodeURIComponent(location.hash.slice(1));
  if (!first) {
    const last = recall(PROJECT_KEY, null);
    if (last && S.projects.some(p => p.name === last)) first = last;
  }
  splashProgress(first ? `Opening project ${first}` : "Ready", { step: 3, total: 3 });
  try {
    await openProject(first);
  } finally {
    if (splashStatus === "busy") splashProgress("Ready", { status: "done" });  // a project load reports its own end
    closeSplash();
  }
  if (S.meta && S.meta.console) pollCommands();
  // file lists change when the text editor (another tab) saves
  window.addEventListener("focus", () => { if (S.project && S.tab === "project") reloadProject().catch(() => {}); });
}

start();
