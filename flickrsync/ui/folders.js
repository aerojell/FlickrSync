// ---- Folders
const FSTATE = { online: ["Online", "good"], scanning: ["Scanning", "warn"], offline: ["Offline", "warn"], uploading: ["Uploading", "info"], review: ["Waiting for Review", "rev"], completed: ["Completed", "good"] };
function mountFolders(panel) {
  // There is no path text box: Browse opens the computer's own folder window (decisions #104 and #105).
  let chosen = "", latest = null;
  const editing = new Map();  // folder id -> its open "Edit tags" text box (rows are redrawn every few seconds)
  const shown = h("span", { class: "path mute" }, "No folder chosen yet");
  const msg = h("span", { class: "err small" });
  const radio = (v, text, on) => h("label", {}, h("input", { type: "radio", name: "addMode", value: v, checked: on, onchange: () => place() }), text);
  const modeBox = h("fieldset", {}, h("legend", {}, "How"), h("div", { class: "seg" }, radio("watched", "Watch", true), radio("once", "Upload once", false)));
  const mode = { get value() { return modeBox.querySelector("input:checked").value; } };
  const tagsIn = h("input", { type: "text", id: "addTags", class: "wide", placeholder: "e.g. wedding, 2016" });
  const parseTags = text => { const out = []; for (const t of String(text).split(",").map(x => x.trim()).filter(x => x)) if (!out.includes(t)) out.push(t); return out; };
  const beside = h("span"), below = h("div", { class: "below" });
  const tagsBox = h("div", { hidden: true, class: "tagsbox" }, h("label", { for: "addTags" }, "Tags for this folder's uploads ", h("span", { class: "mute", style: "font-weight:400" }, "(optional)")), tagsIn,
    h("div", { class: "tiny mute" }, "Comma separated. For a folder on an external drive, your other computers get the same tags."));
  function place() {  // Upload once: the tags box under the Browse note, then Add folder below it; Watch: Add folder beside the choice
    const once = mode.value === "once";
    tagsBox.hidden = !once; below.replaceChildren(); beside.replaceChildren();
    (once ? below : beside).append(add);
  }
  const add = h("button", { class: "act primary", type: "button", disabled: true, onclick: async () => {
    msg.textContent = ""; add.disabled = true;
    const once = mode.value === "once";
    const r = await post("/api/folders/add", { path: chosen, mode: mode.value, tags: once ? parseTags(tagsIn.value) : [] });
    if (r.ok) { chosen = ""; tagsIn.value = ""; shown.textContent = "No folder chosen yet"; shown.className = "path mute"; poll(); } else { add.disabled = false; msg.textContent = r.body.error || "That folder couldn't be added."; }
  } }, "Add folder");
  const browse = h("button", { class: "act", type: "button", onclick: async () => {
    msg.textContent = ""; browse.disabled = true; browse.textContent = "Waiting for the folder window…";
    let r;
    try { r = await post("/api/folders/browse"); } catch (e) { r = { ok: false, body: { error: "FlickrSync didn't answer. Check that it is still running, then press Browse again." } }; }
    browse.disabled = false; browse.textContent = "Browse…";
    if (r.ok && r.body.path) { chosen = r.body.path; shown.textContent = chosen; shown.className = "path"; add.disabled = false; }
    else if (!r.ok) msg.textContent = r.body.error || "The folder window couldn't be opened.";
  } }, "Browse…");
  const recheck = h("button", { class: "act", type: "button", onclick: async () => { await post("/api/folders/picker-check"); poll(); } }, "Check again");
  const note = h("div", { class: "stk small" }, h("div", {}, "FlickrSync can't show a folder window on this computer, so folders can't be added yet. On Ubuntu or Debian, run ",
    h("code", {}, "sudo apt install python3-tk"), ", then check again. Folders already added keep uploading."), h("div", { class: "toolbar" }, recheck));
  const noScreen = h("div", { class: "stk small" }, h("h2", {}, "Add a folder or drive"), h("div", {}, "There's no screen to show the folder window on (no desktop session). To add a folder, close FlickrSync and run this in a terminal:"),
    h("div", {}, h("code", {}, "python3 run.py --add-folder /home/you/Pictures")),
    h("div", {}, "Add ", h("code", {}, "--once"), " to upload it once, and ", h("code", {}, "--tags \"holiday, 2019\""), " with it for tags. Folders already added keep uploading."));
  const picker = h("div", { class: "stk" });
  const lists = h("div", { class: "page" });
  const known = h("div", { class: "page" });
  const addTop = h("div", { class: "addtop" });
  const browseNote = h("div", { class: "tiny mute" }, "Browse opens your computer's own folder window. It only picks the folder: you still choose Watch or Upload once and press Add folder.");
  panel.append(h("div", { class: "fp" },
    h("div", {}, h("h1", {}, "Folders"),
      h("p", { class: "mute lead" }, "Watched folders are checked continuously. Upload-once folders are uploaded a single time and then left alone, which suits archives and old backups.")),
    known, h("section", { class: "card", "aria-label": "Add a folder" }, picker, msg), lists,
    h("p", { class: "mute tiny", style: "margin:0" }, "Removing a folder only stops FlickrSync looking at it. Nothing on your computer or on Flickr is deleted. Tags are added only to files uploaded from now on; photos already on Flickr are never changed.")));
  const remove = f => { if (confirm("Stop looking at " + f.path + "?\nNothing on your computer or on Flickr is deleted.")) act("/api/folders/remove", { id: f.id }); };
  // Folders your other computers have on external drives; nothing is added until you choose (decision #171)
  const drawKnown = () => {
    const rows = sec("drives") || [];
    const about = r => [
      r.mode === "watched" ? "Watched on " + r.computers.join(", ")
        : "Upload once on " + r.computers.join(", ") + (r.completed_t ? " \u00b7 completed " + day(r.completed_t) + " \u00b7 stays Completed here" : ""),
      r.tags.length ? "tags: " + r.tags.join(", ") + " (change them later with Edit tags)" : "",
      r.indexed ? "its file index is shared, so the first scan here is quick" : ""].filter(Boolean).join(" \u00b7 ");
    const rowOf = r => h("div", { class: "item" }, icon("drive"),
      h("div", { class: "ibody" }, h("div", { class: "iline" },
        h("b", { style: "word-break:break-all" }, r.folder + " (drive " + (r.label || "without a name") + ")"),
        r.state === "disconnected" ? pill("Disconnected", "warn") : pill("Connected", "good")),
        h("div", { class: "small mute" }, about(r))),
      h("div", { class: "btns" },
        r.state === "connected" ? h("button", { class: "act", type: "button", onclick: () => act("/api/drives/add", { vol: r.vol, path: r.path }, poll) }, r.mode === "watched" ? "Add as watched" : "Add as upload once")
          : h("span", { class: "small warntext" }, r.state === "missing" ? "Folder not found on this drive" : "Offered when the drive is connected"),
        h("button", { class: "act", type: "button", onclick: () => act("/api/drives/dismiss", { vol: r.vol, path: r.path }, poll) }, "Dismiss")));
    known.hidden = !rows.length;
    known.replaceChildren(...(rows.length ? [h("section", { class: "card" }, h("div", { class: "head" }, h("h2", {}, "Known drives from your other computers"),
      h("span", { class: "sub" }, "Shared automatically between computers. Drives are recognised by the drive itself, not its letter. Nothing is added until you choose.")),
      h("div", { class: "list" }, rows.map(rowOf)))] : []));
  };
  const draw = force => {
    const fs = latest; if (!fs) return;
    if (editing.size && !force) return;  // never redraw under a text box someone is typing in
    const ok = !sec("app") || sec("app").picker !== false;
    addTop.replaceChildren(h("div", { class: "pick" }, h("h2", {}, "Add a folder or drive"), h("div", { class: "pickrow" }, browse, shown)), modeBox, beside);
    picker.replaceChildren(...(ok ? [addTop, browseNote, tagsBox, below] : [sec("app").no_screen ? noScreen : note]));
    place();
    const detail = f => n0(f.files) + " files \u00b7 " + n0(f.uploaded) + " uploaded \u00b7 " + n0(f.on_flickr) + " already on Flickr \u00b7 " + n0(f.skipped) + " skipped" + (f.review ? " \u00b7 " + n0(f.review) + " in Review" : "") + (f.problems ? " \u00b7 " + n0(f.problems) + " problems" : "");
    const drive = p => /^[A-Za-z]:/.test(p) ? p.slice(0, 2) : p;  // J:\\Photos -> J:
    const away = f => f.blocked ? "The drive is at " + drive(f.blocked) + " now, but " + f.blocked + " is already added here, so nothing was moved \u00b7 remove one of the two"
      : "Drive not connected" + (f.waiting ? " \u00b7 " + n0(f.waiting) + " files waiting \u00b7 they upload when you plug it in (checked every minute)" : "") + (f.mode === "once" ? "; Rescan checks now" : "");
    // a tag another computer added is green and bold; one it removed stays in the list, struck through (decision #112)
    const tagLine = f => {
      const news = f.tags_news, added = news ? news.added : [];
      const chips = f.tags.map(t => h("span", { class: "tag" + (added.includes(t) ? " add" : "") }, t)).concat(news ? news.removed.map(t => h("span", { class: "tag gone" }, t)) : []);
      const open = editing.get(f.id);
      return [h("div", { class: "tags" }, "Tags for new uploads:", chips.length ? chips : h("span", { class: "mute" }, "none"),
        f.tags_shared ? "" : h("span", { class: "tiny mute" }, "This computer only (not on a plugged-in external drive)"),
        h("button", { class: "linkbtn", type: "button", onclick: () => { editing.set(f.id, h("input", { type: "text", id: "editTags" + f.id, style: "flex:1 1 240px", "aria-label": "Tags for " + f.path, value: f.tags.join(", ") })); draw(true); } }, "Edit tags")),
        news ? h("div", { class: "news" }, "Changed on " + news.by + ", " + day(news.t) + ": " + [news.added.length ? news.added.join(", ") + " added" : "", news.removed.length ? news.removed.join(", ") + " removed (struck through)" : ""].filter(Boolean).join(", ") + ". Shown for 7 days or until you press ",
          h("button", { class: "linkbtn inline", type: "button", onclick: () => act("/api/folders/tags-seen", { id: f.id }) }, "Got it")) : "",
        f.moved ? h("div", { class: "news" }, "Moved from " + drive(f.moved.from) + " to " + drive(f.moved.to) + ", " + day(f.moved.t) + ". Its files and history carried over. Shown for 7 days or until you press ",
          h("button", { class: "linkbtn inline", type: "button", onclick: () => act("/api/folders/moved-seen", { id: f.id }) }, "Got it")) : "",
        open ? editBox(f, open) : ""];
    };
    const editBox = (f, input) => {
      const err = h("span", { class: "err small" });
      return h("div", { class: "editrow" }, h("label", { class: "small strong", for: input.id }, "Tags"), input,
        h("button", { class: "act primary", type: "button", onclick: async () => {
          const r = await post("/api/folders/tags", { id: f.id, tags: parseTags(input.value) });
          if (r.ok) { editing.delete(f.id); poll(); draw(true); } else err.textContent = r.body.error || "The tags couldn't be saved.";
        } }, "Save tags"),
        h("button", { class: "act", type: "button", onclick: () => { editing.delete(f.id); draw(true); } }, "Cancel"), err,
        h("div", { class: "tiny mute", style: "flex-basis:100%" }, "Applies to files uploaded from now on. Files already uploaded keep the tags they have. On an external drive, a change here reaches your other computers' copy of this folder within a few minutes (the newest change wins)."));
    };
    const rowOf = f => {
      const [txt, kind] = FSTATE[f.state] || [f.state, ""];
      const once = f.mode === "once";
      const ico = icon(once ? "folder" : "drive");
      return h("div", { class: "item fold" }, ico, h("div", { class: "ibody" }, h("div", { class: "iline" }, h("b", { style: "font-size:15px;word-break:break-all" }, f.path), pill(txt + (once && f.state === "uploading" ? " \u00b7 " + Math.round(f.percent) + "%" : ""), kind)),
        once && f.state === "uploading" ? bar(f.percent) : "",
        h("div", { class: "small" + (once ? "" : " mute") }, f.state === "offline" ? away(f) : detail(f)),
        once ? h("div", { class: "tiny mute" }, (f.state === "completed" ? "Completed " + day(f.completed_t) + " \u00b7 " : "") + (f.rescan_t ? "Last rescan " + day(f.rescan_t) + ", " + n0(f.rescan_new) + " new file(s)" : "Never rescanned") + (f.left_s != null ? " \u00b7 " + (f.left_s < 90 ? "" : "about ") + dur(f.left_s) + " of uploading left" : "")) : "",
        once ? tagLine(f) : ""),
        once ? "" : h("div", { class: "when" }, "Last scan " + ago(f.scan_t)),
        h("div", { class: "btnset" },
          once ? h("button", { class: "act rescan", type: "button", disabled: f.state === "scanning", onclick: () => act("/api/folders/rescan", { id: f.id }) }, "Rescan for new files") : "",
          once ? h("button", { class: "act", type: "button", disabled: f.state === "scanning", onclick: () => act("/api/folders/full-rescan", { id: f.id }) }, "Full rescan") : "",
          f.review ? h("button", { class: "act openrev" + (once ? "" : " alone"), type: "button", onclick: () => setTab("Review") }, "Open Review") : ""),
        h("button", { class: "act", type: "button", onclick: () => remove(f) }, "Remove"));
    };
    const sect = (title, sub, items) => h("section", { class: "card" }, h("div", { class: "head" }, h("h2", {}, title), h("span", { class: "sub" }, sub)), items.length ? h("div", { class: "list" }, items.map(rowOf)) : h("p", { class: "mute", style: "margin:0" }, "None yet."));
    // Files other apps asked for (decision #180): shown once something has been requested
    const reqRow = r => {
      const parts = [r.uploaded ? n0(r.uploaded) + " uploaded" : "", r.on_flickr ? n0(r.on_flickr) + " already on Flickr" : "", r.skipped ? n0(r.skipped) + " skipped" : "",
        r.waiting ? n0(r.waiting) + " queued" : "", r.review ? n0(r.review) + " in Review" : "", r.problems ? n0(r.problems) + " with a problem" : "",
        r.cancelled ? n0(r.cancelled) + " cancelled" : "", r.gone ? n0(r.gone) + " no longer listed" : ""].filter(Boolean);
      const done = !r.waiting && !r.problems && !r.review;
      return h("tr", {}, h("th", { scope: "row" }, h("b", {}, r.app), " \u00b7 " + when(r.t), h("div", { class: "small mute" }, [r.note ? "\u201c" + r.note + "\u201d" : "", r.where].filter(Boolean).join(" \u00b7 "))),
        h("td", {}, n0(r.files)), h("td", {}, (done ? "\u2713 Done \u00b7 " : "") + parts.join(" \u00b7 ")),
        h("td", {}, r.waiting ? h("button", { class: "act", type: "button", onclick: () => { if (confirm("Cancel the files of this request that haven't started uploading?")) act("/api/requests/cancel", { id: r.id }); } }, "Cancel the rest") : ""));
    };
    const reqs = sec("requests") || [];
    lists.replaceChildren(
      sect("Watched", "Checked continuously. New files upload automatically.", fs.filter(f => f.mode === "watched")),
      sect("Upload once", "Uploaded a single time, then left alone. Use Rescan to pick up anything added later.", fs.filter(f => f.mode === "once")),
      ...(reqs.length ? [h("section", { class: "card" }, h("div", { class: "head" }, h("h2", {}, "Requested by other apps"), h("span", { class: "sub" }, "Files you picked in another app and sent here. Uploaded once with the usual checks; their folders aren't watched.")),
        h("div", { class: "tablewrap boxed" }, h("table", { class: "mid" }, h("thead", {}, h("tr", {}, h("th", {}, "Request"), h("th", {}, "Files"), h("th", {}, "Progress"), h("th", { "aria-label": "Actions" }))), h("tbody", {}, ...reqs.map(reqRow)))))] : []));
  };
  return () => { latest = sec("folders"); drawKnown(); draw(false); };
}

