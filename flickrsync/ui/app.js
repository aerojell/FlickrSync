// ---- tabs
const MOUNTS = { Overview: mountOverview, Folders: mountFolders, Review: mountReview, Backups: mountBackups, Skipped: mountSkipped, Settings: mountSettings, Setup: mountSetup };
function setTab(name) {
  if (view && view.dirty && view.dirty() && !confirm("You have unsaved changes on Settings. Leave without saving them?")) return;
  state.tab = name;
  const panel = document.getElementById("panel");
  panel.replaceChildren();
  const mount = MOUNTS[name];
  view = mount ? mount(panel) : (panel.append(h("div", { class: "card" }, h("p", { class: "mute" }, name + " isn't built yet."))), () => {});
  render();
}
function render() { renderHeader(); if (view) view();
}
function buildTabs() {
  const nav = document.getElementById("tabs");
  for (const name of TABS) nav.append(h("button", { type: "button", role: "tab", "data-tab": name, onclick: () => setTab(name) }, name));
}

// ---- Restart and Quit (decision #125): the buttons are in Settings; the page then waits for the app to come back or stop
const ending = { kind: null, since: 0, epoch: null };
function endingNote() {
  const b = document.getElementById("ending");
  if (!ending.kind) { b.hidden = true; return; }
  const slow = Date.now() - ending.since > 60000;
  b.hidden = false;
  b.textContent = ending.kind === "restart"
    ? "Restarting FlickrSync… this page reloads by itself when it is back." + (slow ? " FlickrSync closes after the upload in progress finishes. If this page doesn't come back, start FlickrSync again with the start-up file in its folder." : "")
    : "Quitting FlickrSync…" + (slow ? " It closes after the upload in progress finishes." : "");
}
function showStopped() {
  clearTimeout(timer);
  view = null;
  for (const id of ["ending", "offline", "moved", "pause", "findings", "tabs"]) document.getElementById(id).hidden = true;
  for (const id of ["pausebtn", "scanbtn"]) document.getElementById(id).disabled = true;
  document.getElementById("dot").className = "dot";
  document.getElementById("statustext").textContent = "Stopped";
  document.getElementById("panel").replaceChildren(h("div", { class: "card" }, h("h1", {}, "FlickrSync has stopped"),
    h("p", {}, "Uploads and scans are off. Start it again with the start-up file in the FlickrSync folder: ", h("span", { class: "path", style: "white-space:nowrap" }, "Start FlickrSync.cmd"), " (Windows), ",
      h("span", { class: "path", style: "white-space:nowrap" }, "Start FlickrSync.command"), " (macOS) or ", h("span", { class: "path", style: "white-space:nowrap" }, "start-flickrsync.sh"), " (Linux). You can close this page.")));
}
async function endApp(kind, url, body) {   // url and body: another button that also ends in a restart
  const r = await post(url || "/api/" + kind, body || {});
  if (!r.ok) { alert(r.body.error || "That didn't work (" + r.status + ")"); return; }
  ending.kind = kind; ending.since = Date.now(); ending.epoch = state.epoch;
  endingNote(); poll();
}

// ---- polling: one chain, 3 s while visible, 30 s while hidden
let timer = null;
async function poll() {
  clearTimeout(timer);
  const delay = ending.kind ? 1000 : document.hidden ? POLL_HIDDEN_MS : POLL_VISIBLE_MS;
  try {
    const q = state.epoch === null ? "" : "?since=" + state.version + "&epoch=" + state.epoch;
    const data = await getJSON("/api/state" + q);
    if (ending.kind === "restart" && data.epoch !== ending.epoch) { location.reload(); return; }  // a new copy answered
    endingNote();
    if (data.full) state.sections = {};
    state.epoch = data.epoch; state.version = data.version;
    Object.assign(state.sections, data.sections);
    for (const name of data.removed || []) delete state.sections[name];
    document.getElementById("offline").hidden = true;
    const changed = Object.keys(data.sections);
    if (!data.full && changed.length === 1 && changed[0] === "resources") renderHeader();   // memory and CPU change every few seconds: the header only, never a tab being typed in
    else if (changed.length || data.full) render();
  } catch (e) {
    if (ending.kind === "quit") { showStopped(); return; }
    if (ending.kind) endingNote(); else document.getElementById("offline").hidden = false;
  }
  timer = setTimeout(poll, delay);
}

document.getElementById("pausebtn").onclick = () => act("/api/pause", { on: !(sec("app") || {}).user_paused });
document.getElementById("scanbtn").onclick = () => act("/api/scan-now", {});
buildTabs();
setTab("Overview");
poll();
document.addEventListener("visibilitychange", () => { if (!document.hidden) poll(); });
