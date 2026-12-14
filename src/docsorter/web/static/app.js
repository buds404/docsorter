// DocSorter dashboard. All data is written with textContent (never innerHTML),
// so file names and extracted text cannot inject HTML or scripts.
"use strict";

const csrf = document.querySelector('meta[name="csrf-token"]').content;
const tokenRequired = document.querySelector('meta[name="token-required"]').content === "true";
const tokenInput = document.getElementById("api-token");

if (tokenInput) {
  tokenInput.value = sessionStorage.getItem("docsorter-token") || "";
  tokenInput.addEventListener("change", () => {
    sessionStorage.setItem("docsorter-token", tokenInput.value);
    refresh();
  });
}

function headers(extra = {}) {
  const h = { "X-CSRF-Token": csrf, ...extra };
  if (tokenRequired && tokenInput && tokenInput.value) {
    h["Authorization"] = `Bearer ${tokenInput.value}`;
  }
  return h;
}

async function api(path, options = {}) {
  const res = await fetch(path, { ...options, headers: headers(options.headers || {}) });
  if (!res.ok) {
    let detail = res.statusText;
    try { detail = (await res.json()).detail || detail; } catch (_) { /* not JSON */ }
    throw new Error(detail);
  }
  return res.json();
}

function el(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined && text !== null) node.textContent = String(text);
  if (className) node.className = className;
  return node;
}

function pct(value) {
  return value === null || value === undefined ? "–" : `${Math.round(value * 100)}%`;
}

function confidenceCell(value) {
  const td = el("td", pct(value));
  if (value !== null && value !== undefined) {
    td.className = value >= 0.8 ? "good" : value >= 0.6 ? "ok" : "low";
  }
  return td;
}

function fieldsText(fields) {
  if (!fields) return "";
  const parts = [];
  if (fields.date) parts.push(fields.date);
  if (fields.party) parts.push(fields.party);
  if (fields.reference) parts.push(`#${fields.reference}`);
  if (fields.amount !== null && fields.amount !== undefined) {
    parts.push(`${fields.amount.toFixed(2)} ${fields.currency || ""}`.trim());
  }
  return parts.join(" · ");
}

async function loadStats() {
  const s = await api("/api/stats");
  document.getElementById("stat-total").textContent = s.total;
  document.getElementById("stat-organized").textContent = s.by_status.organized || 0;
  document.getElementById("stat-review").textContent = s.by_status.needs_review || 0;
  document.getElementById("stat-confidence").textContent = pct(s.avg_confidence);

  const bars = document.getElementById("type-bars");
  bars.replaceChildren();
  const entries = Object.entries(s.by_type).sort((a, b) => b[1] - a[1]);
  const max = Math.max(1, ...entries.map(([, n]) => n));
  if (!entries.length) bars.append(el("p", "No documents yet.", "muted"));
  for (const [type, count] of entries) {
    const row = el("div", null, "bar-row");
    row.append(el("span", type.replace("_", " "), "bar-label"));
    const track = el("div", null, "bar-track");
    const fill = el("div", null, "bar-fill");
    fill.style.width = `${(count / max) * 100}%`;
    track.append(fill);
    row.append(track, el("span", count, "bar-count"));
    bars.append(row);
  }
}

async function loadDocuments() {
  const docs = await api("/api/documents?limit=100");
  const body = document.getElementById("docs-body");
  body.replaceChildren();
  for (const d of docs) {
    const tr = el("tr");
    tr.append(
      el("td", d.original_name),
      el("td", d.status === "failed" ? "unreadable" : d.doc_type, `type ${d.status}`),
      confidenceCell(d.confidence),
      el("td", fieldsText(d.fields)),
      el("td", d.stored_path, "path"),
      el("td", d.provider || ""),
    );
    body.append(tr);
  }
  if (!docs.length) {
    const tr = el("tr");
    const td = el("td", "Upload a document to get started.", "muted");
    td.colSpan = 6;
    tr.append(td);
    body.append(tr);
  }
}

async function loadReview() {
  const docs = await api("/api/review");
  const body = document.getElementById("review-body");
  const options = document.getElementById("doc-types").content;
  body.replaceChildren();
  for (const d of docs) {
    const tr = el("tr");
    const select = document.createElement("select");
    select.append(options.cloneNode(true));
    if (d.doc_type && d.doc_type !== "unknown") select.value = d.doc_type;
    const button = el("button", "File it");
    button.addEventListener("click", async () => {
      button.disabled = true;
      try {
        await api(`/api/documents/${d.id}/approve`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ doc_type: select.value }),
        });
        refresh();
      } catch (err) {
        button.disabled = false;
        button.textContent = `Error: ${err.message}`;
      }
    });
    const action = el("td");
    action.append(select, button);
    tr.append(el("td", d.original_name), el("td", d.doc_type), confidenceCell(d.confidence), action);
    body.append(tr);
  }
  if (!docs.length) {
    const tr = el("tr");
    const td = el("td", "Nothing to review.", "muted");
    td.colSpan = 4;
    tr.append(td);
    body.append(tr);
  }
}

async function upload(files) {
  const log = document.getElementById("upload-log");
  const form = new FormData();
  for (const f of files) form.append("files", f);
  const pending = el("li", `Processing ${files.length} file(s)…`);
  log.prepend(pending);
  try {
    const { results } = await api("/api/upload", { method: "POST", body: form });
    pending.remove();
    for (const r of results) {
      let msg;
      if (!r.ok) msg = `✗ ${r.file}: ${r.error}`;
      else if (r.duplicate) msg = `• ${r.file}: already processed`;
      else msg = `✓ ${r.file} → ${r.document.stored_path}`;
      log.prepend(el("li", msg, r.ok ? "ok" : "low"));
    }
  } catch (err) {
    pending.textContent = `✗ Upload failed: ${err.message}`;
    pending.className = "low";
  }
  refresh();
}

const dropzone = document.getElementById("dropzone");
const input = document.getElementById("file-input");
input.addEventListener("change", () => { if (input.files.length) upload(input.files); input.value = ""; });
["dragenter", "dragover"].forEach((e) => dropzone.addEventListener(e, (ev) => {
  ev.preventDefault(); dropzone.classList.add("over");
}));
["dragleave", "drop"].forEach((e) => dropzone.addEventListener(e, (ev) => {
  ev.preventDefault(); dropzone.classList.remove("over");
}));
dropzone.addEventListener("drop", (ev) => { if (ev.dataTransfer.files.length) upload(ev.dataTransfer.files); });

async function refresh() {
  try {
    await Promise.all([loadStats(), loadDocuments(), loadReview()]);
  } catch (err) {
    console.warn("Refresh failed:", err.message);
  }
}

refresh();
setInterval(refresh, 5000);
