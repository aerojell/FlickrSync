// ---- Setup (decision #127, part 9d-1): Python, HEIC install, name, folders, start at login, final check.
// Steps 4, 5, 6 and 8 are shown with their state; their buttons come in 9d-2 to 9d-4.
const STEP_STATE = { done: ["Done", "good"], needs_action: ["Needs action", "warn"], in_progress: ["In progress", "info"], optional: ["Optional", ""], not_run: ["Not run yet", ""] };
const CHECK_MARK = { ok: ["✓", "okmk"], warn: ["!", "warnmk"], fail: ["✕", "badmk"], skipped: ["–", ""], waiting: ["…", "warnmk"] };
function mountSetup(panel) {
  let data = null, nameDraft = null, heicLines = [], heicPoll = false, heicNote = "", finalBusy = false, msg = "", busy = false, loadedAt = 0;
  let heicSeen = 0, helpOpen = false, drawn = "";
  let videoPoll = false, videoNote = "", videoProg = null;   // step 3: the ffmpeg download

  let msgAt = null;   // the step whose card shows msg, so a refusal appears beside the button that was pressed
  let driveAsk = null;   // a change of location waiting for the user to confirm it
  let keyDraft = "", secretDraft = "", codeDraft = "", replacing = false, flickrBusy = "", mismatch = null, forgetAsk = false, disconnectAsk = false;   // steps 5, 6 and 8
  let driveChosen = null, driveBusy = "";   // the folder Browse picked and not yet saved; what is running
  let restorePick = null, restoreAsk = false, restoreBusy = false;   // step 8: carry on as another computer
  const body = h("div", { class: "page" });
  panel.append(body);
  async function load() {
    try { data = await getJSON("/api/setup"); } catch (e) { return; }
    loadedAt = Date.now();
    if (data.video.installing && !videoPoll) pollVideo();
    if (data.heic.installing && !heicPoll) pollHeic();
    else if (!heicPoll && !heicSeen) {   // an install that ran while another tab was open: show what it said
      try { addHeic(await getJSON("/api/setup/heic?since=0")); } catch (e) { /* the next load asks again */ }
    }
    draw();
  }
  function addHeic(s) {
    heicLines = heicLines.concat(s.lines).slice(-200);
    heicSeen = s.total;
    heicNote = s.ok === false ? (s.hint || "The install failed.") : "";
  }
  async function send(path, payload) {   // a request that gets no answer is a failed one, never a stuck button
    try { return await post(path, payload); }
    catch (e) { return { ok: false, status: 0, body: { error: "FlickrSync didn't answer. Check that it is still running, then try again." } }; }
  }
  async function run(path, payload, at) {
    busy = true; msg = ""; msgAt = at || null;
    const r = await send(path, payload);
    busy = false;
    if (!r.ok) { msg = r.body.error || "That didn't work (" + r.status + ")"; draw(); }
    return r;
  }
  async function pollVideo() {
    videoPoll = true;
    while (body.isConnected) {
      let s;
      try { s = await getJSON("/api/setup/ffmpeg?since=0"); } catch (e) { break; }
      videoProg = s.running ? { bytes: s.bytes, size: s.size } : null;
      videoNote = s.ok === false ? (s.hint || "The download failed.") : "";
      if (!s.running) { videoPoll = false; await load(); return; }
      draw();
      await new Promise(r => setTimeout(r, 1000));
    }
    videoPoll = false;
  }
  async function pollHeic() {
    heicPoll = true;
    while (body.isConnected) {
      let s;
      try { s = await getJSON("/api/setup/heic?since=" + heicSeen); } catch (e) { break; }
      addHeic(s);
      if (!s.running) {
        heicPoll = false; await load(); return;
      }
      draw();
      await new Promise(r => setTimeout(r, 1000));
    }
    heicPoll = false;
  }
  const stepCard = (s, ...kids) => {
    const lib7 = data.flickr.library;
    if (s.n === 8 && lib7.state === "failed") s = { ...s, state: "needs_action" };
    if (s.n === 6 && data.flickr.other) s = { ...s, state: "needs_action" };   // connected, but not to the account in use
    let [label, kind] = STEP_STATE[s.state] || ["", ""];
    const lib = data.flickr.library;
    if (s.n === 8 && lib.state === "waiting") label = "Next";
    if (s.n === 12 && s.state !== "done") label = s.state === "needs_action" ? "Ready" : "Waiting for earlier steps";
    if (s.n === 8 && lib.state === "reading") label = "Reading\u2026" + (lib.total ? " " + Math.floor(lib.done * 100 / lib.total) + "%" : "");
    return h("div", { class: "card step" },
      h("div", { class: "no " + s.state, "aria-hidden": "true" }, s.state === "done" ? icon("check", 16) : String(s.n)),
      h("div", { class: "sbody" }, h("div", { class: "iline" }, h("h2", {}, s.n + ". " + s.title), pill(label, kind)), ...kids,
        s.n === 8 ? restoreBox() : "",
        msg && msgAt === s.n ? h("div", { class: "banner bad", style: "margin:0", role: "alert" }, msg) : ""));
  };
  async function flickrDo(what, path, payload, at, then) {
    flickrBusy = what; msg = ""; msgAt = at; mismatch = null; forgetAsk = false; disconnectAsk = false; draw();
    const r = await send(path, payload);
    flickrBusy = "";
    if (r.ok) { if (then) then(r.body); }
    else if (r.body.mismatch) mismatch = r.body;
    else msg = r.body.error || "That didn't work (" + r.status + ")";
    await load();
    draw();
  }
  const field = (label, id, type, value, set) => h("div", { class: "fld" }, h("label", { for: id }, label),
    h("input", { type, id, value, autocomplete: "off", spellcheck: "false", disabled: !!flickrBusy, oninput: ev => set(ev.target.value) }));
  const accountLink = id => h("a", { href: data.flickr.photos_url + encodeURIComponent(id).replace("%40", "@") + "/", target: "_blank", rel: "noopener noreferrer" }, h("strong", {}, id));
  const outLink = (href, text) => h("a", { href, target: "_blank", rel: "noopener noreferrer" }, text);
  function keyCard(s) {
    const tail = data.flickr.key_tail, form = !tail || replacing;
    const save = () => flickrDo("key", "/api/setup/key", { key: keyDraft, secret: secretDraft }, 4, () => { keyDraft = ""; secretDraft = ""; replacing = false; });
    return stepCard(s,
      !tail ? [h("p", {}, "Uploading needs an app key from Flickr, made just for this app. You create it once and use it on every computer."),
        h("p", {}, h("strong", {}, "Creating a key needs a paid (Pro) account on Flickr."), " The account you connect in step 6 can be a different one."),
        h("ol", { class: "small" },
          h("li", {}, "Open ", data.path === "first"
            ? outLink(data.flickr.create_url, "Create an App") : outLink(data.flickr.apps_url, "your Flickr apps"),
            data.path === "first" ? [" on Flickr and choose ", h("strong", {}, "Apply for a non-commercial key"), "."] : " and choose the app you made on your first computer."),
          data.path === "first" ? h("li", {}, "Name it ", h("strong", {}, "FlickrSync"), " and describe it as a personal uploader.") : "",
          h("li", {}, "Copy the ", h("strong", {}, "key"), " and ", h("strong", {}, "secret"), " into the fields below, then ", h("strong", {}, "Save key"), "."))] : "",
      tail && !replacing ? [s.state === "done" ? "" : h("p", {}, s.detail),
        h("p", {}, "Key ending ", h("strong", {}, tail), " is saved on this computer. The secret is never shown again."),
        h("div", { class: "toolbar" }, h("button", { class: "act", type: "button", onclick: () => { replacing = true; msg = ""; draw(); } }, "Replace key"))] : "",
      tail && replacing ? h("div", { class: "banner warn", style: "margin:0" }, "A new key means connecting your Flickr account again (step 6).") : "",
      form ? [field("Key", "setup_key", "text", keyDraft, v => keyDraft = v), field("Secret", "setup_secret", "password", secretDraft, v => secretDraft = v),
        h("div", { class: "toolbar" }, h("button", { class: "act primary", type: "button", disabled: !!flickrBusy, onclick: save }, flickrBusy === "key" ? "Checking\u2026" : "Save key"),
          tail ? h("button", { class: "act", type: "button", onclick: () => { replacing = false; keyDraft = ""; secretDraft = ""; msg = ""; draw(); } }, "Back") : ""),
        h("p", { class: "small mute2" }, "Saved on this computer only. Afterwards just the last four characters of the key are shown.")] : "");
  }
  function connectCard(s) {
    const f = data.flickr;
    if (f.connected && disconnectAsk) return stepCard(s,
      h("div", { class: "banner warn", style: "margin:0", role: "alert" }, h("strong", {}, "Disconnect from Flickr?"), " Uploads stop until you connect again. Nothing on Flickr and none of your files change."),
      h("div", { class: "toolbar" }, h("button", { class: "act", type: "button", disabled: !!flickrBusy, onclick: () => flickrDo("disconnect", "/api/settings/disconnect", {}, 6) }, "Disconnect"),
        h("button", { class: "act", type: "button", onclick: () => { disconnectAsk = false; draw(); } }, "Back")));
    if (f.connected) return stepCard(s,
      f.other ? h("div", { class: "banner bad", style: "margin:0", role: "alert" }, h("strong", {}, f.other.name), " uses a different Flickr account (", accountLink(f.other.nsid),
        "). Uploads are paused until both use the same one. If this computer is on the wrong one, disconnect it and connect again.") : "",
      h("p", {}, "Connected", f.name ? [" as ", h("strong", {}, f.name)] : "", f.nsid ? [", account ID ", accountLink(f.nsid), " (opens that account's photos)"] : "",
        ", with upload-only access (no delete)."),
      h("div", { class: "toolbar" }, h("button", { class: "act", type: "button", disabled: !!flickrBusy, onclick: () => { disconnectAsk = true; draw(); } }, "Disconnect")));
    const site = () => outLink(f.site_url, "flickr.com");
    const hint = () => h("p", { class: "small mute2" }, "Wrong account? Flickr approves whichever account this browser is signed in to. Sign out on ", site(), " first, then connect again.");
    const start = () => {
      const tab = window.open("", "_blank");   // opened at once, while this is still the click; the address follows
      flickrDo("connect", "/api/setup/connect", {}, 5, body => { codeDraft = ""; if (tab) { tab.opener = null; tab.location = body.url; } })
        .then(() => { if (tab && !data.flickr.approve_url) tab.close(); });
    };
    if (f.approve_url) return stepCard(s,
      h("p", {}, "A new tab has opened. Approve upload access there, then type the code it gives you here. ", outLink(f.approve_url, "Open that tab again")),
      field("Code from Flickr", "setup_code", "text", codeDraft, v => codeDraft = v),
      h("div", { class: "toolbar" },
        h("button", { class: "act primary", type: "button", disabled: !!flickrBusy, onclick: () => flickrDo("finish", "/api/setup/connect/finish", { code: codeDraft }, 5, () => codeDraft = "") }, flickrBusy === "finish" ? "Connecting\u2026" : "Finish connecting"),
        h("button", { class: "act", type: "button", disabled: !!flickrBusy, onclick: () => flickrDo("cancel", "/api/setup/connect/cancel", {}, 6) }, "Cancel")),
      hint());
    const m = mismatch && mismatch.mismatch;
    if (m && forgetAsk) return stepCard(s,
      h("div", { class: "banner warn", style: "margin:0", role: "alert" }, h("strong", {}, "Forget the library list?"), " This computer drops its list of what is on account ", ...m.others.map(accountLink),
        " and reads the new account's list from the start. Nothing on Flickr and none of your files change. Files this computer has already dealt with are not uploaded to the new account.",
        h("div", {}, "You'll press Start upload now again afterwards, and any upload that was cut off is listed under Problems.")),
      h("div", { class: "toolbar" },
        h("button", { class: "act primary", type: "button", disabled: !!flickrBusy, onclick: () => flickrDo("forget", "/api/setup/library/forget", {}, 6) }, "Forget list"),
        h("button", { class: "act", type: "button", onclick: () => { forgetAsk = false; draw(); } }, "Back")));
    // two cases that must not look alike: other computers settle which account it is (red), or only the list is in the way (amber)
    const box = (kind, title, ...kids) => h("div", { class: "banner " + kind, style: "margin:0", role: "alert" }, h("h3", {}, title), ...kids);
    const approved = () => ["You approved ", h("strong", {}, m.name || "an account"), ", ", accountLink(m.nsid), ". "];
    const theirs = m && m.computer;
    return stepCard(s,
      !m ? h("p", {}, "You'll be asked to approve upload access. Delete access is never requested.")
        : m.peers ? box("bad", "Wrong account: sign in to a different one",
          h("p", {}, theirs ? [h("strong", {}, theirs.name), " uses ", accountLink(theirs.nsid), ". "] : "", approved(), "FlickrSync did not connect, so there's nothing to disconnect.",
            mismatch.error.startsWith("Not all") ? " Not all your computers are on this account." : ""),
          h("ol", {}, h("li", {}, "Sign out on ", site(), "."), h("li", {}, "Sign in as ", theirs ? theirs.nsid : "the other computers' account", "."), h("li", {}, "Press ", h("strong", {}, "Connect to Flickr"), ".")),
          theirs ? h("p", { class: "small" }, "No longer use " + theirs.name + "? ", h("button", { class: "linkbtn", type: "button", onclick: () => setTab("Settings") }, "Forget it in Settings"), ".") : "")
        : box("warn", "Do you want to switch accounts?",
          h("p", {}, "This computer's library list is from ", ...m.others.map(accountLink), ". ", approved(), "Nothing was saved."),
          h("ul", {}, h("li", {}, h("strong", {}, "Keep the old account:"), " sign in to it on ", site(), ", then connect again."),
            h("li", {}, h("strong", {}, "Switch to the new one:"), " forget the library list, then connect again."))),
      h("div", { class: "toolbar" }, h("button", { class: "act primary", type: "button", disabled: !!flickrBusy || !f.key_tail, onclick: start }, flickrBusy === "connect" ? "Opening\u2026" : "Connect to Flickr"),
        m && !m.peers ? h("button", { class: "act", type: "button", disabled: !!flickrBusy, onclick: () => { forgetAsk = true; draw(); } }, "Forget library list") : ""),
      m ? "" : hint());
  }
  // Step 7 on a rebuilt computer (decisions #166, #173). The server checks both rules again.
  function restoreBox() {
    if (data.restored_as) return h("p", { class: "small mute2" }, "Restored on " + when(data.restored_as.t) + ": this computer carries on as " + data.restored_as.name + ".");
    const r = data.restore, failed = data.restore_failed;
    if (!r) return "";
    const free = r.computers.filter(c => c.free);
    const pick = free.find(c => c.id === restorePick) || free[0];
    const row = c => h("label", { class: "check" },
      h("input", { type: "radio", name: "restorePick", id: "restore_" + c.id, checked: !!pick && c.id === pick.id, disabled: !c.free || restoreBusy,
        onchange: () => { restorePick = c.id; restoreAsk = false; draw(); } }),
      h("span", { class: c.free ? "" : "mute2" }, c.name, h("div", { class: "tiny mute2" }, c.free
        ? "Newest backup " + when(c.backup_t) + (c.seen_t ? " \u00b7 last seen " + ago(c.seen_t) : "")
        : "In use: seen " + ago(c.seen_t) + ". A computer can be taken over only after 24 hours of silence.")));
    const go = async () => {
      restoreBusy = true; draw();
      const res = await run("/api/setup/restore", { computer: pick.id }, 8);
      if (!res.ok) { restoreBusy = false; restoreAsk = false; await load(); draw(); return; }
      ending.kind = "restart"; ending.since = Date.now(); ending.epoch = state.epoch;   // as Restart: reload when it is back
      endingNote(); poll();
    };
    return h("div", { class: "list" }, h("div", { class: "item stk", style: "align-items:stretch" },
      h("div", { class: "small strong" }, "Rebuilding a computer?"),
      h("div", { class: "small mute2" }, "Restore this computer from a backup in Google Drive, to carry on as the computer it was. Offered only before you press Start upload now."),
      failed ? h("div", { class: "banner bad", style: "margin:0" }, "The restore tried on " + when(failed.t) + " didn't work: " + failed.why + ". Nothing was changed.") : "",
      ...r.computers.map(row),
      pick && restoreAsk ? h("div", { class: "banner warn", style: "margin:0", role: "alert" },
        h("div", {}, h("strong", {}, "Carry on as " + pick.name + "?"), " FlickrSync restarts and restores its backup of " + when(pick.backup_t)
          + ". Your Google Drive location, key and login here are kept. "
          + (r.folders === 1 ? "The folder added here is replaced by " + pick.name + "\u2019s. " : r.folders ? "The " + r.folders + " folders added here are replaced by " + pick.name + "\u2019s. " : "")
          + "Do this only if " + pick.name + " will never run FlickrSync again."),
        h("div", { class: "toolbar below" },
          h("button", { class: "act primary", type: "button", disabled: restoreBusy, onclick: go }, restoreBusy ? "Getting the backup\u2026" : "Restore and restart"),
          h("button", { class: "act", type: "button", disabled: restoreBusy, onclick: () => { restoreAsk = false; draw(); } }, "Back")))
        : h("div", { class: "toolbar" }, h("button", { class: "act", type: "button", disabled: !pick, onclick: () => { restoreAsk = true; msg = ""; draw(); } }, "Restore\u2026"))));
  }
  const LIBRARY_FAILED = { connection: "The connection to Flickr failed. Another try happens by itself within an hour.",
    login: "Flickr no longer accepts this computer's login. Press Disconnect on Settings, then connect again in step 6.",
    other: "The library couldn't be read. The log says why. Another try happens by itself within an hour." };
  function libraryCard(s) {
    const l = data.flickr.library;
    if (l.state === "done") {
      const from = l.source === "flickr" ? ", read from Flickr"
        : l.source === "shared" ? ", from " + (l.computer ? l.computer + "\u2019s" : "another computer\u2019s") + " list in the shared folder"
        : l.source === "package" ? ", from " + (l.computer ? l.computer + "\u2019s" : "a") + " new-computer package" : "";
      return stepCard(s, h("p", {}, l.count.toLocaleString() + " items listed" + from + "."),
        data.path === "another" ? h("p", { class: "small mute2" }, "Settings and Review decisions come from your other computers and stay the same on all of them.") : "");
    }
    if (l.state === "waiting") return stepCard(s, h("p", {}, "Starts by itself once your account is connected (step 6)."));
    if (l.state === "failed") return stepCard(s,
      h("div", { class: "banner bad", style: "margin:0" }, LIBRARY_FAILED[l.why] || LIBRARY_FAILED.other),
      h("div", { class: "toolbar" }, h("button", { class: "act primary", type: "button", disabled: !!flickrBusy, onclick: () => flickrDo("retry", "/api/setup/library/retry", {}, 8) }, "Try again now")));
    return stepCard(s,
      h("p", {}, "Reading the list of everything already on Flickr, so nothing gets uploaded twice. No uploads start until it finishes."),
      l.total ? [h("div", { class: "iline" }, h("span", { class: "small mute2" }, l.done.toLocaleString() + " of about " + l.total.toLocaleString() + " items"),
          l.left_s !== null ? h("span", { class: "small mute2" }, "about " + Math.max(1, Math.round(l.left_s / 60)) + " min left") : ""),
        h("div", { class: "iline" }, bar(l.done * 100 / l.total))] : h("p", { class: "small mute2" }, "Starting\u2026"),
      h("p", { class: "small mute2" }, "Read-only: nothing on Flickr is changed. You can carry on with the next steps meanwhile."));
  }
  const later = () => h("p", { class: "small mute2" }, "The buttons for this step are built in the next parts of the work on this tab.");

  function pythonCard(s) {
    const py = data.python;
    const help = h("details", { class: "fold", ontoggle: ev => { helpOpen = ev.target.open; } }, h("summary", {}, "Don't have Python yet?"),
      h("p", { class: "small mute2" }, "This page needs Python to open, so on a computer without it FlickrSync's start-up file shows these same steps first. On Windows it offers to run the install command for you."),
      h("div", { class: "plat" },
        h("div", {}, h("strong", {}, "Windows"), h("span", {}, "In PowerShell: ", h("code", {}, "winget install Python.Python.3.14")), h("span", { class: "mute2" }, "Or download the installer from python.org and tick Add python.exe to PATH.")),
        h("div", {}, h("strong", {}, "macOS"), h("span", {}, "Download the macOS installer from python.org and open it."), h("span", {}, "With Homebrew: ", h("code", {}, "brew install python"))),
        h("div", {}, h("strong", {}, "Linux"), h("span", {}, "Usually already installed. On Ubuntu or Debian also add the environment tool and, for the Browse buttons, the folder-picker package:"), h("code", {}, "sudo apt install python3 python3-venv python3-tk"))),
      h("p", { class: "small mute2" }, "Then start FlickrSync again with its start-up file."));
    help.open = helpOpen;
    const pk = py.picker;
    return stepCard(s,
      py.ok ? h("p", {}, "Python " + py.version + " found at ", h("span", { class: "path" }, py.path), ". FlickrSync needs ", h("strong", {}, "Python 3.14 or newer"), " (the HEIC support package requires it).")
            : h("p", {}, s.detail),
      h("div", { class: "iline" }, pill(pk.available ? "Found" : "Not available", pk.available ? "good" : "warn"),
        h("span", { class: "small" }, h("strong", {}, "Folder picker"), pk.no_screen && !pk.available
          ? ". There's no screen to show the folder window on (no desktop session), so folders are chosen in a terminal, with FlickrSync closed:"
          : ". The Browse buttons (Folders tab, Google Drive location) use your computer's own folder window and are the only way to choose a folder." + (pk.available ? "" : " It can't be shown here. On Ubuntu or Debian run "),
          pk.available || pk.no_screen ? "" : h("code", {}, pk.fix), pk.available || pk.no_screen ? "" : ", then Check again.")),
      pk.no_screen && !pk.available ? h("div", { class: "stk small" }, h("div", {}, h("code", {}, "python3 run.py --add-folder /path/to/photos")),
        h("div", {}, h("code", {}, "python3 run.py --drive-location /path/to/folder"))) : "",
      pk.available || pk.no_screen ? "" : h("div", { class: "toolbar" }, h("button", { class: "act", type: "button", onclick: async () => { await run("/api/folders/picker-check", {}, 1); await load(); } }, "Check again")),
      help);
  }

  function videoCard(s) {
    const x = data.video, running = x.installing || videoPoll, ok = x.status === "ready", mb = n => Math.round(n / 1048576);
    const prog = running && videoProg ? videoProg : null;
    const failed = videoNote || x.failed;
    return stepCard(s,
      h("p", {}, "FlickrSync uses ffmpeg to compare a video with the ones already on Flickr, and to play videos in Review. It's required: uploads don't start until it's installed. Each computer downloads its own copy, once."),
      h("div", { class: "chk small" }, h("span", { class: "mk " + (ok ? "okmk" : "badmk") }, ok ? "✓" : "✕"), h("span", {}, h("strong", {}, "ffmpeg"), ok ? " installed" : " not installed")),
      prog ? h("div", {}, bar(prog.size ? prog.bytes * 100 / prog.size : 0), h("span", { class: "small mute2" }, "Downloading " + mb(prog.bytes) + " of " + mb(prog.size) + " MB")) : "",
      h("div", { class: "toolbar" },
        h("button", { class: "act primary", type: "button", disabled: running || ok, onclick: async () => { videoNote = ""; const r = await run("/api/setup/ffmpeg-download", {}, 3); if (r.ok) { data.video.installing = true; pollVideo(); } } }, running ? "Downloading\u2026" : "Download ffmpeg"),
        h("button", { class: "act", type: "button", disabled: running, onclick: () => load() }, "Check again")),
      failed && !running ? h("div", { class: "banner bad", style: "margin:0", role: "alert" }, failed + " Uploads from this computer wait until ffmpeg is installed.") : "",
      h("p", { class: "small mute2" }, "Downloads " + x.version + ", the LGPL build for Windows (64-bit), about " + x.download_mb + " MB, from github.com/BtbN/FFmpeg-Builds (one pinned release). It is checked against a checksum built into FlickrSync before it is used, and kept in FlickrSync's own data folder with its licence text. Nothing else on the computer changes."));
  }

  function heicCard(s) {
    const x = data.heic, running = x.installing || heicPoll;
    const line = (ok, name) => h("div", { class: "chk small" }, h("span", { class: "mk " + (ok ? "okmk" : "badmk") }, ok ? "✓" : "✕"), h("span", {}, h("strong", {}, name), ok ? " installed" : " not installed"));
    return stepCard(s,
      h("p", {}, "FlickrSync converts HEIC photos to JPEG before uploading, which needs two packages. Everything else works without them; HEIC files wait under Problems until they are installed."),
      x.status === "restart" ? h("div", { class: "banner warn", style: "margin:0" }, "Installed in FlickrSync's own environment. Use Restart FlickrSync on the Settings tab (or start it again with its start-up file) to use it.") : "",
      line(x.pillow, "pillow"), line(x.pillow_heif, "pillow-heif"),
      h("div", { class: "toolbar" },
        h("button", { class: "act primary", type: "button", disabled: running || x.status === "ready", onclick: async () => { heicLines = []; heicSeen = 0; heicNote = ""; const r = await run("/api/setup/heic-install", {}, 2); if (r.ok) { data.heic.installing = true; draw(); pollHeic(); } } }, running ? "Installing…" : "Install for me"),
        h("button", { class: "act", type: "button", disabled: running, onclick: () => load() }, "Check again")),
      heicLines.length ? h("pre", { class: "out", "aria-live": "polite" }, heicLines.join("\n")) : "",
      heicNote ? h("div", { class: "banner bad", style: "margin:0" }, heicNote) : "",
      h("p", { class: "small mute2" }, "Installs them into FlickrSync's own Python environment in its data folder, so nothing else on the computer is affected (and it works on Ubuntu, where pip refuses system-wide installs). Output is shown here. To do it yourself instead: ", h("code", {}, x.manual)));
  }

  async function driveDo(label, steps) {   // one or more requests in turn, stopping at the first that fails
    driveAsk = null; driveBusy = label; msg = ""; msgAt = 4; draw();
    let ok = true;
    for (const [path, payload] of steps) {
      const r = await send(path, payload);
      if (!r.ok) { msg = r.body.error || "That didn't work (" + r.status + ")"; ok = false; break; }
    }
    if (ok) driveChosen = null;
    driveBusy = "";
    await load();
    draw();
  }
  function driveCard(s) {
    const d = data.drive, first = data.path === "first", shown = driveChosen || d.location, unsaved = !!driveChosen && driveChosen !== d.location;
    const browse = h("button", { class: "act", type: "button", disabled: !!driveBusy || !data.python.picker.available, onclick: async () => {
      driveAsk = null; driveBusy = "browse"; msg = ""; msgAt = 4; draw();
      const r = await send("/api/folders/browse");
      driveBusy = "";
      if (r.ok && r.body.path) driveChosen = r.body.path; else if (!r.ok) msg = r.body.error || "The folder window couldn't be opened.";
      draw(); } }, driveBusy === "browse" ? "Waiting for the folder window\u2026" : "Browse\u2026");
    const location = (create) => ["/api/setup/drive/location", { location: shown, create }];
    // Moving away from a saved location is asked about first, as on Settings.
    const moving = unsaved && !!d.location && driveChosen !== d.root;
    const start = (label, steps) => { if (moving) { driveAsk = { label, steps }; msg = ""; draw(); } else driveDo(label, steps); };
    const test = h("button", { class: "act primary", type: "button", disabled: !!driveBusy || !shown, onclick: () =>
      start("test", (unsaved ? [location(false)] : []).concat([["/api/setup/drive/test", {}]])) }, driveBusy === "test" ? "Testing\u2026" : "Test access");
    const box = h("input", { type: "checkbox", id: "setup_offline", checked: d.confirmed && !unsaved, disabled: !!driveBusy || !shown,
      // A folder just picked with Browse is saved first, so the steps work in the order they are written.
      onchange: ev => { const tick = ["/api/setup/drive/offline", { on: ev.target.checked }];
        if (unsaved) start("box", [location(false), tick]); else driveDo("box", [tick]); } });
    const typed = data.python.picker.no_screen && !data.python.picker.available;   // no screen: the folder is typed in a terminal
    const steps = d.linux ? [
      "Google has no Linux app: use a sync tool you provide (for example Insync) that keeps a folder in step with your Google Drive, with the same Google account on every computer.",
      first ? (typed ? "Run the command below with the folder inside it where FlickrSync should keep its files, adding --create." : "Choose the folder inside it where FlickrSync should keep its files, then Create folders.")
        : (typed ? "Run the command below with" : "Choose") + " the folder you picked on your first computer. FlickrSync uses the FlickrSync folder there and never makes a second one.",
      "Make sure the tool keeps FlickrSync/shared on this computer.",
    ] : [
      "Install Google Drive for desktop and sign in with the same Google account on every computer.",
      first ? "Choose where in Google Drive FlickrSync should keep its files (for example My Drive), then Create folders." : "Choose the Google Drive folder you picked on your first computer. FlickrSync uses the FlickrSync folder there and never makes a second one. Choosing the FlickrSync folder itself works too.",
      "Right-click FlickrSync\\shared \u203a Offline access \u203a Available offline. Leave the other subfolders online-only, so computers don't download each other's backups.",
    ];
    const sure = d.confirmed || (!d.needs_box && !!d.test && d.test.ok);
    const about = { shared: (sure ? "" : "should be ") + (d.linux ? "kept on this computer" : "available offline") + " \u00b7 heartbeats, upload history, claims, decisions, settings, drives", backups: "online-only \u00b7 each computer's daily backups", export: "online-only \u00b7 one-time new-computer packages", "drive-index": "online-only \u00b7 file lists of external drives" };
    const t = d.test;
    return stepCard(s,
      h("ol", { class: "small" }, ...steps.concat(["Click Test access."]).map((x, i) => h("li", {}, x, i === 2 && d.needs_box ? h("div", {}, h("label", { class: "iline strong", for: "setup_offline" }, box, d.linux ? "The shared folder is kept on this computer" : "I set shared to Available offline"),
        h("div", { class: "small mute2" }, d.linux ? "FlickrSync can't check this, so it asks." : "FlickrSync can't check this on Windows, so it asks. Google Drive must be set to Stream files.")) : ""))),
      h("div", { class: "fld" }, h("span", { class: "lab" }, "Google Drive location"),
        h("div", { class: "iline" }, browse, h("span", { class: shown ? "path" : "mute2" }, shown || "None chosen yet"),
          first ? h("button", { class: "act", type: "button", disabled: !!driveBusy || !shown, onclick: () => start("create", [location(true)]) }, driveBusy === "create" ? "Creating\u2026" : "Create folders") : "", test),
        data.python.picker.no_screen && !data.python.picker.available ? noScreenDrive(!!d.location, first, true)
          : h("span", { class: "tiny mute" }, data.python.picker.available ? (first ? "FlickrSync creates its own folder inside the folder you choose." : "FlickrSync uses the FlickrSync folder already inside the folder you choose.") : "No folder window can be shown here (see step 1), so the location can't be chosen.")),
      h("p", { class: "small mute2" }, "The test writes one small file in each folder and deletes it afterwards. Your other files are never touched."),
      driveAsk ? h("div", { class: "banner warn", role: "alert", style: "margin:0" },
        h("p", { style: "margin:0 0 8px" }, h("strong", {}, "Change the Google Drive location?"), " FlickrSync will use the FlickrSync folder at ", h("span", { class: "path" }, shown),
          " and stop reading the one at ", h("span", { class: "path" }, d.location), ". Other computers must use the same Google Drive folder, or the same photos could be uploaded twice."),
        h("div", { class: "toolbar" }, h("button", { class: "act primary", type: "button", onclick: () => driveDo(driveAsk.label, driveAsk.steps) }, "Change location"),
          h("button", { class: "act", type: "button", onclick: () => { driveAsk = null; driveChosen = null; draw(); } }, "Back"))) : "",
      d.location && !unsaved ? h("pre", { class: "out" }, d.root + (d.exists ? "" : "   not there yet") + "\n" + d.folders.map(f => "  " + f.name.padEnd(13) + (f.there || !d.exists ? about[f.name] : "missing")).join("\n")) : "",
      !t && s.detail && s.detail !== "Click Test access." ? h("p", { class: "small mute2" }, s.detail) : "",
      t && t.note ? h("div", { class: "banner warn", style: "margin:0" }, t.note) : "",
      t && !unsaved ? h("div", { class: "list" }, h("div", { class: "item small strong" }, "Test results \u00b7 " + when(t.t)), ...t.checks.map(checkRow)) : "");
  }

  function nameCard(s) {
    const n = data.name;
    const val = nameDraft !== null ? nameDraft : (n.value || n.default);
    return stepCard(s,
      h("p", {}, n.value ? "Other computers will see this computer by the name below." : "Give this computer a name. Other computers will see it by this name."),
      n.clash ? h("div", { class: "banner warn", style: "margin:0" }, "Another computer is also called " + n.value + ". Pick a different name.") : "",
      h("div", { class: "fld" }, h("label", { for: "setup_name" }, "Computer name"),
        h("input", { id: "setup_name", type: "text", value: val, maxlength: "64", oninput: ev => { nameDraft = ev.target.value; } })),
      h("div", { class: "toolbar" }, h("button", { class: "act", type: "button", disabled: busy, onclick: async () => {
        const r = await run("/api/settings/save", { values: { name: (nameDraft !== null ? nameDraft : val).trim() } }, 7);
        if (r.ok) { nameDraft = null; await load(); } } }, "Save name")));
  }

  function foldersCard(s) {
    return stepCard(s,
      data.folders ? h("p", {}, data.folders + " folder" + (data.folders === 1 ? "" : "s") + " added. Add more, change or remove them on the Folders tab.")
        : h("p", {}, "Add the folders and drives to upload from on the Folders tab: ", h("strong", {}, "Watch"), " for folders that keep getting new photos, ", h("strong", {}, "Upload once"), " for archives."),
      data.known_drives ? h("p", {}, data.known_drives === 1 ? "1 known drive from your other computers is suggested on the Folders tab." : data.known_drives + " known drives from your other computers are suggested on the Folders tab.") : "",
      h("div", { class: "toolbar" }, h("button", { class: "act", type: "button", onclick: () => setTab("Folders") }, "Open the Folders tab")));
  }

  function startupCard(s) {
    const st = data.startup, on = st.state === "on", at = String(st.platform).startsWith("win") ? "sign-in" : "log-in";
    return stepCard(s,
      h("p", {}, "Runs FlickrSync in the background, with no window and at low priority, each time you sign in. Turning it on doesn't start anything now: FlickrSync is already running, and it starts by itself at your next " + at + "."),
      h("p", { class: "small" }, "Status: ", h("strong", {}, on ? "On" : st.state === "out_of_date" ? "Out of date" : "Off")),
      h("div", { class: "toolbar" },
        h("button", { class: "act", type: "button", disabled: busy, onclick: async () => {
          const r = await run("/api/settings/save", { values: { start_at_login: !on } }, 10);
          if (r.ok) { await load(); if ((r.body.problems || []).length) { msg = r.body.problems.join(" "); draw(); } } } }, on ? "Turn off" : "Turn on"),
        h("button", { class: "act", type: "button", onclick: () => setTab("Settings") }, "More on the Settings tab")));
  }

  function checkRow(c) {
    const mk = CHECK_MARK[c.state] || ["", ""];
    return h("div", { class: "item" }, h("span", { class: "chk" }, h("span", { class: "mk " + mk[1] }, mk[0]), h("span", {}, h("strong", {}, c.title), h("div", { class: "small mute2" }, c.detail))));
  }

  function sampleLine(n, waiting) {   // the dry run only tries a few files: say how many there are
    if (waiting === null || waiting === undefined) return "";   // a result saved by an older version
    const rest = " See the Folders, Review and Skipped tabs for the rest.";
    const files = c => n0(c) + (c === 1 ? " file" : " files");
    if (waiting > 0 && waiting <= n) return h("p", {}, h("strong", {}, waiting === 1 ? "The only file waiting." : "All " + files(waiting) + " waiting."));
    return h("p", {}, h("strong", {}, waiting ? "A sample of " + n0(n) + " of " + files(waiting) + " waiting." : "A sample of " + files(n) + " already handled."), rest);
  }

  function finalCard(s) {
    const f = data.final;
    return stepCard(s,
      h("p", {}, "Checks everything together without uploading anything: safety allowlist, Flickr login, Flickr image server, shared folder, free memory for HEIC conversion, and a dry-run match of a few of your files against your library."),
      h("div", { class: "toolbar" }, h("button", { class: "act primary", type: "button", disabled: finalBusy, onclick: async () => {
        finalBusy = true; msg = ""; msgAt = 10; draw();
        const r = await send("/api/setup/final-check", {});
        finalBusy = false;
        if (!r.ok) msg = r.body.error || "The check could not run (" + r.status + ")";
        await load(); } }, finalBusy ? "Checking…" : "Run final check"),
        f ? h("span", { class: "small mute2" }, "Last run " + when(f.t)) : ""),
      f ? h("div", { class: "list" }, ...f.checks.map(checkRow)) : "",
      f && f.dry_run.length ? sampleLine(f.dry_run.length, f.waiting) : "",
      f && f.dry_run.length ? h("div", { class: "list" }, ...f.dry_run.map(i => h("div", { class: "item" }, h("span", { class: "small" }, h("span", { class: "path" }, i.path), h("div", { class: "mute2" }, i.what))))) : "");
  }

  function startCard(s) {
    const done = s.state === "done", ready = s.state === "needs_action", at = data.started && data.started.t;
    return stepCard(s,
      h("p", {}, "Nothing is uploaded from this computer until you press this button. You only press it once. Until then, FlickrSync scans your folders and checks for duplicates, so you can look at Review and Skipped first."),
      done ? h("p", {}, h("strong", {}, at ? "Uploading started on " + when(at) + "." : "Uploading had already started on this computer."))
        : h("div", { class: "toolbar" }, h("button", { class: "act primary", type: "button", disabled: !ready || busy, onclick: async () => { const r = await run("/api/setup/start", {}, 12); if (r.ok) await load(); } }, "Start upload now"),
            ready ? "" : h("span", { class: "small mute2" }, "Finish the required steps first (see Before uploads can start).")));
  }

  const needCard = () => h("div", { class: "card" }, h("h2", {}, "What you need"),
    h("h3", {}, "Install yourself"),
    h("ul", { class: "small" }, h("li", {}, "Python 3.14 or newer (step 1)"), h("li", {}, data.drive.linux ? "A sync tool you provide that keeps a folder in step with Google Drive (step 4)" : "Google Drive for desktop (step 4)"), h("li", {}, "A web browser, for this dashboard"),
      h("li", {}, "Ubuntu or Debian only: ", h("code", {}, "python3-venv"), ", and ", h("code", {}, "python3-tk"), " for the Browse buttons")),
    h("h3", {}, "Installed by Setup"), h("ul", { class: "small" }, h("li", {}, "HEIC support: pillow and pillow-heif (step 2)"), h("li", {}, "Video support: ffmpeg (step 3)")),
    h("h3", {}, "Accounts"), h("ul", { class: "small" }, h("li", {}, "Your Flickr account (the same on every computer); creating the API key needs a paid (Pro) account"), h("li", {}, "Your Google account (the same on every computer)")),
    h("p", { class: "small mute2" }, "Nothing else: no Git, ExifTool, compilers or separate HEIC libraries."));
  const beforeCard = () => h("div", { class: "card" }, h("h2", {}, "Before uploads can start"),
    h("ul", { class: "small plain" }, ...data.before.map(b => h("li", { class: "chk" }, h("span", { class: "mk " + (b.done ? "okmk" : "warnmk") }, b.done ? "✓" : "…"), h("span", {}, b.label)))),
    h("p", { class: "small mute2" }, "HEIC support, the folder picker, start at login and the final check are recommended but don't block uploads."));

  function draw() {
    if (!data) return;
    // Redraw only when something shown has changed, and put the reader's place back afterwards.
    const now = JSON.stringify([data, heicLines, heicSeen, heicNote, heicPoll, videoPoll, videoProg, videoNote, finalBusy, driveChosen, driveBusy, driveAsk, replacing, flickrBusy, mismatch, forgetAsk, disconnectAsk, restorePick, restoreAsk, restoreBusy, msg, msgAt]);
    if (now === drawn) return;
    drawn = now;
    const focusable = () => Array.from(body.querySelectorAll("button, input, summary"));
    const had = document.activeElement, at = had && body.contains(had) ? focusable().indexOf(had) : -1;
    const caret = at >= 0 && had.type === "text" ? [had.selectionStart, had.selectionEnd] : null;   // a tick box has no caret
    const old = body.querySelector(".out");
    const follow = !old || old.scrollTop + old.clientHeight >= old.scrollHeight - 4, top = old ? old.scrollTop : 0;
    const first = data.path === "first";
    const chip = (label, key) => h("button", { class: "chip", type: "button", "aria-pressed": String(data.path === key), onclick: async () => { const r = await run("/api/setup/path", { path: key }); if (r.ok) await load(); } }, label);
    const cards = { 1: pythonCard, 2: heicCard, 3: videoCard, 4: driveCard, 5: keyCard, 6: connectCard, 7: nameCard, 8: libraryCard, 9: foldersCard, 10: startupCard, 11: finalCard, 12: startCard };
    body.replaceChildren(
      pageHead("Set up this computer", first
        ? "For the very first computer running FlickrSync: create the Google Drive folders and the Flickr app, and read your Flickr library. FlickrSync checks each step itself. Nothing is uploaded until the required ones are done and you press Start upload now in step 12."
        : "For a second or later computer: reuse the Google Drive folders and Flickr app, and take your library list from the other computers instead of re-reading Flickr. FlickrSync checks each step itself. Nothing is uploaded until the required ones are done and you press Start upload now in step 12."),
      h("div", { class: "iline" }, h("div", { class: "chips", role: "group", "aria-label": "Setup path" }, chip("First computer", "first"), chip("Adding another computer", "another")),
        h("span", { class: "small mute2" }, "Chosen at the start. After step 4, FlickrSync switches automatically if it finds other computers in the shared folder.")),
      msg && msgAt === null ? h("div", { class: "banner bad", style: "margin:0" }, msg) : "",
      h("div", { class: "iline" }, bar(data.done * 100 / data.total), h("span", { class: "small mute2" }, data.done + " of " + data.total + " done")),
      h("div", { class: "set2" },
        h("div", { class: "page" }, ...data.steps.map(s => cards[s.n] ? cards[s.n](s) : stepCard(s, h("p", {}, s.detail), later()))),
        h("div", { class: "side" }, needCard(), beforeCard())));
    const out = body.querySelector(".out");
    if (out) out.scrollTop = follow ? out.scrollHeight : top;
    const same = at >= 0 ? focusable()[at] : null;
    const el = same && same.tagName === had.tagName && same.id === had.id ? same : null;   // never jump into another box
    if (el) { el.focus({ preventScroll: true }); if (caret) el.setSelectionRange(caret[0], caret[1]); }
  }
  load();
  const update = () => {
    if (document.hidden || busy || heicPoll || videoPoll || finalBusy || driveBusy || driveAsk || flickrBusy || restoreAsk || restoreBusy || Date.now() - loadedAt < (data && data.flickr.library.state === "reading" ? 3000 : 10000)) return;
    const a = document.activeElement;
    if (a && body.contains(a) && a.tagName === "INPUT") return;   // never redraw under someone typing
    load();
  };
  const echoOpen = () => !!data.drive.test && data.drive.test.checks.some(c => c.key === "echo" && (c.state === "waiting" || c.state === "fail"));
  const timer = setInterval(() => {   // the library read and the "seen by another computer" check move on their own
    if (!body.isConnected) clearInterval(timer);
    else if (data && (data.flickr.library.state === "reading" || data.flickr.library.state === "failed" || echoOpen())) update();
  }, 3000);
  return update;
}

