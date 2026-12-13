// ---- Review: files that look like something already on Flickr (decisions #107 and #108)
const wall = t => t ? new Date(t * 1000).toISOString().slice(0, 19).replace("T", " ") : "";   // a wall-clock time has no time zone
const mb = b => b == null ? "" : (b >= 1048576 ? (b / 1048576).toFixed(1) + " MB" : Math.max(1, Math.round(b / 1024)) + " KB");
function fileMeta(x) {
  return [x.taken ? "Taken " + wall(x.taken) : "", x.width && x.height ? x.width + "\u00d7" + x.height : "", x.size != null ? mb(x.size) : "", x.format && x.deleted ? x.format : ""].filter(Boolean).join(" \u00b7 ");
}
// a folder and the part below it, with the folder's own kind of separator
function joinPath(folder, sub) {
  const sep = folder.includes("\\") ? "\\" : "/";
  return sub ? folder.replace(/[\\/]$/, "") + sep + sub : folder;
}
// what a candidate shares with the local file, and what differs (decision #220)
function why(x) {
  return h("div", { class: "small mute2" },
    x.same ? [h("b", {}, "Same:"), " " + x.same + ". "] : "",
    x.diff ? [h("b", {}, "Different:"), " " + x.diff + ". "] : "",
    x.note);
}
function mountReview(panel) {
  const q = { kind: "", loaded: 0 };   // loaded: how many pages are showing ("Show more" adds one)
  const msg = h("div", { class: "err small" });
  const head = h("div", { class: "phead" });
  const chips = h("div", { class: "chips", role: "group", "aria-label": "Filter" });
  const list = h("div", { class: "page" });
  const more = h("div", { class: "toolbar center small mute2" });
  panel.append(head, chips, msg, list, more);
  let counts = { all: 0, photo: 0, video: 0 };
  let running = false, again = false, seen = null;   // seen: the Overview's Review count when the list was last read
  const reload = async () => {   // show the pages loaded so far again from the start; one at a time
    if (running) { again = true; return; }
    running = true;
    try { do { again = false; await load(); } while (again); } finally { running = false; }
  };
  const load = async () => {
    seen = ((sec("overview") || {}).totals || {}).review;
    const pages = Math.max(1, q.loaded);
    const rows = [];
    let total = 0;
    for (let p = 1; p <= pages; p++) {
      let d;
      try { d = await getJSON("/api/review?" + (q.kind ? "kind=" + q.kind + "&" : "") + "page=" + p); } catch (e) { msg.textContent = "Couldn't read the Review list."; return; }
      counts = d.counts; total = d.total; rows.push(...d.rows);
      if (p >= Math.ceil(d.total / d.page_size)) { q.loaded = p; break; }
      q.loaded = p;
    }
    draw(rows, total);
    poll();
  };
  const loadMore = async () => { q.loaded += 1; await reload(); };
  const decide = async (path, body) => {
    msg.className = "err small"; msg.textContent = "";
    const r = await post(path, body);
    if (!r.ok) msg.textContent = r.body.error || "That didn't work (" + r.status + ")";
    await reload();
  };
  const bulk = async (path, text) => {
    if (!confirm(text)) return;
    msg.className = "err small"; msg.textContent = "";
    const r = await post(path, { kind: q.kind || undefined });
    if (!r.ok) { msg.textContent = r.body.error || "That didn't work (" + r.status + ")"; await reload(); return; }
    const b = r.body, bits = [n0(b.done) + " decided"];
    if (b.left_for_you) bits.push(n0(b.left_for_you) + " left for you to decide one by one (more than one possible match)");
    if (b.failed) bits.push(n0(b.failed) + " couldn't be decided just now");
    if (b.left) bits.push(n0(b.left) + " still waiting: press the button again");
    msg.textContent = bits.join(" \u00b7 ");
    msg.className = "small";
    await reload();
  };
  const thumb = (src, w, none, extra) => src ? h("img", { class: "thumb", src, alt: "", width: 96, height: 96, loading: "lazy", ...(extra || {}), onerror: ev => ev.target.replaceWith(h("div", { class: "noimg small mute" }, "No preview")) }) : h("div", { class: "noimg small mute" }, none);
  const sameBtn = (label, onclick) => h("button", { class: "act same", type: "button", onclick }, icon("check", 16), label);
  const cand = (x, f) => h("div", { class: "item" },
    thumb(x.thumb, 96, x.deleted ? "Deleted" : "No preview yet", { referrerpolicy: "no-referrer" }),
    h("div", { class: "ibody" },
      h("div", { class: "iline" }, h("b", {}, x.title || "(no title)"), x.deleted ? pill("Deleted from Flickr", "bad") : pill("On Flickr", "info")),
      h("div", { class: "small mute2" }, fileMeta(x)), why(x), x.uploaded ? h("div", { class: "small mute2" }, "Uploaded " + new Date(x.uploaded * 1000).toLocaleDateString([], { dateStyle: "medium" })) : ""),
    h("div", { class: "btns" },
      x.url ? h("a", { class: "btn", href: x.url, target: "_blank", rel: "noopener noreferrer" }, "Open on Flickr") : "",
      x.deleted ? "" : sameBtn("Same file, skip", () => decide("/api/review/same", { id: f.id, flickr_id: x.id }))));
  // the local photo, with its thumbnail and a button opening it full size in a new tab (decision #223)
  const fullLink = (f, attrs, ...kids) => h("a", { href: "/api/review/full?id=" + f.id, target: "_blank", rel: "noopener", title: "Open full size", ...attrs }, ...kids);
  const mine = f => {
    if (f.media !== "photo") return h("div", { class: "noimg small mute" }, "Video");
    const img = thumb("/api/review/preview?id=" + f.id, 96, "");
    return f.can_open ? fullLink(f, { "aria-label": "Open " + f.name + " full size" }, img) : img;
  };
  const fileCard = f => h("section", { class: "card rv" },
    h("div", { class: "head" }, h("h2", {}, f.name), h("span", { class: "sub path" }, joinPath(f.folder, f.sub))),
    h("p", { class: "small mute2" }, f.reason),
    h("div", { class: "list" },
      h("div", { class: "item" }, mine(f),
        h("div", { class: "ibody" }, h("div", { class: "iline" }, h("b", {}, f.name.replace(/\.[^.]+$/, "")), pill("On this computer")), h("div", { class: "small mute2" }, fileMeta(f))),
        f.can_open ? h("div", { class: "btns" }, fullLink(f, { class: "btn" }, "Open full size")) : ""),
      f.candidates.map(x => cand(x, f))),
    h("div", { class: "rvfoot" }, h("button", { class: "act primary", type: "button", onclick: () => decide("/api/review/upload", { id: f.id }) }, "Not a duplicate, upload it")));
  const draw = (rows, total) => {
    const n = n0(q.kind ? counts[q.kind] : counts.all);
    head.replaceChildren(h("div", {}, h("h1", {}, "Possible duplicates"),
      h("p", { class: "lead" }, "These files look like something already on Flickr, but FlickrSync couldn't confirm it. They stay on hold until you decide. Nothing on Flickr is changed either way.")),
      counts.all ? h("div", { class: "toolbar" },
        sameBtn("Mark all as already on Flickr", () => bulk("/api/review/same-all", "Mark every file that has exactly one possible match as already on Flickr?\nFiles with several possible matches are left for you.")),
        h("button", { class: "act primary", type: "button", onclick: () => bulk("/api/review/upload-all", "Upload all " + n + " of these anyway?\nThey will be uploaded as new photos and videos.") }, "Upload all " + n + " anyway")) : "");
    chips.replaceChildren(...[["", "All", counts.all], ["photo", "Photos", counts.photo], ["video", "Videos", counts.video]].map(([k, l, c]) =>
      h("button", { class: "chip", type: "button", "aria-pressed": String(q.kind === k), onclick: () => { q.kind = k; q.loaded = 1; reload(); } }, l + " · " + n0(c))));
    list.replaceChildren(...(rows.length ? rows.map(fileCard)
      : [h("div", { class: "card" }, h("p", { class: "mute2" }, counts.all ? "Nothing of this kind is waiting." : "Nothing is waiting in Review."))]));
    more.replaceChildren(rows.length ? "Showing " + n0(rows.length) + " of " + n0(total) + " " : "", rows.length < total ? h("button", { class: "act", type: "button", onclick: loadMore }, "Show more") : "");
  };
  q.loaded = 1;
  reload();
  return () => { const t = (sec("overview") || {}).totals || {}; if (t.review !== seen && !document.hidden) reload(); };
}

