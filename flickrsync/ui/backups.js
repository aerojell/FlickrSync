// ---- Backups (decision #110): schedule, the list with Restore, database sizes, Google Drive space, Recovery
const sz = b => b == null ? "\u2014" : b >= 1073741824 ? (b / 1073741824).toFixed(1) + " GB" : b >= 1048576 ? Math.round(b / 1048576) + " MB" : b >= 1024 ? Math.round(b / 1024) + " KB" : b + " B";
const SPACE = { ok: ["OK", "good"], low: ["Getting low", "warn"], almost_full: ["Almost full", "bad"], full: ["Full", "bad"] };
const SPACE_MEANS = {   // what the warning notice on the Drive card says under its first line
  low: "Under 5 GB or 10% of your storage is free. If it drops under 1 GB, FlickrSync pauses its weekly Google Drive copy and new-computer packages, and keeps backing up on this computer.",
  almost_full: "The weekly Google Drive copy and new-computer packages are paused. Backups on this computer continue.",
  full: "Google Drive can\u2019t save FlickrSync\u2019s shared files, so uploads are paused until space is freed."
};
const HOLDS = { backups: "Weekly backup copies from your computers", shared: "Upload history, library snapshot, heartbeats, claims, decisions, settings, drives", export: "One-time new-computer packages", "drive-index": "File lists of external drives" };
function mountBackups(panel) {
  const msg = h("div", { class: "err small" });
  const body = h("div", { class: "page" });
  panel.append(msg, body);
  let data = null, loadedAt = 0, confirming = null, busy = false;
  const say = (t, ok) => { msg.className = ok ? "small" : "err small"; msg.textContent = t || ""; };
  const load = async () => {
    try { data = await getJSON("/api/backups"); loadedAt = Date.now(); draw(); } catch (e) { say("Couldn't read the backups."); }
  };
  const run = async (path, b, okText) => {
    if (busy) return;
    busy = true; say("");
    const r = await post(path, b || {});
    busy = false;
    if (!r.ok) say(r.body.error || "That didn't work (" + r.status + ")"); else if (okText) say(okText, true);
    await load();
    return r;
  };
  const restore = async name => {
    const r = await run("/api/backups/restore", { backup: name });
    if (r && r.ok) { confirming = null; data.restore_pending = name; draw(); say("FlickrSync is closing to restore the backup and will start again by itself. This page reconnects when it is back.", true); }
  };
  const line = (...k) => h("div", { class: "small" }, ...k);
  const clock = t => new Date(t * 1000).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
  const dayWord = t => { const d = new Date(t * 1000), n = new Date(); return d.toDateString() === n.toDateString() ? "today" : d.toDateString() === new Date(n - 86400000).toDateString() ? "yesterday" : day(t); };
  const dayTime = t => { const w = dayWord(t); return w === "today" || w === "yesterday" ? w[0].toUpperCase() + w.slice(1) + " " + clock(t) : when(t); };
  const tile = (label, big, small, extra) => h("div", { class: "tile" }, h("span", { class: "tlabel" }, label), h("span", { class: "tbig" }, big), h("span", { class: "small mute" }, small), extra || "");
  const opened = {};   // which folded sections the user has opened; kept when the tab redraws
  const folded = (title, ...k) => {
    const d = h("details", { class: "fold" }, h("summary", {}, title), ...k);
    d.open = !!opened[title];
    d.addEventListener("toggle", () => { opened[title] = d.open; });
    return d;
  };
  const meter = (v, max, label) => {
    const pct = Math.min(100, Math.round(100 * v / max));
    return h("div", { class: "meter", role: "img", "aria-label": label + " " + pct + "% of its budget" }, h("i", { class: pct >= 90 ? "hot" : "", style: "width:" + pct + "%" }));
  };
  const storageCard = (s, d) => {
    const l = s.local;
    const row = (name, now, budget, note) => h("tr", {}, h("th", { scope: "row" }, name, note ? h("div", { class: "small mute" }, note) : ""),
      h("td", { class: "num strong" }, sz(now)), h("td", { class: "num mute" }, budget ? sz(budget) : "no limit"), h("td", {}, budget ? meter(now, budget, name) : ""));
    const sub = (name, now) => h("tr", { class: "sub" }, h("th", { scope: "row" }, name), h("td", { class: "num" }, "about " + sz(now)), h("td", {}), h("td", {}));
    const free = x => x.free_percent ? x.free_percent + "% of " + x.name : "";
    const frees = [free(s.state), free(s.catalog)].filter(Boolean);
    return h("div", { class: "card" }, h("div", { class: "split" }, h("h2", {}, "Storage on this computer"), h("span", { class: "mute small path" }, "%APPDATA%\\FlickrSync")),
      h("div", { class: "tablewrap" }, h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, "What"), h("th", { class: "num" }, "Size now"), h("th", { class: "num" }, "Budget"), h("th", {}, "Share of budget"))),
        h("tbody", {},
          row(s.state.name, s.state.bytes, s.state.budget, "Everything only this computer knows"), ...s.state.tables.map(t => sub(t.label, t.bytes)),
          row(s.catalog.name, s.catalog.bytes, s.catalog.budget, "The Flickr library list; can be rebuilt"), ...s.catalog.tables.map(t => sub(t.label, t.bytes)),
          row("Backups", l.backups, l.backups_cap, "Your limit"), row("HEIC support", l.heic, 0), row("Logs", l.logs, 0),
          row("Everything else", l.other + Math.max(0, l.databases - s.state.bytes - s.catalog.bytes), 0),
          h("tr", { class: "total" }, h("th", { scope: "row" }, "Total"), h("td", { class: "num strong" }, sz(l.total)), h("td", { class: "num strong" }, sz(l.limit)), h("td", {}, meter(l.total, l.limit, "Total"))))),
      ),
      h("p", { class: "mute small" }, "Budgets are FlickrSync's own design limits for its files; its tests fail if they are exceeded. Sizes marked \u201cabout\u201d are estimates." + (frees.length ? " Free space inside the files: " + frees.join(", ") + "." : "")));
  };
  const backupList = d => {
    const rows = d.list.map(b => {
      const asking = confirming === b.name;
      return h("tr", {},
        h("td", {}, dayTime(b.t)), h("td", {}, b.kind), h("td", {}, b.where), h("td", {}, sz(b.size)), h("td", {}, b.check === "verified" ? "\u2713 Verified" : "\u2014"),
        h("td", {}, b.restorable ? (asking ? h("div", { class: "stk" },
          h("div", { class: "small" }, "Restore this backup? FlickrSync will close, put it back and start again. Your current database is kept aside, not deleted. Uploads wait until it has caught up."),
          h("div", { class: "toolbar" }, h("button", { class: "act primary", type: "button", disabled: busy || !!d.restore_pending, onclick: () => restore(b.name) }, "Restore and restart"),
            h("button", { class: "act", type: "button", onclick: () => { confirming = null; draw(); } }, "Cancel")))
          : h("button", { class: "act", type: "button", disabled: !!d.restore_pending, onclick: () => { confirming = b.name; draw(); } }, "Restore\u2026")) : ""));
    });
    return h("div", { class: "tablewrap" }, h("table", { class: "mid" }, h("thead", {}, h("tr", {}, ["Taken", "Kind", "Where", "Size", "Check", ""].map(t => h("th", {}, t)))),
      h("tbody", {}, rows.length ? rows : h("tr", {}, h("td", { colspan: 6, class: "mute" }, "No backups yet.")))));
  };
  const spaceCard = sp => {
    if (!sp) return h("div", { class: "card" }, h("h2", {}, "Google Drive space"), h("p", { class: "mute" }, "Google Drive isn't set up yet. Setup (or Settings) asks for its location."));
    const [txt, kind] = SPACE[sp.level] || [sp.level, ""];
    const a = sp.account, f = sp.flickrsync;
    const parts = a.total ? [["Other things in your Google account", a.other, "other"], ["FlickrSync", f.total, "mine"], ["Free", a.free, "free"]] : [];
    const notice = sp.level === "ok" || !SPACE_MEANS[sp.level] ? "" : h("div", { class: "banner " + (kind === "bad" ? "bad" : "warn") },
      h("div", { class: "strong" }, sp.level === "full" ? "Google Drive is full" : sz(a.free) + " free in your Google account"), h("div", { class: "small" }, SPACE_MEANS[sp.level]),
      sp.note ? h("div", { class: "small" }, sp.note) : "");
    return h("div", { class: "card" }, h("h2", {}, "Google Drive space ", pill(txt, kind)),
      h("p", { class: "mute small" }, sp.checked ? "Checked " + ago(sp.checked) : "Not checked yet"),
      notice,
      a.total ? h("div", {}, h("p", {}, h("strong", {}, sz(a.free) + " free"), " of " + sz(a.total) + " in your Google account"),
        h("div", { class: "stack" }, ...parts.map(([l, v, c]) => h("i", { class: c, title: l + " " + sz(v), style: "width:" + Math.max(0.5, 100 * v / a.total) + "%" }))),
        h("div", { class: "key small mute" }, ...parts.map(([l, v, c]) => h("span", {}, h("i", { class: c, "aria-hidden": "true" }), l + " \u00b7 " + sz(v))))) : h("p", { class: "mute" }, "The free space on the Google Drive volume can't be read right now."),
      sp.note && !notice ? h("p", { class: "small mute" }, sp.note) : "",
      h("div", { class: "tablewrap" }, h("table", {}, h("thead", {}, h("tr", {}, ["FlickrSync folder", "Holds", "Size"].map(t => h("th", { class: t === "Size" ? "num" : "" }, t)))),
        h("tbody", {}, ...Object.entries(f.by_folder || {}).map(([k, v]) => h("tr", {}, h("td", { class: "path", style: "white-space:nowrap" }, k + "\\"), h("td", { class: "mute" }, HOLDS[k] || ""), h("td", { class: "num" }, sz(v)))),
          h("tr", {}, h("td", {}, h("strong", {}, "Total")), h("td", { class: "mute" }, "This computer\u2019s own share: " + sz(f.mine)), h("td", { class: "num" }, sz(f.total)))))),
      sp.weekly_growth != null ? h("p", { class: "small mute" }, "FlickrSync's use grows about " + sz(Math.max(0, sp.weekly_growth)) + " a week.") : "",
      h("p", { class: "small mute" }, "Only file sizes are counted; Google keeps replaced versions for up to 30 days. FlickrSync never deletes anything to make room, apart from its own old backups."),
      folded("What the warnings mean", h("div", { class: "small" }, h("div", {}, pill("OK", "good"), " at least 5 GB and 10% of your storage free."), h("div", {}, pill("Getting low", "warn"), " under 5 GB or 10% free. Shown here and on Overview."),
        h("div", {}, pill("Almost full", "bad"), " under 1 GB free. The weekly Google Drive copy and new-computer packages pause; backups on this computer continue."), h("div", {}, pill("Full", "bad"), " Google Drive can't save FlickrSync's shared files, so uploads pause until space is freed."))),
      h("div", { class: "toolbar" }, h("button", { class: "act pair", type: "button", disabled: busy, onclick: () => run("/api/backups/space-check") }, sp.checking ? "Checking\u2026" : "Check now"),
        h("a", { class: "btn pair", href: sp.manage_url, target: "_blank", rel: "noopener noreferrer" }, "Manage Google storage")));
  };
  const recoveryCard = rc => {
    const box = (label, big, ...k) => h("div", { class: "tile" }, h("span", { class: "tlabel" }, label), h("span", { class: "strong" }, big), ...k);
    const note = t => h("span", { class: "small mute" }, t);
    const some = rc.banner || rc.notes.length;
    return h("div", { class: "card" }, h("h2", {}, "Recovery"), h("div", { class: "tiles" },
      box("Last start-up check", rc.pending.length ? "Recovering from a backup\u2026" : h("span", { class: "okc" }, "\u2713 Databases and settings healthy"), rc.checked_t ? note(dayTime(rc.checked_t)) : ""),
      some ? box("Automatic recoveries", rc.banner || "Needs a look", ...rc.notes.map(note),
          h("div", { class: "toolbar" }, h("button", { class: "act", type: "button", onclick: () => run("/api/backups/dismiss-recovery") }, "Dismiss")))
        : box("Automatic recoveries", "None needed so far", note("If one happens, it\u2019s listed here with what was restored and replayed.")),
      box("Rebuilding this computer?", "Restore from a backup", note("On the new install, Setup offers \u201cRestore this computer from a backup\u201d, including from the Google Drive copy."))));
  };
  const draw = () => {
    const d = data;
    if (!d) return;
    const st = d.status, ret = d.retention, dc = d.drive_copy, rc = d.recovery;
    const tr = st.test_restore;
    body.replaceChildren(
      d.restore_pending ? h("div", { class: "banner warn" }, "A restore of " + d.restore_pending + " is on its way. FlickrSync is closing and will start again by itself.") : "",
      st.problem ? h("div", { class: "banner bad" }, st.problem) : "",
      pageHead("Backups", "FlickrSync backs up its databases and settings so it can recover by itself from a crash or a damaged file. Your photos and videos aren\u2019t part of this; they\u2019re never changed.",
        h("button", { class: "act primary", type: "button", disabled: busy, onclick: () => run("/api/backups/now", {}, "Backed up.") }, "Back up now"),
        h("button", { class: "act", type: "button", onclick: () => run("/api/backups/open-folder") }, "Open backups folder")),
      h("div", { class: "card" },
        h("div", { class: "tiles" },
          tile("Last backup", st.last ? clock(st.last.t) : "None yet", st.last ? h("span", { class: "okc" }, "\u2713 Verified \u00b7 " + dayWord(st.last.t)) : "Press Back up now"),
          tile("Next backup", st.next ? clock(st.next) : "Due now", "Every " + d.interval + (d.interval === 1 ? " hour" : " hours") + ", only if something changed"),
          tile("Backups stored", sz(st.bytes), "of your " + sz(ret.cap_mb * 1048576) + " limit", meter(st.bytes, ret.cap_mb * 1048576, "Backups"))),
        h("div", { class: "opts" },
          h("div", {}, h("div", { class: "strong small", id: "bkEvery" }, "Back up every"),
            h("div", { class: "chips", role: "group", "aria-labelledby": "bkEvery" }, ...d.intervals.map(hh => h("button", { class: "chip", type: "button", "aria-pressed": String(d.interval === hh), onclick: () => run("/api/backups/settings", { hours: hh }) }, hh + (hh === 1 ? " hour" : " hours"))))),
          h("label", { class: "check" }, h("input", { type: "checkbox", checked: d.to_drive, onchange: ev => run("/api/backups/settings", { to_drive: ev.target.checked }) }),
            h("span", {}, h("span", { class: "strong" }, "Weekly copy to Google Drive"), h("br"),
              h("span", { class: "mute small" }, d.to_drive && dc ? (dc.last ? "Last copy " + when(dc.last) + " \u00b7 " + dc.count + " kept" : "No copy yet") + (dc.last_error ? " \u00b7 problem: " + dc.last_error : "") : d.to_drive ? "" : "Off")))),
        backupList(d),
        folded("How backups work", h("ul", { class: "small mute" },
          h("li", {}, "Each backup holds the database (file index, Flickr library, Review decisions, skip log, statistics) and your settings. Photos and videos are never part of it or changed."),
          h("li", {}, "If the database is ever damaged, FlickrSync restores the newest good backup by itself when it starts, then replays its upload ledger so nothing is uploaded twice."),
          h("li", {}, "It keeps " + ret.recent + " recent, " + ret.daily + " daily and " + ret.weekly + " weekly backups. Only the " + ret.with_catalog + " newest include the library list. The " + ret.protect + " newest good ones are never removed."),
          h("li", {}, "A backup is skipped when nothing has changed. On battery it waits until plugged in, unless the last one is over 6 hours old. It always runs on shutdown, before updates and before an import. The interval is a shared setting."),
          h("li", {}, "The Google Drive copy leaves out your Flickr login; you reconnect in Setup after restoring from it."),
          h("li", {}, "Restoring keeps the current database aside, never deletes it. " + (tr ? (tr.ok ? "The last test restore passed " + ago(tr.t) + "." : "The last test restore failed: " + (tr.why || "")) : "A test restore runs about once a week.")))),
      ),
      storageCard(d.sizes, d),
      spaceCard(d.space),
      recoveryCard(rc));
  };
  load();
  return () => { if (!document.hidden && !busy && Date.now() - loadedAt > (data && data.space && data.space.checking ? 2000 : 20000)) load(); };
}

