// ---- Overview
const TILES = [["uploaded", "Uploaded", "accent"], ["on_flickr", "Already on Flickr", "good"], ["skipped", "Skipped", "warn"], ["review", "In Review", "rev"], ["waiting", "Waiting", ""], ["problems", "Problems", "bad"]];
const files = n => n0(n) + (n === 1 ? " file" : " files");
// a computer's finish: a date, or for this computer the uploading time or the files left when a date would mislead (decision #302)
function finishText(c, lead) {
  if (c.finish_t) return lead + when(c.finish_t);
  if (c.upload_s != null) return (c.upload_s < 90 ? "Under a minute" : "About " + dur(c.upload_s)) + " of uploading left";
  return c.left_n ? files(c.left_n) + " left \u00b7 no finish time yet" : "";
}
function estimateCard(e) {
  const card = h("div", { class: "card" }, h("h2", {}, "Estimated time to finish on this computer"));
  if (!e) return card.append(h("p", { class: "mute" }, "Not worked out yet.")), card;
  if (e.state === "nothing_left") return card.append(h("p", {}, "Nothing is left to upload.")), card;
  const days = Math.round(e.history_s / 86400 * 10) / 10;
  card.append(h("p", { class: "mute2 small" }, "Based on " + days + (days === 1 ? " day" : " days") + " of history, " + n0(e.uploads_7d) + " uploads in the last 7 days."));
  if (e.state === "estimating") card.append(h("p", {}, files(e.left_n) + " left. A finish time shows after 20 uploads in a week and an hour of uploading."));
  else if (e.short) card.append(h("div", { class: "num", style: "font-size:34px;line-height:1.2" }, e.active_s < 90 ? "Under a minute" : "About " + dur(e.active_s)),
    h("p", {}, "of uploading, while this computer is on. " + files(e.left_n) + " left."));
  else {
    card.append(h("div", { class: "num", style: "font-size:34px;line-height:1.2" }, e.wall_s < 90 ? "Under a minute" : "About " + dur(e.wall_s)));
    if (e.finish_t) card.append(h("p", {}, "Done around " + when(e.finish_t) + (e.range_s ? " (likely between " + when(e.finish_t - e.wall_s + e.range_s[0]) + " and " + when(e.finish_t - e.wall_s + e.range_s[1]) + ")" : "")));
  }
  card.append(h("p", { class: "small" }, n0(e.uploaded_total) + " uploaded so far, about " + n0(Math.round(e.expected_uploads)) + " more expected from " + n0(e.left_n) + " files left to check."));
  if (e.api_limited) card.append(h("p", { class: "small" }, "Uploads are limited by the hourly Flickr call allowance."));
  for (const o of e.offline || []) card.append(h("p", { class: "small mute2" }, n0(o.left_n) + " files on ", h("span", { class: "ptext" }, o.path), " (unplugged) are not counted."));
  if (e.review_n) card.append(h("p", { class: "small mute2" }, n0(e.review_n) + " files are waiting for you in Review."));
  return card;
}
function computersCard(ov) {
  const card = h("div", { class: "card" });
  const sh = ov.shared || {}, space = (sec("lists") || {}).space;
  const SPACE_TEXT = { low: "Google Drive space getting low", almost_full: "Google Drive space almost full", full: "Google Drive is full" };
  card.append(h("div", { class: "iline" }, h("h2", {}, "Computers"),
    sh.reachable ? pill("Shared folder reachable" + (sh.synced_t ? " \u00b7 synced " + ago(sh.synced_t) : ""), "good") : pill("Shared folder not reachable", "warn"),
    sh.path ? h("span", { class: "small mute2 ptext" }, sh.path) : "",
    space ? h("button", { class: "linkbtn small warntext", type: "button", onclick: () => setTab("Backups") }, SPACE_TEXT[space.level] + (space.free != null ? " \u00b7 " + sz(space.free) + " free" : "")) : ""));
  const cs = ov.computers || [];
  const mk = c => h("div", { class: "tile" },
    h("div", { class: "iline" }, icon("monitor"), h("strong", {}, c.name), c.me ? h("span", { class: "small mute2" }, "this computer") : "", h("span", { class: "spacer" }), pill(c.online ? c.status : "offline", c.online ? (c.status === "running" ? "good" : "") : "warn")),
    h("div", { class: "small mute" }, (c.me ? "" : "Last seen " + ago(c.last_seen_t) + " · ") + "Version " + c.version + (c.version !== (sec("app") || {}).version ? " (different)" : "")),
    h("div", { class: "small" }, "API calls this hour: " + n0(c.calls_hour) + " of " + n0(c.allowance)),
    c.parallel_now ? h("div", { class: "tiny okc" }, nowText(c.parallel_now)) : "",
    finishText(c, "") ? h("div", { class: "small" }, finishText(c, "Finish about ")) : "");
  if (cs.length <= 4) card.append(h("div", { class: "grid wide" }, cs.map(mk)));
  else card.append(h("div", { class: "tablewrap" }, h("table", {}, h("thead", {}, h("tr", {}, ["Computer", "Status", "Last seen", "API calls", "Version", "Finish"].map(x => h("th", {}, x)))),
    h("tbody", {}, cs.map(c => h("tr", {}, h("td", {}, c.name + (c.me ? " (this one)" : "")), h("td", {}, c.online ? c.status : "offline", c.parallel_now ? h("div", { class: "tiny okc" }, nowText(c.parallel_now)) : ""), h("td", {}, c.me ? "now" : ago(c.last_seen_t)),
      h("td", {}, n0(c.calls_hour) + " / " + n0(c.allowance)), h("td", {}, c.version), h("td", {}, finishText(c, "") || "—")))))));
  return card;
}
function listCard(title, kids, extra) { return h("div", { class: "card" }, h("div", { class: "split" }, h("h2", {}, title), extra || ""), kids.length ? kids : h("p", { class: "mute2" }, "Nothing yet.")); }
// one line: each offline, scanning or uploading folder by its path (at most six, then how many more), then how many wait for Review
function folderNotes(fs) {
  const notes = (fs.attention || []).map(a => [h("span", { class: "ptext" }, a.path), " is " + (a.state === "uploading" ? "uploading (" + a.percent + "%)" : a.state)]);
  if (fs.more) notes.push(["and " + fs.more + " more"]);
  const r = fs.review || {}, n = (r.once || 0) + (r.watched || 0);
  if (n) notes.push([n + (!r.watched ? " upload-once folder" : !r.once ? " watched folder" : " folder") + (n === 1 ? " is" : "s are") + " waiting for Review"]);
  return notes.length ? h("div", { class: "small mute2" }, notes.flatMap((x, i) => i ? [" \u00b7 ", ...x] : x)) : "";
}
function mountOverview(panel) {
  const root = h("div", { class: "page" }); panel.append(root);
  return () => {
    const ov = sec("overview"), lists = sec("lists") || {}; if (!ov) return;
    const lib = ov.library || {}, t = ov.totals || {};
    const kids = [];
    kids.push(h("div", { class: "card info" }, h("span", { class: "itile" }, icon("stack")),
      h("div", { class: "grow" }, h("div", { class: "strong" }, lib.ready ? "Flickr library: " + n0(lib.photos) + " photos and videos indexed" : "Flickr library: not read yet"),
        h("div", { class: "small mute2" }, lib.ready ? "Last change " + ago(lib.changed_t) + " · full re-read " + ago(lib.full_read_t) + " · used for duplicate checks, no API calls per file" : "FlickrSync reads your whole library once, then keeps it up to date.")),
      h("span", { class: "quiet" }, icon("shield", 14), "Existing items on Flickr are never changed")));
    kids.push(h("div", { class: "grid" }, TILES.map(([k, l, c]) => h("div", { class: "tile" }, h("div", { class: "lbl" }, h("i", { class: c }), l), h("div", { class: "num" }, n0(t[k]))))));
    kids.push(estimateCard(ov.estimate));
    kids.push(computersCard(ov));
    const fs = ov.folders_summary || {};
    kids.push(h("div", { class: "card info" }, h("span", { class: "itile" }, icon("folder")),
      h("div", { class: "grow" }, h("div", { class: "strong" }, fs.watched + " watched folder" + (fs.watched === 1 ? "" : "s") + " · " + fs.once + " upload-once folder" + (fs.once === 1 ? "" : "s")),
        folderNotes(fs)),
      h("button", { class: "linkbtn", type: "button", style: "font-size:15px", onclick: () => setTab("Folders") }, "Manage folders")));
    const recent = listCard("Recent uploads", (lists.recent || []).map(r => h("div", { class: "row" }, h("span", { class: "ok" }, icon("check")), h("div", { class: "grow" }, h("div", {}, h("span", { class: "strong" }, r.name), r.note ? h("span", { class: "small mute2" }, " " + r.note) : ""), h("div", { class: "small mute2 ptext" }, r.folder)), h("span", { class: "small mute2" }, ago(r.t)), r.url ? h("a", { class: "btn sm", href: r.url, target: "_blank", rel: "noopener noreferrer" }, "View on Flickr") : "")));
    const pr = lists.problems || { files: [], jobs: [] };
    const pkids = pr.files.map(p => h("div", { class: "prob" }, h("div", { class: "strong" }, p.name), h("div", { class: "small ptext" }, p.folder), h("div", { class: "small" }, p.message || "Couldn't be uploaded"),
      p.interrupted ? h("div", { class: "toolbar" }, h("div", { class: "small" }, "Flickr's answer was lost, so FlickrSync can't tell if this one arrived."),
        h("button", { class: "act sm", type: "button", onclick: () => act("/api/problems/interrupted", { id: p.id, on_flickr: true }) }, "It's on Flickr"),
        h("button", { class: "act sm", type: "button", onclick: () => act("/api/problems/interrupted", { id: p.id, on_flickr: false }) }, "Upload again"))
        : h("div", { class: "toolbar" }, h("button", { class: "act sm", type: "button", onclick: () => act("/api/retry", { id: p.id }) }, "Retry"))))
      .concat(pr.jobs.map(j => h("div", { class: "prob" }, h("div", { class: "strong" }, "Background job: " + j.name), h("div", { class: "small" }, j.message))));
    const problems = listCard("Problems", pkids, pr.files.length ? h("button", { class: "act", type: "button", onclick: () => act("/api/retry", {}) }, "Retry all") : "");
    const activity = listCard("Activity", (lists.activity || []).map(a => h("div", { class: "act-row" }, h("span", { class: "t" }, when(a.t)), h("span", { class: a.level === "error" ? "err" : "" }, a.text))));
    kids.push(h("div", { class: "cols" }, h("div", {}, recent), h("div", {}, problems, activity)));
    root.replaceChildren(...kids);
  };
}

