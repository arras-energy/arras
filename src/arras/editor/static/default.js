// Default module editor (arras.editor.default): one tab per class of the module,
// a row per object with an edit box per property shown (UIDESIGN.md item 19,
// decision 16.37). It runs in a frame of the Arras Energy page and talks to it
// with the page protocol (arras.editor PROTOCOL).
"use strict";

const PROTOCOL = 1;
const PAGE = 200;  // rows rendered at a time
const MAX_TABS = 5;  // more classes than this: one tab with a class dropdown (UIDESIGN.md item 19)
const PARAMS = new URLSearchParams(location.search);
const TOKEN = PARAMS.get("token") || "";
const EMBED = (() => { try { return new URL(PARAMS.get("embed") || "").origin; } catch (_) { return null; } })();
const INTEGERS = ["int16", "int32", "int64"];
const DOUBLES = ["double", "real", "float"];

const S = {
  meta: null, classes: [], cls: null, objects: [], names: [], shown: PAGE,
  checked: new Set(), edits: new Map(), props: {}, issues: [], state: null, exited: false,
};

const $ = (sel) => document.querySelector(sel);
function h(tag, attrs = {}, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "class") el.className = v;
    else if (k === "dataset") Object.assign(el.dataset, v);
    else if (k in el && typeof v !== "string") el[k] = v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const c of children.flat()) if (c !== null && c !== undefined && c !== false) el.append(c);
  return el;
}

function send(msg) { if (EMBED && window.parent !== window) window.parent.postMessage({ arras: PROTOCOL, ...msg }, EMBED); }

let toastTimer = null;
function toast(text, error = false) {
  const el = $("#toast");
  el.textContent = text;
  el.className = "toast" + (error ? " error" : "");
  el.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.hidden = true; }, error ? 8000 : 4000);
}

async function api(path, data) {
  const opts = { headers: { "X-Arras-Token": TOKEN } };
  if (data !== undefined) {
    opts.method = "POST";
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(data);
  }
  const res = await fetch(path, opts);
  let body = {};
  try { body = await res.json(); } catch (_) { /* no JSON */ }
  if (body.state) setState(body.state);
  if (!res.ok) throw Object.assign(new Error(body.error || `${res.status} ${res.statusText}`), { body });
  if (body.issues) setIssues(body.issues);
  return body;
}

function setState(state) { S.state = state; send({ type: "state", ...state }); }
function setIssues(issues) { S.issues = issues; send({ type: "issues", issues }); }
// One tab per class, or, for a module with more than MAX_TABS classes, one
// tab named for the class shown, which the dropdown of the top row chooses
const chooser = () => S.classes.length > MAX_TABS;
const CLASS_TAB = "classes";
function tabOf(c) {
  return { id: chooser() ? CLASS_TAB : tabId(c.name), title: c.name, count: c.count,
    tooltip: `Objects of class ${S.meta.module}.${c.name}` + (c.parent ? ` (parent class ${c.parent})` : "")
      + (chooser() ? `; choose another of the ${S.classes.length} classes in the Class dropdown` : "") };
}
function sendUi() {
  const tabs = chooser() ? (cls() ? [tabOf(cls())] : []) : S.classes.map(tabOf);
  send({ type: "ui", tabs, solvers: [], units: [], settings: false, agent: false });
}
const tabId = (name) => chooser() ? CLASS_TAB : `class-${name}`;
const cls = () => S.classes.find(c => c.name === S.cls);

// ---- properties shown --------------------------------------------------------

function storageKey(c) { return `arras.default.${S.meta.module}.${c}`; }
function defaultProps(c) { return new Set(["name", ...c.properties.filter(p => p.input).map(p => p.name)]); }
function propsOf(c) {
  if (!S.props[c.name]) {
    let saved = null;
    try { saved = JSON.parse(localStorage.getItem(storageKey(c.name)) || "null"); } catch (_) { saved = null; }
    S.props[c.name] = Array.isArray(saved) ? new Set(saved) : defaultProps(c);
  }
  return S.props[c.name];
}
function setProps(c, set) {
  S.props[c.name] = set;
  try { localStorage.setItem(storageKey(c.name), JSON.stringify([...set])); } catch (_) { /* no storage */ }
  renderPanel(); renderGrid();
}
// The columns: header properties on the left (in header order), then class properties by name
function columns(c) {
  const chosen = propsOf(c);
  return [...c.header.filter(p => chosen.has(p.name)).map(p => ({ ...p, header: true })),
    ...c.properties.filter(p => chosen.has(p.name))];
}

function renderPanel() {
  const c = cls();
  const panel = $("#props-panel");
  if (!c) { panel.replaceChildren(); return; }
  const chosen = propsOf(c);
  const item = (p) => h("label", { title: p.description || "" },
    h("input", { type: "checkbox", checked: chosen.has(p.name), onchange: (e) => {
      const set = new Set(propsOf(c));
      e.target.checked ? set.add(p.name) : set.delete(p.name);
      set.add("name");
      setProps(c, set);
    }, disabled: p.name === "name" }),
    p.name, p.unit ? h("span", { class: "muted" }, `[${p.unit}]`) : null,
    h("span", { class: "type" }, p.type + (p.header || p.input ? "" : p.editable ? " output" : " read-only")));
  panel.replaceChildren(
    h("div", { class: "quick" },
      h("button", { onclick: () => setProps(c, defaultProps(c)), title: "name and the input properties" }, "Inputs"),
      h("button", { onclick: () => setProps(c, new Set([...c.header, ...c.properties].map(p => p.name))) }, "All"),
      h("button", { onclick: () => setProps(c, new Set(["name"])) }, "None")),
    h("h4", {}, "Header properties"), ...c.header.map(p => item({ ...p, header: true })),
    h("h4", {}, `Class properties (${c.name})`), ...(c.properties.length ? c.properties.map(item) : [h("p", { class: "muted" }, "none")]));
}

// ---- edit boxes ----------------------------------------------------------------

// The class default, shown in an empty box
function placeholder(p) {
  const d = p.default === null || p.default === undefined ? "" : String(p.default).trim();
  return d && p.unit && !d.endsWith(p.unit) ? `${d} ${p.unit}` : d;
}

// "2 invalid and 1 unverifiable values"
function counted(bad, unsure) {
  const parts = [bad ? `${bad} invalid` : "", unsure ? `${unsure} unverifiable` : ""].filter(Boolean);
  return `${parts.join(" and ")} value${bad + unsure === 1 ? "" : "s"}`;
}

// The edit box of property `p` holding `value` ("" when not set)
function editor(p, value, row) {
  const common = { dataset: { prop: p.name }, title: p.description || p.name, disabled: !p.editable,
    "aria-label": `${row} ${p.name}` };
  if (p.type === "bool" || p.type === "enumeration") {
    const keys = p.type === "bool" ? ["TRUE", "FALSE"] : p.keywords;
    const sel = h("select", common, h("option", { value: "" }, p.default ? `(${p.default})` : ""),
      keys.map(k => h("option", { value: k }, k)));
    if (value && !keys.includes(value)) sel.append(h("option", { value }, value));
    sel.value = value || "";
    return sel;
  }
  if (p.type === "set") return multiselect(p, value, common);
  if (p.type === "object") return h("input", { ...common, type: "search", list: "object-names", value, placeholder: "object name", autocomplete: "off" });
  if (INTEGERS.includes(p.type) && /^[-+]?\d*$/.test(value)) return h("input", { ...common, type: "number", step: "1", class: "int", value, placeholder: placeholder(p) });
  if (DOUBLES.includes(p.type)) return h("input", { ...common, type: "text", inputmode: "decimal", class: "num", value, placeholder: placeholder(p) });
  return h("input", { ...common, type: "text", value, placeholder: placeholder(p), spellcheck: false });
}

// A set: a button showing the keywords chosen that opens a list of check boxes
function multiselect(p, value, common) {
  const wrap = h("div", { class: "multi", dataset: { prop: p.name } });
  wrap.value = value || "";
  const label = () => wrap.value || (p.default && p.default !== "0" ? `(${p.default})` : "");
  const btn = h("button", { type: "button", title: common.title, disabled: common.disabled, "aria-label": common["aria-label"],
    onclick: (e) => { e.stopPropagation(); const open = panel.hidden; closePanels(); panel.hidden = !open; } }, label());
  const panel = h("div", { class: "panel", hidden: true, onclick: (e) => e.stopPropagation() });
  const chosen = new Set(wrap.value.split("|").filter(Boolean));
  for (const k of p.keywords) {
    panel.append(h("label", {}, h("input", { type: "checkbox", checked: chosen.has(k), onchange: (e) => {
      e.target.checked ? chosen.add(k) : chosen.delete(k);
      wrap.value = p.keywords.filter(x => chosen.has(x)).join("|");
      btn.textContent = label();
      wrap.dispatchEvent(new Event("input", { bubbles: true }));
    } }), k));
  }
  wrap.append(btn, panel);
  return wrap;
}

function closePanels() { document.querySelectorAll(".multi .panel, #props-panel").forEach(p => { p.hidden = true; }); }

// ---- the table -------------------------------------------------------------------

function renderGrid() {
  const c = cls();
  const grid = $("#grid");
  if (!c) { grid.replaceChildren(h("div", { class: "empty" }, "This module publishes no classes.")); renderBar(); return; }
  const cols = columns(c);
  const head = h("tr", {}, h("th", { class: "sel" }), h("th", { class: "act" }),
    cols.map(p => h("th", { class: p.header ? "header-prop" : "", title: `${p.type}${p.description ? ": " + p.description : ""}` },
      p.name, p.unit ? h("span", { class: "unit" }, ` [${p.unit}]`) : null)));
  const body = h("tbody");
  for (const o of S.objects.slice(0, S.shown)) body.append(rowOf(c, cols, o));
  const parts = [h("table", {}, h("thead", {}, head), body)];
  if (!S.objects.length) parts.push(h("div", { class: "empty" }, `No objects of class ${c.name}. New adds one; Import reads them from a file.`));
  if (S.objects.length > S.shown) {
    parts.push(h("div", { class: "more" }, h("button", { onclick: () => { S.shown += PAGE; renderGrid(); } },
      `Show ${Math.min(PAGE, S.objects.length - S.shown)} more of ${S.objects.length - S.shown}`)));
  }
  grid.replaceChildren(...parts);
  renderBar();
}

function rowOf(c, cols, o) {
  const tr = h("tr", { dataset: { name: o.name } });
  const pending = S.edits.get(o.name) || {};
  const value = (p) => (p.name in pending ? pending[p.name] : p.name === "name" ? o.name : (o.values[p.name] ?? ""));
  const ok = h("button", { class: "ok", title: "Accept the changes of this row (Enter): every value is checked and saved", onclick: () => accept(o.name) }, "✓");
  const cancel = h("button", { class: "cancel", title: "Cancel the changes of this row (Escape)", onclick: () => cancelRow(o.name) }, "×");
  const act = h("td", { class: "act" }, ok, cancel);
  const box = h("input", { type: "checkbox", checked: S.checked.has(o.name), "aria-label": `Select ${o.name}`, onchange: (e) => {
    e.target.checked ? S.checked.add(o.name) : S.checked.delete(o.name);
    tr.classList.toggle("checked", e.target.checked);
    renderBar();
  } });
  tr.append(h("td", { class: "sel" }, box), act);
  for (const p of cols) {
    const td = h("td", { class: p.header ? "header-prop" : "" });
    const st = (o.status || {})[p.name];
    if (st && !(p.name in pending)) { td.classList.add(st.level); td.title = st.message; }
    td.append(editor(p, value(p), o.name));
    tr.append(td);
  }
  const edited = () => S.edits.has(o.name);
  const sync = () => { tr.classList.toggle("edited", edited()); ok.hidden = cancel.hidden = !edited(); };
  tr.addEventListener("input", (e) => {
    const el = e.target.closest("[data-prop]");
    if (!el) return;
    const p = cols.find(x => x.name === el.dataset.prop);
    const original = p.name === "name" ? o.name : (o.values[p.name] ?? "");
    const edits = { ...(S.edits.get(o.name) || {}) };
    if (String(el.value) === String(original)) delete edits[p.name]; else edits[p.name] = el.value;
    Object.keys(edits).length ? S.edits.set(o.name, edits) : S.edits.delete(o.name);
    const td = el.closest("td");
    td.classList.remove("invalid", "unverifiable"); td.removeAttribute("title");
    sync();
  });
  tr.addEventListener("change", (e) => { if (e.target.matches("select")) e.target.dispatchEvent(new Event("input", { bubbles: true })); });
  tr.addEventListener("keydown", (e) => {
    if (!e.target.closest("[data-prop]")) return;
    if (e.key === "Enter" && edited()) { e.preventDefault(); accept(o.name); }
    else if (e.key === "Escape" && edited()) { e.preventDefault(); cancelRow(o.name); }
  });
  tr.classList.toggle("checked", S.checked.has(o.name));
  sync();
  return tr;
}

function renderBar() {
  renderChooser();
  const n = S.objects.length, k = S.checked.size;
  const all = $("#all");
  all.checked = n > 0 && k === n;
  all.indeterminate = k > 0 && k < n;
  $("#delete-btn").disabled = !k;
  $("#export-btn").textContent = k ? `Export ${k}` : "Export";
  $("#check-btn").textContent = k ? `Check ${k}` : "Check";
  $("#count").textContent = S.cls ? `${n} object${n === 1 ? "" : "s"}` + (k ? `, ${k} checked` : "") : "";
  for (const b of ["#new-btn", "#import-btn", "#export-btn", "#check-btn", "#props-btn"]) $(b).disabled = !S.cls;
}

// ---- data ------------------------------------------------------------------------

async function loadMeta() {
  const m = await api("/api/meta");
  S.meta = m;
  S.classes = m.classes;
  if (!S.classes.some(c => c.name === S.cls)) S.cls = S.classes.length ? S.classes[0].name : null;
}

async function loadObjects() {
  if (!S.cls) { S.objects = []; return; }
  const r = await api(`/api/objects?class=${encodeURIComponent(S.cls)}`);
  S.objects = r.objects;
  S.names = r.names;
  const c = cls();
  if (c) c.count = r.objects.length;
  const known = new Set(r.objects.map(o => o.name));
  for (const name of [...S.checked]) if (!known.has(name)) S.checked.delete(name);
  for (const name of [...S.edits.keys()]) if (!known.has(name)) S.edits.delete(name);
  $("#object-names").replaceChildren(...S.names.map(n => h("option", { value: n })));
}

async function refresh({ counts = false } = {}) {
  if (counts) await loadMeta();
  await loadObjects();
  renderPanel(); renderGrid();
  if (counts) sendUi();
}

async function show(name) {
  if (!S.classes.some(c => c.name === name) || name === S.cls) return;
  S.cls = name; S.checked.clear(); S.shown = PAGE;
  await refresh();
  if (chooser()) sendUi();  // the tab shows the class shown
}

// The class dropdown of the top row (more than MAX_TABS classes)
function renderChooser() {
  const sel = $("#class-select");
  $("#class-pick").hidden = !chooser();
  if (!chooser()) return;
  sel.replaceChildren(...S.classes.map(c => h("option", { value: c.name }, `${c.name} (${c.count})`)));
  sel.value = S.cls || "";
}

// ---- actions ---------------------------------------------------------------------

async function accept(name) {
  const values = S.edits.get(name);
  if (!values) return;
  try {
    const r = await api("/api/update", { class: S.cls, name, values });
    S.edits.delete(name);
    if (r.name !== name && S.checked.delete(name)) S.checked.add(r.name);
    const bad = Object.values(r.status).filter(s => s.level === "invalid").length;
    const unsure = Object.values(r.status).length - bad;
    if (bad || unsure) toast(`Saved ${r.name} with ${counted(bad, unsure)}`, bad > 0);
    await refresh();
  } catch (err) { toast(err.message, true); }
}

function cancelRow(name) { S.edits.delete(name); renderGrid(); }

async function run(action) {
  try { await action(); } catch (err) { toast(err.message, true); }
}

async function newObject() {
  const r = await api("/api/new", { class: S.cls });
  await refresh({ counts: true });
  const i = S.objects.findIndex(o => o.name === r.name);
  if (i >= S.shown) { S.shown = i + 1; renderGrid(); }
  focusCell(r.name, "name");
}

async function deleteObjects() {
  const names = [...S.checked];
  if (!names.length) return;
  if (!confirm(`Delete ${names.length === 1 ? names[0] : names.length + " objects"}? References to ${names.length === 1 ? "it" : "them"} are removed. Undo restores them.`)) return;
  const r = await api("/api/delete", { names });
  S.checked.clear();
  toast(`Deleted ${r.deleted.length} object${r.deleted.length === 1 ? "" : "s"}`);
  await refresh({ counts: true });
}

async function importFile(file) {
  const ext = (file.name.split(".").pop() || "").toLowerCase();
  const r = await api("/api/import", { class: S.cls, format: ext, text: await file.text() });
  const flagged = Object.keys(r.status).length;
  toast(`Imported ${file.name}: ${r.added.length} added, ${r.changed.length} changed` +
    (flagged ? `, ${flagged} with values to correct` : "") + (r.refused.length ? `; refused: ${r.refused.join("; ")}` : ""),
    r.refused.length > 0 || flagged > 0);
  await refresh({ counts: true });
}

async function exportObjects() {
  const names = S.checked.size ? [...S.checked] : null;
  const r = await api("/api/export", { class: S.cls, names, properties: columns(cls()).map(p => p.name) });
  const a = h("a", { href: URL.createObjectURL(new Blob([r.text], { type: "text/csv" })), download: `${S.cls}.csv` });
  document.body.append(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

async function check() {
  const names = S.checked.size ? [...S.checked] : null;
  const r = await api("/api/check", { class: S.cls, names });
  const mine = r.issues.filter(i => i.goto.class === S.cls && (!names || names.includes(i.goto.name)));
  const bad = mine.filter(i => i.level === "error").length;
  toast(mine.length ? `${counted(bad, mine.length - bad)} (listed on Issues)` :
    `No problems found in ${names ? names.length : S.objects.length} object${(names ? names.length : S.objects.length) === 1 ? "" : "s"}`, bad > 0);
  await refresh();
}

function focusCell(name, prop) {
  const tr = [...document.querySelectorAll("tr[data-name]")].find(r => r.dataset.name === name);
  if (!tr) return;
  document.querySelectorAll("tr.focus").forEach(r => r.classList.remove("focus"));
  tr.classList.add("focus");
  tr.scrollIntoView({ block: "center" });
  const el = [...tr.querySelectorAll("[data-prop]")].find(x => x.dataset.prop === prop);
  (el && (el.matches(".multi") ? el.querySelector("button") : el) || tr.querySelector("input,select"))?.focus();
}

async function gotoIssue(g) {
  if (!g || !g.class) return;
  if (g.class !== S.cls) { await show(g.class); send({ type: "tab", page: tabId(g.class) }); }
  const c = cls();
  if (g.property && c && !propsOf(c).has(g.property)) { const set = new Set(propsOf(c)); set.add(g.property); setProps(c, set); }
  const i = S.objects.findIndex(o => o.name === g.name);
  if (i >= S.shown) { S.shown = i + 1; renderGrid(); }
  focusCell(g.name, g.property);
}

// Commands of the Arras Energy page
async function onMessage(m) {
  switch (m.type) {
    case "show": if (m.page && m.page.startsWith("class-")) await show(m.page.slice(6)); break;  // "classes": the class shown
    case "undo": case "redo": {
      const r = await api(`/api/${m.type}`, {});
      if (r.done) { S.edits.clear(); await refresh({ counts: true }); }
      break;
    }
    case "save": {
      try {
        await api("/api/save", m.retry || {});
        send({ type: "reply", id: m.id, ok: true, notes: [] });
      } catch (err) {
        const b = err.body || {};
        send({ type: "reply", id: m.id, ok: false, error: err.message, confirm: !!b.confirm, retry: b.retry || null });
      }
      break;
    }
    case "goto": await gotoIssue(m.goto); break;
    default: break;  // settings, solve, action, step: nothing to do here
  }
}

async function init() {
  if (!EMBED || window.parent === window) {  // module editors open only in the Arras Energy page (UIDESIGN.md item 8)
    document.body.replaceChildren(h("div", { class: "stopped" }, h("h1", {}, "The default editor opens in the Arras Energy page"),
      h("p", {}, "Run arras, open a project, and choose the module in the top bar.")));
    S.exited = true;
    return;
  }
  window.addEventListener("message", (ev) => {
    const m = ev.data;
    if (ev.source !== window.parent || ev.origin !== EMBED || !m || m.arras !== PROTOCOL) return;
    onMessage(m).catch(err => toast(err.message, true));
  });
  $("#class-select").addEventListener("change", (e) => run(() => show(e.target.value)));
  $("#all").addEventListener("change", (e) => {
    S.checked = e.target.checked ? new Set(S.objects.map(o => o.name)) : new Set();
    renderGrid();
  });
  $("#new-btn").onclick = () => run(newObject);
  $("#delete-btn").onclick = () => run(deleteObjects);
  $("#import-btn").onclick = () => $("#import-file").click();
  $("#import-file").addEventListener("change", (e) => {
    const f = e.target.files[0]; e.target.value = "";
    if (f) run(() => importFile(f));
  });
  $("#export-btn").onclick = () => run(exportObjects);
  $("#check-btn").onclick = () => run(check);
  $("#props-btn").onclick = (e) => { e.stopPropagation(); const p = $("#props-panel"); const open = p.hidden; closePanels(); p.hidden = !open; };
  $("#props-panel").addEventListener("click", (e) => e.stopPropagation());
  document.addEventListener("click", closePanels);
  document.addEventListener("keydown", (e) => {
    const mod = e.ctrlKey || e.metaKey;
    const inField = ["INPUT", "SELECT", "TEXTAREA"].includes(document.activeElement.tagName);
    if (mod && e.key.toLowerCase() === "z" && !inField) { e.preventDefault(); onMessage({ type: e.shiftKey ? "redo" : "undo" }).catch(err => toast(err.message, true)); }
    if (e.key === "Escape") closePanels();
  });
  // Closing the Arras Energy window asks first (decision 16.22); browsers count
  // interaction only in the document clicked, often this frame, so ask here too
  window.addEventListener("beforeunload", (e) => { if (!S.exited) { e.preventDefault(); e.returnValue = ""; } });
  await loadMeta();
  sendUi();
  setIssues(S.meta.issues || []);
  send({ type: "results", results: null });
  await refresh();
}

init().catch(err => toast(err.message, true));
