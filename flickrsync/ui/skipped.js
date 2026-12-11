// ---- Skipped
function mountSkipped(panel) {
  const q = { reason: 0, folder: 0, q: "", page: 1 };
  const chips = h("div", { class: "chips" }), body = h("tbody"), pager = h("div", { class: "toolbar" }), info = h("p", { class: "mute2 small" });
  const said = h("p", { class: "mute2 small", role: "status" });   // what the last Upload again / Upload anyway did
  const RKIND = [[/already on flickr/i, "good"], [/another computer/i, "info"], [/copy of/i, "info"], [/same in review/i, "rev"], [/unsupported/i, "warn"], [/too large/i, "bad"], [/deleted/i, "rev"]];
  const rk = t => (RKIND.find(([re]) => re.test(t)) || [0, ""])[1];
  const search = h("input", { type: "search", id: "skSearch", placeholder: "e.g. IMG_55 or Iceland", style: "width:100%" });
  const folder = h("select", { id: "skFolder" });
  const csv = h("a", { class: "btn", href: "#" }, icon("download", 18), "Download CSV");
  let timer = null, seq = 0;
  const LABEL = { again: "Upload again", anyway: "Upload anyway" };
  async function send(r, button) {
    button.disabled = true;
    let got;
    try { got = await post("/api/skipped/upload", { id: r.id }); } catch (e) { got = { ok: false, body: {} }; }
    const notSent = got.ok ? got.body.message : got.body.error || "That didn't work. Try again.";
    said.textContent = notSent || r.name + " is waiting to upload.";
    if (got.ok) load(); else button.disabled = false;
    if (notSent) said.scrollIntoView({ block: "nearest" });   // "nothing was sent" must be seen
  }
  const actions = r => h("div", { class: "acts" }, r.url ? h("a", { class: "btn sm", href: r.url, target: "_blank", rel: "noopener noreferrer" }, "View") : "",
    r.action ? h("button", { class: "act sm", type: "button", onclick: e => send(r, e.currentTarget) }, LABEL[r.action]) : "", r.url || r.action ? "" : "\u2014");
  const skipWhen = t => {   // Today with the time, Yesterday, else the date
    if (!t) return "\u2014";
    const d = new Date(t * 1000), now = new Date();
    if (d.toDateString() === now.toDateString()) return "Today " + d.toLocaleTimeString([], { timeStyle: "short" });
    if (d.toDateString() === new Date(now.getFullYear(), now.getMonth(), now.getDate() - 1).toDateString()) return "Yesterday";
    return d.toLocaleDateString([], d.getFullYear() === now.getFullYear() ? { month: "short", day: "numeric" } : { dateStyle: "medium" });
  };
  const qs = () => { const p = new URLSearchParams(); if (q.reason) p.set("reason", q.reason); if (q.folder) p.set("folder", q.folder); if (q.q) p.set("q", q.q); return p; };
  async function load() {
    const my = ++seq;
    csv.href = "/api/skipped.csv?" + qs();
    const p = qs(); p.set("page", q.page);
    let d; try { d = await getJSON("/api/skipped?" + p); } catch (e) { info.textContent = "Couldn't read the skip log."; return; }
    if (my !== seq) return;
    if (!d.rows.length && q.page > 1 && !d.capped) { q.page--; return load(); }   // the last row of a page was sent
    chips.replaceChildren(h("button", { class: "chip", type: "button", "aria-pressed": String(!q.reason), onclick: () => { q.reason = 0; q.page = 1; load(); } }, "All \u00b7 " + n0(d.all)),
      ...d.reasons.map(r => h("button", { class: "chip", type: "button", "aria-pressed": String(q.reason === r.reason), onclick: () => { q.reason = r.reason; q.page = 1; load(); } }, r.text + " \u00b7 " + n0(r.count))));
    folder.replaceChildren(h("option", { value: 0 }, "All folders"), d.folders.map(f => h("option", { value: f.id, selected: f.id === q.folder }, f.path)));
    body.replaceChildren(...d.rows.map(r => h("tr", {}, h("td", { class: "wrapany" }, h("div", { class: "strong" }, r.name), h("div", { class: "small mute2 path" }, r.where)), h("td", {}, pill(r.reason_text, rk(r.reason_text))), h("td", { class: "small wrapany" }, r.detail),
      h("td", {}, actions(r)), h("td", { class: "small", style: "white-space:nowrap" }, skipWhen(r.t)))));
    const from = d.total ? (q.page - 1) * d.page_size + 1 : 0, to = Math.min(d.total, q.page * d.page_size);
    info.textContent = d.capped ? "Paging stops after " + n0(d.max_rows) + " entries. Narrow the filter, search, or download the CSV to see the rest." : d.total ? "Showing " + n0(from) + "\u2013" + n0(to) + " of " + n0(d.total) : "Nothing skipped matches.";
    const last = Math.min(Math.ceil(d.total / d.page_size), Math.ceil(d.max_rows / d.page_size));
    pager.replaceChildren(...(last <= 1 ? [] : [h("button", { class: "act", type: "button", disabled: q.page <= 1, onclick: () => { q.page--; load(); } }, "Previous"),
      h("span", { class: "small mute2" }, "Page " + q.page + (last ? " of " + n0(last) : "")),
      h("button", { class: "act", type: "button", disabled: q.page >= last, onclick: () => { q.page++; load(); } }, "Next")]));
  }
  search.oninput = () => { clearTimeout(timer); timer = setTimeout(() => { q.q = search.value.trim(); q.page = 1; load(); }, 300); };
  folder.onchange = () => { q.folder = Number(folder.value); q.page = 1; load(); };
  panel.append(h("div", { class: "page" },
    pageHead("Skipped files", "Every photo and video FlickrSync decided not to upload, and why. This log is kept permanently.", csv),
    chips,
    h("div", { class: "addtop" }, h("div", { class: "fld", style: "flex:1 1 360px" }, h("label", { for: "skSearch" }, "Search by file name or folder"), search), h("div", { class: "fld" }, h("label", { for: "skFolder" }, "Folder"), folder)),
    said,
    h("div", { class: "card tcard" }, h("div", { class: "tablewrap" }, h("table", {}, h("thead", {}, h("tr", {}, [["File", "35%"], ["Reason"], ["Detail", "30%"], ["On Flickr"], ["When"]].map(([x, w]) => h("th", w ? { style: "width:" + w } : {}, x)))), body))),
    h("div", { class: "split" }, info, pager)));
  load();
  return () => {};
}

