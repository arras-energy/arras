// Arras Energy text editor: one file of a project folder, saved through the
// page server's API, with a check of .glm and .json models by arras.model
// (arras.editor._check). Vanilla JS, no build step.
"use strict";

const Q = new URLSearchParams(location.search);
const T = { project: Q.get("project") || "", folder: Q.get("folder") || "models", file: Q.get("file") || "", saved: "" };
const el = (id) => document.getElementById(id);

async function api(path, body) {
  const opts = body === undefined ? {} : {
    method: "POST", headers: { "X-Arras": "1", "Content-Type": "application/json" }, body: JSON.stringify(body) };
  const res = await fetch(path, opts);
  let data = {};
  try { data = await res.json(); } catch (e) { /* not JSON */ }
  if (!res.ok) throw new Error(data.error || `${res.status} ${res.statusText}`);
  return data;
}

let toastTimer = null;
function toast(msg, error) {
  const t = el("toast");
  t.textContent = msg;
  t.className = "toast" + (error ? " error" : "");
  t.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { t.hidden = true; }, error ? 6000 : 2500);
}

const dirty = () => el("text").value !== T.saved;
function status() {
  el("status").textContent = dirty() ? "Modified" : "Saved";
  document.title = `${dirty() ? "• " : ""}${T.file} · Arras Energy`;
}

const base = () => `/api/projects/${encodeURIComponent(T.project)}/text`;

async function load() {
  try {
    const data = await api(`${base()}/${encodeURIComponent(T.folder)}/${encodeURIComponent(T.file)}`);
    T.saved = data.text;
    el("text").value = data.text;
    status();
  } catch (err) {
    el("text").disabled = true;
    toast(err.message, true);
  }
}

async function save() {
  try {
    await api(`${base()}/save`, { folder: T.folder, file: T.file, text: el("text").value });
    T.saved = el("text").value;
    status();
    toast(`Saved ${T.folder}/${T.file}`);
  } catch (err) { toast(err.message, true); }
}

// the check reads the saved file, so unsaved text is saved first
async function check() {
  const report = el("report");
  report.hidden = false;
  report.className = "report";
  report.textContent = "Checking…";
  try {
    if (dirty()) await save();
    const r = await api(`${base()}/check`, { folder: T.folder, file: T.file });
    report.className = "report " + (r.ok ? "ok" : "bad");
    report.textContent = r.error ? `ERROR: ${r.error}` :
      [`${r.objects} object${r.objects === 1 ? "" : "s"}; modules: ${r.modules.join(", ") || "none"}`,
        ...(r.problems.length ? r.problems.map((x) => `PROBLEM: ${x}`) : ["No problems found."])].join("\n");
  } catch (err) {
    report.className = "report bad";
    report.textContent = err.message;
  }
}

function start() {
  el("where").textContent = `${T.project} / ${T.folder}/${T.file}`;
  el("back").href = `/#${encodeURIComponent(T.project)}`;
  el("text").addEventListener("input", status);
  el("text").addEventListener("keydown", (e) => {
    if (e.key === "Tab") { e.preventDefault(); document.execCommand("insertText", false, "\t"); }
  });
  document.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key === "s") { e.preventDefault(); save(); }
  });
  el("save-btn").onclick = save;
  el("check-btn").onclick = check;
  el("revert-btn").onclick = () => { el("text").value = T.saved; status(); };
  el("check-btn").hidden = !/\.(glm|json)$/i.test(T.file) || T.folder !== "models";
  window.addEventListener("beforeunload", (e) => { if (dirty()) { e.preventDefault(); e.returnValue = ""; } });
  load();
}

start();
