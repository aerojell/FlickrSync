"use strict";
const TABS = ["Overview", "Folders", "Review", "Skipped", "Backups", "Settings", "Setup"];
const HEADER = "X-FlickrSync-Dashboard";
const POLL_VISIBLE_MS = 3000, POLL_HIDDEN_MS = 30000;
const state = { epoch: null, version: -1, sections: {}, tab: "Overview" };
let view = null;   // the mounted tab: { update() }

// ---- helpers (everything is built with textContent: a file name can never become markup)
function h(tag, attrs, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") e.className = v; else if (k.startsWith("on")) e[k] = v;   // never as an attribute: that is inline script
    else if (k === "text") e.textContent = v; else if (v === true) e.setAttribute(k, ""); else e.setAttribute(k, v);
  }
  for (const k of kids.flat()) if (k !== null && k !== undefined && k !== false) e.append(k.nodeType ? k : document.createTextNode(String(k)));
  return e;
}
const n0 = v => Number(v || 0).toLocaleString();
function ago(t) {
  if (!t) return "never";
  const s = Math.max(0, Date.now() / 1000 - t);
  if (s < 90) return "just now";
  if (s < 3600) return Math.round(s / 60) + " min ago";
  if (s < 86400) return Math.round(s / 3600) + " h ago";
  const days = Math.round(s / 86400);
  return days + (days === 1 ? " day ago" : " days ago");
}
function dur(s) {
  s = Math.round(s);
  if (s < 90) return "under a minute";
  const d = Math.floor(s / 86400), hh = Math.floor((s % 86400) / 3600), m = Math.floor((s % 3600) / 60);
  if (d) return d + (d === 1 ? " day " : " days ") + hh + " h";
  if (hh) return hh + " h " + m + " min";
  return m + " min";
}
const when = t => t ? new Date(t * 1000).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }) : "\u2014";
const day = t => t ? new Date(t * 1000).toLocaleDateString([], { dateStyle: "medium" }) : "\u2014";
const sec = name => state.sections[name];
const nowText = p => "Now: " + p.level + " at a time" + (p.per_hour ? " \u00b7 " + p.per_hour.toLocaleString() + " photos/hour" : "");
function pill(text, kind) { return h("span", { class: "pill " + (kind || "") }, text); }
const ICONS = { stack: '<path d="M12 3 2 8l10 5 10-5-10-5z"/><path d="m2 13 10 5 10-5"/><path d="m2 17.5 10 5 10-5"/>', folder: '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
  monitor: '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/>', check: '<path d="m5 12 5 5 9-10"/>', shield: '<path d="M12 3 4 6v6c0 5 3.5 8 8 9 4.5-1 8-4 8-9V6l-8-3z"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 8v5M12 16h.01"/>', download: '<path d="M12 4v11m0 0-4-4m4 4 4-4M5 20h14"/>',
  drive: '<rect x="2" y="13" width="20" height="7" rx="2"/><path d="M6 17h.01"/><path d="M2 13l3.5-8h13L22 13"/>' };
function icon(name, size) {   // fixed drawings only, never data
  const e = h("span", { class: "ico", "aria-hidden": "true" });
  e.innerHTML = '<svg width="' + (size || 22) + '" height="' + (size || 22) + '" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">' + ICONS[name] + "</svg>";
  return e;
}
function pageHead(title, intro, ...actions) {   // every tab starts with a title and a short intro, outside any card (DESIGN.md)
  return h("div", { class: "phead" }, h("div", {}, h("h1", {}, title), intro ? h("p", { class: "lead" }, intro) : ""), actions.length ? h("div", { class: "toolbar" }, ...actions) : "");
}
function noScreenDrive(saved, first, setup) {   // Linux with no screen: the command that replaces Browse for the Google Drive location (decision #174)
  const create = setup && first && !saved;
  const lead = saved ? "To change it, close FlickrSync and run:" : setup ? "Close FlickrSync, run this, then start it again and press Test access:" : "To choose it, close FlickrSync and run:";
  return h("div", { class: "stk small" }, h("div", {}, "There's no screen for the folder window. " + lead),
    h("div", {}, h("code", {}, "python3 run.py --drive-location /path/to/folder" + (create ? " --create" : ""))),
    create ? h("div", { class: "tiny mute" }, "On another computer, leave out ", h("code", {}, "--create"), ".") : "");
}
function bar(pct) { return h("div", { class: "bar" }, h("i", { style: "width:" + Math.max(0, Math.min(100, pct)) + "%" })); }

// Every change goes through here: a POST always carries the custom header and a JSON body.
async function post(path, body) {
  const r = await fetch(path, { method: "POST", headers: { [HEADER]: "1", "Content-Type": "application/json" }, body: JSON.stringify(body || {}) });
  return { ok: r.ok, status: r.status, body: await r.json().catch(() => ({})) };
}
async function getJSON(path) {
  const r = await fetch(path, { cache: "no-store" });
  if (!r.ok) throw new Error(String(r.status));
  return r.json();
}
async function act(path, body, after) {
  const r = await post(path, body);
  if (!r.ok) alert(r.body.error || "That didn't work (" + r.status + ")");
  if (after) after(r);
  poll();
  return r;
}

