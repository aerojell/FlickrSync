// ---- header and banners
function renderHeader() {
  const app = sec("app") || {}, ov = sec("overview") || {};
  const st = ov.status || { kind: "", text: "Connecting\u2026" };
  document.getElementById("dot").className = "dot " + st.kind;
  document.getElementById("statustext").textContent = st.text;
  const res = sec("resources") || {};   // memory and CPU come in their own small section, which changes every few seconds
  document.getElementById("who").textContent = app.computer ? [app.computer, "version " + app.version, res.memory_mb != null ? "Memory " + n0(res.memory_mb) + " MB" : "", res.cpu_pct != null ? "CPU " + res.cpu_pct + "%" : ""].filter(Boolean).join(" \u00b7 ") : "";
  const pb = document.getElementById("pausebtn");
  pb.textContent = app.user_paused ? "Resume uploads" : "Pause uploads";
  const pause = document.getElementById("pause");
  // waiting only for "Start upload now" is said by the status bar, not as a warning banner
  // nor, on the Setup tab, that setup isn't finished: the steps there say which
  const here = state.tab === "Setup" && String(app.pause).startsWith("Setup isn't finished");
  const other = app.pause && !app.moved && !app.user_paused && !here && !(st.kind === "setup" && st.text === app.pause);
  const moved = document.getElementById("moved");
  moved.hidden = !app.moved;
  if (app.moved && !moved.firstChild) {   // built once, so a redraw never swaps a button from under the pointer
    const answer = choice => () => endApp("restart", "/api/identity", { choice });
    moved.append(
      h("div", {}, "Uploads are paused: this FlickrSync data folder was made on a different computer. Say which this is. The wrong answer can upload files twice."),
      h("p", {}, h("strong", {}, "New computer:"), " you copied the folder here. This one gets its own ID, and uploads wait until you press Start upload now again."),
      h("p", {}, h("strong", {}, "Same computer:"), " you reinstalled Windows or changed hardware. It keeps its ID and carries on."),
      h("div", { class: "toolbar" }, h("button", { class: "act", type: "button", onclick: answer("new") }, "This is a new computer"),
        h("button", { class: "act", type: "button", onclick: answer("same") }, "It\u2019s the same computer")));
  }
  pause.hidden = !other;
  pause.textContent = other ? "Uploads are paused: " + app.pause : "";
  const f = (ov.findings || {}), msgs = [];
  if (f.clone) msgs.push("Another computer is using this computer's ID (a copied FlickrSync data folder). Close one of them, then restart this one.");
  if (f.key_mismatch) msgs.push(f.key_mismatch + " other computer(s) use a different Flickr API key. All computers must use the same key.");
  if (f.duplicate_names) msgs.push("Two computers have the same name. Rename one in Settings.");
  if (f.crowded) msgs.push("More than 10 computers are online; uploads share the API allowance thinly.");
  if (app.restart_pending) msgs.push(app.ending === "quit" ? "FlickrSync is quitting." : app.ending === "restart" ? "FlickrSync is restarting." : app.restoring ? "FlickrSync is closing to restore a backup and will start again by itself." : "FlickrSync is restarting itself to free memory.");
  const fb = document.getElementById("findings");
  fb.hidden = !msgs.length; fb.textContent = msgs.join(" ");
  const review = ((ov.totals || {}).review) || 0;
  document.querySelectorAll("#tabs button").forEach(b => {
    b.setAttribute("aria-selected", String(b.dataset.tab === state.tab));
    const badge = b.querySelector(".badge");
    if (b.dataset.tab === "Review") { if (badge) badge.remove(); if (review) b.append(h("span", { class: "badge" }, n0(review))); }
    if (b.dataset.tab === "Setup") { if (badge) badge.remove(); const sp = app.setup; if (sp && !sp.complete) b.append(h("span", { class: "badge prog" }, sp.done + "/" + sp.total)); }
  });
}

