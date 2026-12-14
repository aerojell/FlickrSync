// ---- Settings (decision #111): one Save button; Disconnect, Fix and the package buttons act at once
const PRIVACY = [["private", "Only me (private)"], ["friends", "Friends"], ["family", "Family"], ["friends_family", "Friends and family"], ["public", "Everyone (public)"]];
const STARTUP_WORDS = { win32: ["sign-in", "Start FlickrSync in the background when I sign in to Windows", "Runs without a window at below-normal priority. Also listed in Task Manager › Startup apps."],
  darwin: ["log-in", "Start FlickrSync in the background when I log in to this Mac", "Runs as a background LaunchAgent with low-priority disk access."],
  linux: ["log-in", "Start FlickrSync automatically", "Runs at low priority (nice 10)."] };
function mountSettings(panel) {
  const msg = h("div", { class: "small" });
  const body = h("div", { class: "page" });
  const saveBar = h("div", { class: "savebar" });
  const pending = pill("Unsaved changes", "warn"); pending.hidden = true;   // beside the page title while there are edits
  panel.append(body);   // the save card is the last card in the left column (draw), as wide as the others
  let data = null, base = null, draft = null, loadedAt = 0, busy = false, saved = "", errText = "", confirming = null, notes = [];
  let typed = "";   // a name typed in Names to remove and not added yet: it counts as unsaved, and Save adds it
  const clone = o => JSON.parse(JSON.stringify(o));
  const dirty = () => !!draft && (JSON.stringify(draft) !== JSON.stringify(base) || !!typed.trim());
  const load = async () => {
    try {
      data = await getJSON("/api/settings"); loadedAt = Date.now();
      const st = data.startup;
      base = Object.assign(clone(data.values), { remove_names: data.names.list, start_at_login: st.state === "on" || st.state === "out_of_date", startup_kind: st.kind || st.default_kind || null });
      draft = clone(base); typed = ""; draw();
    } catch (e) { body.replaceChildren(h("div", { class: "card err" }, "Couldn't read the settings.")); }
  };
  const set = (k, v) => { draft[k] = v; errText = ""; saved = ""; drawBar(); };
  const tag = k => pill(data.scopes[k] === "shared" ? "Shared" : "This computer", data.scopes[k] === "shared" ? "info" : "");
  // a field is its label with the Shared / This computer tag, then the box or menu, then the hint (DESIGN.md, Field grid)
  const field = (text, k, control, hint, ...more) => h("div", { class: "fld" }, h("div", { class: "lab" }, h("span", { id: "f_" + k }, text), " ", tag(k)),
    control, hint ? h("div", { class: "tiny mute2" }, hint) : "", ...more);
  const fields = (...k) => h("div", { class: "fields" }, ...k);
  const pulldown = (k, options) => {   // a menu; a stored value that is not in the list gets its own entry so the menu never shows something else
    const same = (x, y) => String(x) === String(y);
    const opts = options.some(([v]) => same(v, draft[k])) ? options : [[draft[k], String(draft[k]) + " (current)"], ...options];
    return h("select", { "aria-labelledby": "f_" + k, onchange: ev => set(k, opts[ev.target.selectedIndex][0]) },
      ...opts.map(([v, text]) => h("option", { value: String(v), selected: same(draft[k], v) }, text)));
  };
  const number = (k, text, hint, unit) => { const [lo, hi] = data.ranges[k] || []; return field(text, k,
    h("div", { class: "unitrow" }, h("input", { type: "number", class: "num", "aria-labelledby": "f_" + k, min: lo, max: hi, value: String(draft[k]), oninput: ev => set(k, ev.target.value === "" ? null : Number(ev.target.value)) }), unit ? h("span", {}, unit) : ""), hint); };
  const check = (k, text, hint) => h("label", { class: "check wide" }, h("input", { type: "checkbox", checked: !!draft[k], onchange: ev => { set(k, ev.target.checked); if (k === "start_at_login" || k === "strip_people") draw(); } }),
    h("span", {}, h("span", { class: "strong" }, text), " ", k in data.scopes ? tag(k) : "", hint ? h("br") : "", hint ? h("span", { class: "mute small" }, hint) : ""));
  // Names to remove (decision #217): edited here, saved with Save settings
  const namesBlock = () => {
    const nm = data.names, off = !draft.strip_people || nm.locked || nm.unreadable;
    const box = h("input", { type: "text", "aria-labelledby": "f_names", placeholder: "e.g. Maria Santos", maxlength: 64, disabled: off, value: typed, oninput: ev => { typed = ev.target.value; drawBar(); } });
    const change = list => { set("remove_names", list); draw(); };
    const add = () => { const v = box.value.trim(); if (v && !draft.remove_names.includes(v)) { typed = ""; change([...draft.remove_names, v]); const e = document.querySelector('[aria-labelledby="f_names"]'); if (e) e.focus(); } };
    box.addEventListener("keydown", ev => { if (ev.key === "Enter") { ev.preventDefault(); add(); } });
    return h("div", { class: "fld", style: "margin-left:24px" }, h("div", { class: "lab" }, h("span", { id: "f_names" }, "Names to remove"), " ", pill("Shared", "info")),
      nm.unreadable ? h("div", { class: "banner warn", role: "alert", style: "margin:0" }, h("p", { style: "margin:0 0 8px" }, h("strong", {}, "This computer can't read the list."), " Uploads are paused. Enter the same API key and secret as your other computer (Setup, step 4). Or start a new list, which replaces it on every computer."),
        h("button", { class: "act", type: "button", disabled: nm.locked || busy, onclick: async () => { const r = await run("/api/settings/save", { values: { remove_names: [] } }); if (r && r.ok) await load(); } }, "Start a new list")) : "",
      h("div", { class: "toolbar" }, box, h("button", { class: "act", type: "button", disabled: off, onclick: add }, "Add name")),
      draft.remove_names.length ? h("div", { class: "opts" }, ...draft.remove_names.map(n => h("span", { class: "iline", style: "gap:4px" }, h("span", { class: "tag" }, n),
        h("button", { class: "linkbtn", type: "button", "aria-label": "Remove " + n, disabled: off, onclick: () => change(draft.remove_names.filter(x => x !== n)) }, "Remove")))) : "",
      h("div", { class: "tiny mute2" }, nm.locked ? "Enter your API key in Setup first: it locks this list." : "For names you typed as ordinary tags, which nothing in the photo marks as a person. A tag that matches a name is removed from the copy sent to Flickr. Not removed: file names (Flickr shows them as titles), captions and videos. Stored locked with your API secret."));
  };
  const run = async (path, b, okText) => {
    if (busy) return null;
    busy = true; errText = ""; drawBar();
    const r = await post(path, b || {});
    busy = false;
    if (!r.ok) errText = r.body.error || "That didn't work (" + r.status + ")"; else if (okText) saved = okText;
    drawBar();
    return r;
  };
  const save = async () => {
    const name = typed.trim();
    if (name && !draft.remove_names.includes(name)) draft.remove_names = [...draft.remove_names, name];
    typed = "";
    const values = {}; for (const k of Object.keys(draft)) if (k !== "startup_kind" && JSON.stringify(draft[k]) !== JSON.stringify(base[k])) values[k] = draft[k];
    if (draft.start_at_login && draft.startup_kind !== base.startup_kind) values.start_at_login = true;
    const r = await run("/api/settings/save", { values, startup_kind: draft.start_at_login ? draft.startup_kind : null });
    confirming = null;
    if (!(r && r.ok)) draw();
    if (r && r.ok) {
      notes = r.body.problems || [];
      await load();
      saved = "Saved ✓ " + new Date().toLocaleTimeString([], { hour: "numeric", minute: "2-digit" }); drawBar();
    }
  };
  const doSave = () => {
    if (draft.drive_location !== base.drive_location && base.drive_location) {
      confirming = "location"; draw();
      requestAnimationFrame(() => { const e = document.getElementById("locationAsk"); if (e) e.scrollIntoView({ block: "center", behavior: "smooth" }); });
    } else save();
  };
  function drawBar() {
    const d = dirty();
    pending.hidden = !d;
    saveBar.replaceChildren(
      h("h2", { style: "flex-basis:100%; margin:0" }, "Save settings"),
      h("div", { class: "grow small" }, errText ? h("span", { class: "err" }, errText) : saved ? h("span", { class: "okc" }, saved) : d ? h("strong", {}, "You have unsaved changes") : h("span", { class: "mute" }, "No unsaved changes"),
        notes.length ? h("div", { class: "err" }, notes.join(" ")) : ""),
      h("button", { class: "act", type: "button", disabled: !d || busy, onclick: () => { draft = clone(base); typed = ""; errText = ""; confirming = null; draw(); } }, "Discard changes"),
      h("button", { class: "act primary", type: "button", disabled: !d || busy, onclick: doSave }, "Save settings"));
  }
  const accountCard = () => {
    const a = data.account;
    const ask = confirming === "disconnect";
    return h("div", { class: "card" }, h("h2", {}, "Flickr account"),
      h("div", { class: "inset" }, a.connected ? [h("div", { class: "grow" }, h("div", { class: "strong" }, "Connected as ", h("span", { class: "path" }, a.nsid || "your Flickr account")),
            h("div", { class: "small mute" }, "Access: ", h("strong", {}, "upload only"), ". FlickrSync can add new photos and videos. It cannot edit, tag, move or delete anything.")),
          ask ? "" : h("button", { class: "act", type: "button", onclick: () => { confirming = "disconnect"; draw(); } }, "Disconnect…")]
        : h("div", { class: "mute" }, a.has_key ? "Not connected. Connect on the Setup tab (step 5)." : "Not connected. Enter your API key and connect on the Setup tab (steps 4 and 5).")),
      a.connected && ask ? h("div", { class: "banner warn" }, h("p", { style: "margin:0 0 12px" }, h("strong", {}, "Remove this computer's Flickr login?"), " Uploads stop here until you connect again on the Setup tab. Nothing on Flickr changes, and your photos and Review decisions are kept. To take back FlickrSync's access completely, also remove it in your Flickr account settings."),
        h("div", { class: "toolbar" }, h("button", { class: "act primary", type: "button", onclick: async () => { confirming = null; const r = await run("/api/settings/disconnect", {}); if (r && r.ok) { await load(); saved = "Disconnected."; drawBar(); } } }, "Disconnect"),
          h("button", { class: "act", type: "button", onclick: () => { confirming = null; draw(); } }, "Cancel"))) : "",
      h("p", { class: "small mute" }, "The API key and connection are set up on the Setup tab (steps 4 and 5)."));
  };
  const uploadsCard = () => h("div", { class: "card" }, h("h2", {}, "New uploads"),
    fields(field("Who can see them", "privacy", pulldown("privacy", PRIVACY), "Applies to future uploads only."),
      field("Upload order", "upload_order", pulldown("upload_order", [["oldest", "Oldest first"], ["newest", "Newest first"]])),
      number("speed_cap_kbs", "Upload speed limit (KB/s)", "0 = no limit.", "KB/s")),
    h("div", { class: "opts small mute" }, h("span", {}, "HEIC: converted to JPEG on upload · ", data.heic === "ready" ? h("span", { class: "okc" }, "HEIC support installed ✓") : data.heic === "restart" ? "HEIC support installed; restart FlickrSync to use it" : "HEIC support not installed (Setup, step 2)"),
      h("span", {}, "Live Photo clips: uploaded as short videos")),
    check("strip_people", "Remove people tags from uploads", "Names and face areas stored inside a photo (by Lightroom, digiKam, Windows Photos, your photo app…) are removed from the copy sent to Flickr. Your files aren't changed."),
    namesBlock(),
    field("Uploads at the same time", "parallel", h("div", {}, pulldown("parallel", [["auto", "Automatic (up to 4)"], [1, "1"], [2, "2"], [3, "3"], [4, "4"]])),
      "Automatic starts at 2 and adds a third or fourth only while it makes uploads faster and there's room in your connection and API allowance. It drops back for large videos, the speed limit, errors or Flickr asking to slow down, and stays at 2 or fewer for files on external hard drives.",
      data.parallel_now ? h("div", { class: "tiny okc" }, nowText(data.parallel_now)) : ""));
  const scanCard = () => h("div", { class: "card" }, h("h2", {}, "Scanning and duplicates"), fields(
    number("scan_min", "Rescan folders every (minutes)", "Quick rescan of changed folders. A full rescan runs every 6 hours and whenever a drive is plugged in.", "minutes"),
    field("Rescan external drives every", "external_rescan_min", pulldown("external_rescan_min", [[360, "6 hours (lets drives sleep)"], [15, "15 minutes"]]),
      "Drives are checked every 15 seconds, so plugging one in still starts a scan right away. Use Scan now to pick up new files sooner."),
    number("reread_days", "Re-read whole Flickr library every (days)", "New items are picked up every rescan. A full re-read notices deletions.", "days"),
    field("Uncertain matches", "uncertain", pulldown("uncertain", [["review", "Hold for Review"], ["skip", "Skip as a possible match"]]), "Either way they are never uploaded automatically.")));
  const treeRow = (name, ok, text) => h("div", { class: "small path" }, (ok ? "✓ " : "– ") + name + "\\", h("span", { class: "mute" }, " " + text));
  const setForgotten = async (id, on) => {
    confirming = null;
    const r = await run(on ? "/api/settings/forget-computer" : "/api/settings/restore-computer", { id });
    if (!dirty()) await load();
    else try { const d = await getJSON("/api/settings"); data.computers = d.computers; data.drive = d.drive; draw(); } catch (e) { draw(); }   // never throw away unsaved edits
    if (r && !r.ok) { errText = r.body.error || "That didn't work."; drawBar(); }
  };
  const computersBlock = () => {
    const c = data.computers, off = !data.drive.reachable;
    if (!c.others.length && !c.forgotten.length) return "";
    const ACCOUNT = { same: "Same as this computer", different: "A different account", none: "Not connected yet" };
    const table = (heads, rows) => h("div", { class: "tablewrap" }, h("table", { class: "mid" }, h("thead", {}, h("tr", {}, ...heads.map(t => h("th", {}, t)))), h("tbody", {}, ...rows)));
    const nameCell = x => h("th", { scope: "row", style: "white-space:nowrap" }, x.name);
    const actCell = (...k) => h("td", { class: "num", style: "white-space:nowrap" }, act(...k));
    const act = (text, onclick) => h("button", { class: "act", type: "button", disabled: off || busy, onclick }, text);
    const asked = c.others.find(x => confirming === "forget:" + x.id);
    return h("div", { class: "page", style: "gap:12px; margin:0 0 12px" },
      c.others.length ? [h("span", { class: "strong" }, "Your other computers"),
        table(["Computer", "Last seen", "Flickr account", ""], c.others.map(x => h("tr", {}, nameCell(x),
          h("td", {}, (x.inactive ? "Inactive · " : "") + ago(x.seen_t)),
          h("td", {}, (ACCOUNT[x.account] || "—") + (x.inactive && x.account === "different" ? " (not compared after 30 days)" : "")),
          actCell("Forget computer", () => { confirming = "forget:" + x.id; draw(); }))))] : "",
      asked ? h("div", { class: "banner warn", role: "alert", style: "margin:0" }, h("p", { style: "margin:0 0 8px" }, h("strong", {}, "Forget " + asked.name + "?"),
          " It leaves the dashboard on every computer, and its Flickr account is no longer compared. Its uploads still count for duplicate checks. You can undo this under Forgotten computers."),
        h("div", { class: "toolbar" }, h("button", { class: "act primary", type: "button", disabled: off || busy, onclick: () => setForgotten(asked.id, true) }, "Forget it"),
          h("button", { class: "act", type: "button", onclick: () => { confirming = null; draw(); } }, "Back"))) : "",
      c.forgotten.length ? [h("span", { class: "strong" }, "Forgotten computers"),
        table(["Computer", "Last seen", "Forgotten", ""], c.forgotten.map(x => h("tr", {}, nameCell(x),
          h("td", {}, x.seen_t ? day(x.seen_t) : "—"),
          h("td", {}, (x.t ? day(x.t) : "—") + (x.by ? ", on " + x.by : "")),
          actCell("Undo", () => setForgotten(x.id, false))))),
        h("p", { class: "small mute", style: "margin:0" }, "Undo puts a computer back on every computer's dashboard. Its Flickr account is compared again if it was seen in the last 30 days.")] : "",
      off ? h("p", { class: "small err", style: "margin:0" }, "The shared folder can't be reached, so computers can't be forgotten or brought back just now.") : "");
  };
  const driveCard = () => {
    const dr = data.drive;
    const notes = { shared: "available offline · heartbeats, upload history, claims, decisions, settings, drives", backups: "online-only · weekly Google Drive backup copies", export: "online-only · one-time new-computer packages", "drive-index": "online-only · file lists of external drives" };
    const shown = h("span", { class: "path" }, draft.drive_location || "Not chosen yet");
    const noScreen = dr.no_screen;
    const browse = h("button", { class: "act", type: "button", disabled: noScreen, onclick: async () => {
      browse.disabled = true; browse.textContent = "Waiting for the folder window…";
      let r; try { r = await post("/api/folders/browse"); } catch (e) { r = { ok: false, body: { error: "FlickrSync didn't answer. Check that it is still running." } }; }
      browse.disabled = false; browse.textContent = "Browse…";
      if (r.ok && r.body.path) { set("drive_location", r.body.path); shown.textContent = r.body.path; } else if (!r.ok) { errText = r.body.error || "The folder window couldn't be opened."; drawBar(); }
    } }, "Browse…");
    return h("div", { class: "card" }, h("h2", {}, "Multiple computers"),
      fields(field("This computer's name", "name", h("input", { type: "text", "aria-labelledby": "f_name", value: draft.name, maxlength: 64, oninput: ev => set("name", ev.target.value) }),
          "Shown on the dashboard. Uploads are tagged with a random code, not this name.", dr.duplicate_name ? h("div", { class: "small err" }, "Another computer has the same name. Pick a different one.") : ""),
        number("claim_wait_min", "Claim wait before upload (minutes)", "Gives Google Drive time to tell the other computer.", "minutes")),
      field("Google Drive location", "drive_location", h("div", { class: "toolbar" }, browse, shown),
        "FlickrSync keeps everything in its own FlickrSync folder here. The drive letter or path can differ per computer.", noScreen ? noScreenDrive(!!draft.drive_location, false, false) : ""),
      confirming === "location" ? h("div", { class: "banner warn", id: "locationAsk", role: "alert", style: "margin:0" }, h("p", { style: "margin:0 0 8px" }, h("strong", {}, "Change the Google Drive location?"), " FlickrSync will use the FlickrSync folder at ", h("span", { class: "path" }, draft.drive_location),
        " from now on (and make it there if it isn't). Uploads pause on this computer until the new folder is reachable. Nothing is moved or deleted in the old place."),
        h("div", { class: "toolbar" }, h("button", { class: "act primary", type: "button", disabled: busy, onclick: save }, "Change location and save"), h("button", { class: "act", type: "button", onclick: () => { confirming = null; draw(); } }, "Back"))) : "",
      dr.folder ? h("div", { class: "tree" }, h("div", { class: "small path" }, dr.folder + "\\", h("span", { class: "mute", style: "white-space:nowrap" }, "  in use")),
        ...["shared", "backups", "export", "drive-index"].map(s => treeRow(s, dr.subfolders[s], notes[s])),
        ) : h("p", { class: "small mute" }, noScreen ? "No Google Drive location is set yet." : "No Google Drive location is set yet. Browse to choose one, or set it up on the Setup tab."),
      dr.folder ? h("div", { class: "opts small" }, h("span", { class: dr.reachable ? "okc" : "err" }, dr.reachable ? "✓ Reachable" + (dr.others.length ? " · " + dr.others.length + " other computer" + (dr.others.length === 1 ? "" : "s") + " (" + dr.others.join(", ") + "), last heard from " + ago(dr.seen_t) : " · no other computers yet") : "The shared folder can't be reached, so uploads are paused on this computer until it is."),
        dr.reachable ? h("span", { class: "mute" }, "If this folder can't be reached, uploads pause on this computer until it's back.") : "") : "",
      h("p", { class: "small mute" }, "API budget: 2,500 calls an hour across all computers, split automatically between the ones online. Idle computers' spare share can be borrowed."),
      computersBlock(),
      folded("Shared automatically with your other computers", h("p", { class: "small mute" }, "Through the Google Drive folders, all the time. Nothing to do."),
        h("div", { class: "tablewrap" }, h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, "What"), h("th", {}, "Why"), h("th", {}, "Last update from this computer"))),
          h("tbody", {}, ...dr.shares.map(x => h("tr", {}, h("th", { scope: "row" }, x.what), h("td", {}, x.why), h("td", {}, x.t ? when(x.t) : "—")))))),
        h("p", { class: "small mute" }, "Settings marked ", pill("Shared", "rev"), " apply to every computer; the most recent change wins. Settings marked ", pill("This computer", ""), " stay here, because they depend on its hardware or connection.")),
      h("p", { class: "small mute" }, "Adding a computer? It takes your library list from the shared folder by itself. A one-time new-computer package below is only needed if it can't."));
  };
  const opened = {};
  const folded = (title, ...k) => {
    const d = h("details", { class: "fold" }, h("summary", {}, title), ...k);
    d.open = !!opened[title];
    d.addEventListener("toggle", () => { opened[title] = d.open; });
    return d;
  };
  const appsCard = () => h("div", { class: "card" }, h("h2", {}, "Your other photo apps"),
    h("p", { class: "small mute" }, "Apps you build can read FlickrSync's library list and upload history (read-only), and tell FlickrSync what they deleted, edited or moved. Their information can only make FlickrSync upload less or work less; it never makes it upload more. FlickrSync never writes to their folders and stays upload-only."),
    data.apps.length ? h("div", { class: "tablewrap" }, h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, "App"), h("th", {}, "Where"), h("th", {}, "What FlickrSync used"), h("th", {}, "Last checked"))),
      h("tbody", {}, ...data.apps.map(a => h("tr", {}, h("th", { scope: "row" }, a.name, a.version ? " " + a.version : "", a.url ? [" · ", h("a", { href: a.url, target: "_blank", rel: "noopener noreferrer" }, "Open")] : ""),
        h("td", {}, a.where), h("td", {}, a.problem ? h("span", { class: "err" }, "Not used: " + a.problem) : (a.used || "Nothing yet")), h("td", {}, ago(a.checked_t)))))))
      : h("p", { class: "small mute" }, "No other apps found yet."),
    pairingBlock(),
    h("p", { class: "tiny mute2" }, "Apps are looked for ", data.app_folders.drive ? ["in ", h("span", { class: "path" }, data.app_folders.drive), " and, "] : "", "on this computer, in ", h("span", { class: "path" }, data.app_folders.local),
      ". The format for other apps is described in ", h("span", { class: "path" }, "FlickrSync\\shared\\FOR-OTHER-APPS.md"), "."));
  const pairingBlock = () => {   // the local API (spec 12.2): requests to answer, and the apps already allowed
    const pr = data.pairing || { pending: [], paired: [] };
    const answer = async (id, choice) => { const r = await run("/api/settings/pairing/answer", { id, answer: choice }); await load(); if (r && !r.ok) drawBar(); };
    const words = p => p.wants.map(n => ({ check: "check files", upload: "request uploads" }[n] || n));
    const yes = on => on ? "✓ Allowed" : h("span", { class: "mute" }, "Not allowed");
    return h("div", { style: "display:flex; flex-direction:column; gap:8px; border-top:1px solid var(--line); padding-top:12px" }, h("div", { class: "strong" }, "Connected to FlickrSync on this computer"),
      h("p", { class: "small mute" }, "Apps you allow can ask whether files are on Flickr, and send files you pick to FlickrSync to upload. FlickrSync still does all the checks and the uploading. No app can delete or change anything through it."),
      ...pr.pending.map(p => h("div", { class: "banner info", role: "alert", style: "display:flex; flex-wrap:wrap; align-items:center; gap:8px 12px" },
        h("span", { style: "flex:1 1 280px" }, h("strong", {}, "New request: "), "“" + p.name + "” (" + p.app + " " + p.version + ") wants to ", h("strong", {}, words(p).join(" and ")), "."),
        h("button", { class: "act primary", type: "button", disabled: busy, onclick: () => answer(p.id, "allow") }, "Allow"),
        p.wants.includes("upload") ? h("button", { class: "act", type: "button", disabled: busy, onclick: () => answer(p.id, "check") }, "Check only") : "",
        h("button", { class: "act", type: "button", disabled: busy, onclick: () => answer(p.id, "deny") }, "Deny"))),
      pr.paired.length ? h("div", { class: "tablewrap" }, h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, "App"), h("th", {}, "Check files"), h("th", {}, "Request uploads"), h("th", {}, "Last used"), h("th", { "aria-label": "Actions" }))),
        h("tbody", {}, ...pr.paired.map(a => h("tr", {}, h("th", { scope: "row" }, a.name + " (paired " + day(a.paired_t) + ")"), h("td", {}, yes(a.perms.includes("check"))), h("td", {}, yes(a.perms.includes("upload"))),
          h("td", {}, a.last_used_t ? ago(a.last_used_t) : "Never"), h("td", {}, h("button", { class: "act", type: "button", disabled: busy, onclick: async () => { await run("/api/settings/pairing/revoke", { app: a.app }); await load(); } }, "Revoke")))))))
        : h("p", { class: "small mute" }, "No apps are connected."));
  };
  const detail = (...rows) => h("dl", { class: "kv" }, ...rows.filter(r => r).flatMap(([k, ...v]) => [h("dt", {}, k), h("dd", {}, ...v)]));
  const packageCard = () => {
    const p = data.package;
    const ask = confirming === "package";
    return h("div", { class: "card" }, h("div", { class: "iline" }, h("h2", {}, "Prepare a new computer"),
        p.state === "ready" ? pill("Package ready", "info") : ""),
      h("p", { class: "small mute" }, "Most new computers need nothing here. If one can't take your library list from the shared folder, make this one-time package and run ", h("span", { class: "path", style: "white-space:nowrap" }, "run.py --import"), " there. It's only for adding a computer: it's deleted from Google Drive as soon as it has been imported, or after 7 days if nobody uses it. Everyday sharing between computers happens automatically."),
      detail(
        p.state === "ready" ? ["Package", "Created " + when(p.created_t) + " · " + sz(p.size) + " · expires " + day(p.expires_t) + " if not used"] : null,
        p.state === "ready" ? ["Saved to", h("span", { class: "path" }, p.folder || "")] : null,
        ["Includes", "A consistent copy of what a new computer needs, in one file: Flickr library list with its sync point, upload history and fingerprints, Review decisions, shared settings and the Flickr account ID"],
        ["Never includes", "Your Flickr API key, secret or login, your photos and videos themselves, file lists of this computer's disks, the skip log and statistics"],
        p.state === "imported" ? ["Last package", "Imported by " + (p.imported_by || "another computer") + " on " + when(p.imported_t) + ", then deleted"] : null,
        p.state === "expired" ? ["Last package", "Expired; it will be deleted"] : null),
      p.available ? "" : h("p", { class: "small err" }, p.why || "Not available right now."),
      h("div", { class: "toolbar" },
        h("button", { class: "act primary", type: "button", disabled: !p.available || busy, onclick: async () => { const r = await run("/api/settings/make-package", {}, "Package made."); await load(); if (r && !r.ok) drawBar(); } }, p.state === "ready" ? "Replace the package" : "Create a new package"),
        p.state === "ready" ? (ask ? [h("span", { class: "small" }, "Delete it from Google Drive? "), h("button", { class: "act primary", type: "button", onclick: async () => { confirming = null; await run("/api/settings/remove-package", {}, "Package deleted."); await load(); } }, "Delete package"), h("button", { class: "act", type: "button", onclick: () => { confirming = null; draw(); } }, "Cancel")]
          : h("button", { class: "act", type: "button", onclick: () => { confirming = "package"; draw(); } }, "Delete package…")) : "",
        h("span", { class: "tiny mute2" }, "Only one package is kept per computer; creating another replaces it.")));
  };
  const backupsCard = () => h("div", { class: "card info" }, h("h2", {}, "Backups"), h("span", { class: "small mute2" }, "Backup schedule, restore and database size are on their own tab."),
    h("button", { class: "linkbtn push", type: "button", onclick: () => setTab("Backups") }, "Open Backups"));
  const startupCard = () => {
    const st = data.startup, words = STARTUP_WORDS[st.platform] || STARTUP_WORDS.linux;
    const sysName = { win32: "Windows", darwin: "macOS" }[st.platform] || "Linux";
    if (st.state === "unsupported") return h("div", { class: "card" }, h("h2", {}, "Startup"), h("p", { class: "mute" }, st.reason));
    const status = st.state === "on" ? "On · from your next " + words[0] : st.state === "off" ? "Off" : st.state === "blocked" ? "Blocked: " + st.reason : "Out of date: " + st.reason;
    return h("div", { class: "card" }, h("div", { class: "head" }, h("h2", {}, "Startup"), h("span", { class: "sub" }, "This computer: ", h("strong", {}, sysName))),
      check("start_at_login", words[1], words[2]),
      draft.start_at_login && st.kinds.length > 1 ? h("div", { class: "fld" }, h("span", { class: "lab", id: "f_kind" }, "How to start"),
        h("div", {}, h("select", { "aria-labelledby": "f_kind", onchange: ev => set("startup_kind", st.kinds[ev.target.selectedIndex]) },
          ...st.kinds.map(k => h("option", { value: k, selected: draft.startup_kind === k }, k === "systemd" ? "As a background service, even when nobody is logged in" : "When I log in to my desktop"))))) : "",
      h("div", { class: "banner info small", style: "margin:0" }, st.state === "on" && draft.start_at_login ? [h("strong", {}, "Starts at your next " + words[0] + "."), " "] : "", "FlickrSync is already running now, so turning this on doesn't open a second copy. Turning it off keeps FlickrSync running until you close it. If you move the FlickrSync folder, this shows “Out of date” with a ", h("strong", {}, "Fix"), " button."),
      detail(["Status", h("div", { class: "toolbar" }, h("span", { class: st.state === "on" ? "okc" : "strong" }, status), st.state === "out_of_date" ? h("button", { class: "act sm", type: "button", disabled: busy, onclick: async () => { await run("/api/settings/fix-startup", {}, "Start-up entry fixed."); await load(); } }, "Fix") : "")],
        st.path ? ["Installed at", h("span", { class: "path" }, st.path)] : null,
        ["Settings, database, logs", h("span", { class: "path" }, st.data)]));
  };
  const runCard = () => h("div", { class: "card" }, h("h2", {}, "Restart or quit"),
    h("p", { class: "small mute2" }, "Restart after an update (", h("span", { class: "path" }, "git pull"), ") or if something looks stuck. Quit stops FlickrSync completely and asks first."),
    confirming === "quit" ? h("div", { class: "banner warn" }, h("p", { style: "margin:0 0 12px" }, h("strong", {}, "Quit FlickrSync?"), " Uploads and scans stop, and this page stops working. A file being uploaded is tried again later. Start it again with the start-up file in the FlickrSync folder, or it starts by itself the next time you sign in if Start at login is on."),
      h("div", { class: "toolbar" }, h("button", { class: "act primary", type: "button", onclick: () => { confirming = null; endApp("quit"); } }, "Quit FlickrSync"),
        h("button", { class: "act", type: "button", onclick: () => { confirming = null; draw(); } }, "Back")))
      : h("div", { class: "toolbar" },
        h("button", { class: "act", type: "button", onclick: () => { if (dirty() && !confirm("You have unsaved changes on Settings. Restart without saving them?")) return; endApp("restart"); } }, "Restart FlickrSync"),
        h("button", { class: "act", type: "button", onclick: () => { confirming = "quit"; draw(); } }, "Quit FlickrSync")));
  const SAFETY = ["Existing photos and videos on Flickr are never edited, tagged, retitled, moved or deleted.", "No albums are created and existing albums are never changed.", "Flickr access is upload-only. Delete permission is never requested.",
    "Files on your computer and drives are only read, never changed or moved.", "Possible duplicates wait for you on the Review tab.", "Each computer writes only its own files in the shared folders; the databases never live on Google Drive.",
    "No upload starts unless the shared folder is reachable.", "API use stays under 2,500 calls an hour across all computers, well below Flickr’s limit."];
  function draw() {
    body.replaceChildren(
      data.problems.length ? h("div", { class: "banner warn" }, data.problems.join(" ")) : "",
      h("div", { class: "iline", style: "gap:12px" }, h("h1", {}, "Settings"), pending),
      h("div", { class: "set2" },
        h("div", { class: "page" }, accountCard(), uploadsCard(), scanCard(), driveCard(), appsCard(), packageCard(),
          backupsCard(), startupCard(), saveBar),
        h("div", { class: "side" }, runCard(), h("div", { class: "card" }, h("div", { class: "iline", style: "color:var(--good)" }, icon("shield"), h("h2", { style: "color:var(--ink)" }, "Safety guarantees")), h("p", { class: "small mute2" }, "Built into the app. There are no settings to turn these off."), h("ul", { class: "small" }, ...SAFETY.map(t => h("li", {}, t)))))),
      h("p", { class: "small mute2" }, "FlickrSync version " + data.version));
    drawBar();
  }
  load();
  const update = () => { if (!document.hidden && !busy && !dirty() && !confirming && Date.now() - loadedAt > 20000) load(); };
  update.dirty = dirty;
  return update;
}

