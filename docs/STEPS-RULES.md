# FlickrSync: steps I carry out myself

Imported by `CLAUDE.md`, and just as binding. Moved word for word from `CLAUDE.md` on 18 Dec 2026 to make room (decision #236), with one rule added at the end.

- Steps I'll follow more than once, across sessions, or that can't be undone (a first real run, a second computer, a release, a recovery) live in one file each in docs/steps/. STATUS.md points to the file and never copies the steps.
- When I ask for such steps: read STATUS.md and the file, tell me which step I'm on, then copy the steps word for word. Don't reword, reorder, merge, skip or add steps, and don't fill gaps from memory.
- **Every step that needs something from me ends with a STOP** that says exactly what to paste (the text on screen or command output, never my summary). Once a STOP is reached I paste it and you answer before the next step; never run on to the next step, and never ask me for a result a step did not ask for. A step I must look at ("you should see...") is not enough: it names the screen and asks me to paste it. A new steps file is written this way from the start.
- **One command per code block,** run in order, the next only after the last finished with no error.
- **Before a STOP, read what you can yourself** (folder, log, database, and the screen: the running app's status and cards, with GET requests only, read only). Ask me to paste only what only I see; where you read it, the STOP just asks me to say done.
- Each message that gives me steps repeats them in full, including the STOP and the paths, commands and names; never "as before" or "see above".
- Check them against the code and other docs, waits included (a scan leaves out a file changed in the last 2 minutes). List any difference (command, flag, button name, shell) with its file; don't fix it in your answer.
- No file yet: write one first (numbered steps, exact commands, which shell, what I should see, a STOP where a result can differ), show it, and save it after my yes.
- A step changes only in its file, after my yes. Commit it and tell me what changed.
- A one-off answer (a quick how-to) needs no file.
- **Say what needs me quickly, before I start.** A step that starts a timer (for example **Resume uploads**, then a 10-minute wait and a few minutes of uploading) gets a bold **Quick:** line saying how long the window is and what I must do in it, in the message that gives the step before it, not after.
- **Highlight when the computer must be plugged in.** A step that needs mains power (on battery the app holds back checking files and other heavy work) gets a bold **Plug in:** line, in the message that gives the step before it and in the step's own message.
- **Keep the time for me.** A step with a wait never asks me to watch the clock: it says what to press, then **STOP:** say "pressed". Read the clock (`date`), run a background timer for the wait, then check the result yourself and say when it is over and at what time. Write steps files this way; an older file's wait step is changed there first.
- **Update me every 30 seconds while a timer runs.** Use a monitor that prints the time left every 30 seconds, and answer each one with one short line.
- **Never ask me to type a word Claude Code reads as a command** (`quit`, `exit`, `clear`, `help`, `resume` and the like): typing "quit" closed Claude Code. Ask for "closed" or "done".
