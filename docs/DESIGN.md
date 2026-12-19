# FlickrSync design system

This file is the **single source of truth for how the dashboard looks**. The mockup (`docs/mockup/`) is where a design is drawn and approved; this file is the same design written down as rules, so the app never drifts from it. If the app and this file disagree, the app is wrong. If a new look is needed, it goes in the mockup and in this file first (see *Changing the design*).

**Status (1 Dec 2026):** approved and enforced (decisions #115 and #116). `tests/test_design.py` checks the app against this file, the mockup has a **Style guide** screen, and `CLAUDE.md` says UI changes go mockup → this file → app. Where the mockup uses a colour outside this table (about 50 colours appear; some are one-offs such as a teal pill), this table wins and the mockup is to be tidied.

The mockup is drawn in the light theme only. The dark theme is derived from it by the rules in *Dark theme*.

## Tokens

The app's stylesheet defines these as CSS variables in one block at the top of `flickrsync/ui/dashboard.css`. Components use the variables, never the literal values. A test (`tests/test_design.py`) checks that the block matches this table and that nothing outside the block uses a colour, font size, radius or shadow that is not listed here.

### Colour (light)

| Variable | Value | Role |
|---|---|---|
| `--bg` | `#F6F7F9` | Page background |
| `--card` | `#FFFFFF` | Cards, inputs, buttons |
| `--ink` | `#14171C` | Main text |
| `--mute` | `#4A5260` | Secondary text, tab labels |
| `--mute2` | `#5B6472` | Hints, descriptions, small notes |
| `--line` | `#E3E6EB` | Card edge, dividers, progress track |
| `--soft` | `#EEF0F3` | Row dividers, toggle track, quiet fills |
| `--edge` | `#C3CAD5` | Button edge |
| `--field` | `#CDD2DA` | Text box edge |
| `--accent` | `#1F5BD8` | Links, selected tab, progress, focus ring |
| `--fill` | `#1F5BD8` | Blue button and selected chip (white text) |
| `--onfill` | `#FFFFFF` | Text on the blue button |
| `--tint` | `#EAF0FC` | Button hover, selected row, quiet blue panel |
| `--info` / `--infobg` | `#163F99` / `#E8F0FE` | Blue pill, "Uploading" |
| `--good` / `--goodbg` / `--gooddot` | `#16603C` / `#E7F5EE` / `#1E8A55` | Success, online, "Same file, skip" |
| `--warn` / `--warnbg` / `--warndot` | `#7A4A00` / `#FFF4E0` / `#B26B00` | Needs attention, paused, scanning |
| `--bad` / `--badbg` | `#B42318` / `#FDECEA` | Errors, offline, problems |
| `--rev` / `--revbg` / `--revedge` | `#4A2A93` / `#F1ECFC` / `#6B3FC9` | Review (possible duplicates) |
| `--track` | `#E3E6EB` | Progress track, neutral pill and tag fill |
| `--shadow` | `rgba(20,23,28,.10)` | The one shadow colour |

Text on `--bg` or `--card` uses `--ink`, `--mute` or `--mute2` only. A coloured background (`--goodbg` and so on) is always paired with its own text colour.

### Type

| Role | Font | Size / weight |
|---|---|---|
| Page title (`h1`) | Space Grotesk | 26 / 600 |
| Card title (`h2`) | Space Grotesk | 18 / 600 |
| Sub-title (`h3`, tile title) | Space Grotesk | 16 / 600 |
| Big number | Space Grotesk | 34 / 600 (Overview hero), 24 / 600 (tiles) |
| Body | Inter | 15 / 400 |
| Small | Inter | 13 |
| Tiny (hints, notes) | Inter | 12 |
| Label (all-caps) | Inter | 11 to 12 / 600, letter-spacing .05em |
| Paths and file names | JetBrains Mono | 13 |
| A path inside a sentence or a list row on the Overview (decision #186) | Inter | 13, wraps at a space or a backslash first (`.ptext`) |

**The fonts are bundled (a requirement).** The dashboard must render in these three fonts, supplied by the app and never installed-only or fetched from a font host. `tests/test_design.py` fails if one of them has no `@font-face` pointing at `/fonts/`, and `tests/test_server.py` fails if the page and the server's list disagree. The app serves its own copies (`flickrsync/fonts/`: Inter 400 to 600, Space Grotesk 500 to 600, JetBrains Mono 400; Latin, Latin Extended, Cyrillic, Greek and Vietnamese; SIL Open Font Licence, texts beside them), so the dashboard looks the same on every computer whether or not the fonts are installed and whether or not it is online. Each file loads only when a character on the page needs it. Space Grotesk has no Cyrillic or Greek, so headings in those scripts use Inter (next in its stack). Asian scripts (Chinese, Japanese, Korean, Thai and others) are not covered, because none of the three fonts has them and a CJK font is several MB; they use the system font. A new font or weight is added to that folder and to `FONTS` in `server.py`, never loaded from a font host. The mockup canvas loads the same three from Google Fonts.

Allowed sizes (px): 11, 12, 13, 15, 16, 18, 20, 24, 26, 34. The app name in the header is 20.

### Shape and space

- **Radius:** 4 (small chip), 8 (buttons, inputs, thumbnails), 10 (inner lists), 12 (cards), 999 (pills, tags, chips). Nothing else.
- **Shadow:** one, `0 1px 2px var(--shadow)`, on white buttons and the selected toggle. Cards have none.
- **Spacing:** 4, 8, 12, 16, 20, 24. Padding follows the same scale, except the three values written into the components below (status pill 2 10, tag chip 1 8, text box 10 12). Page gutter 24; gap between cards 20; card padding 20 (16 for a small card or tile); gap inside a card 12.
- **Page width:** content is at most 1280 wide and centred.
- **Touch size:** buttons and inputs are at least 44 high; the small variant is 32.

## Page structure

1. **Header:** app mark and name (left), the status pill, the computer name, then **Pause uploads** (plain) and **Scan now** (blue) on the right.
2. **Tab bar:** a text tab for each page; the selected tab is `--ink`, weight 600, with a 3 px `--accent` underline; a count badge (Review) or progress badge (Setup) sits after the label.
3. **Banner row:** warnings and errors as full-width notices (below).
4. **Page:** every tab starts with a **page title** (`h1`) and a one-or-two line intro in `--mute`, outside any card. Cards follow, 20 apart. The one exception is **Overview**, which opens with the Flickr library card.

## Components

Each component has one look. Use it as written; do not make a second version.

| Component | Rules |
|---|---|
| **Card** | `--card` background, 1 px `--line` edge, radius 12, padding 20, no shadow. The title (`h2`) sits on one line with a `.sub` description in `--mute2` 13. |
| **Info card** | A card with a small icon tile on the left, a bold first line, and a `--mute2` second line; a quiet chip may sit on the right (Overview's Flickr library card). |
| **Summary tile** | A bordered tile (radius 12, padding 16): a coloured dot and label, a 24 / 600 number, a `--mute2` 13 caption. Six in a row on Overview. |
| **Row note** | In a bordered-list row, in place of a button that can't be offered: 13 / 500 `--warn` text saying why (Known drives). |
| **Bordered list** | A list inside a card: 1 px `--line` edge, radius 10, rows divided by `--soft`. A row has an optional 22 px icon in `--mute`, a body, and buttons on the right. On the Folders tab's Watched and Upload once rows the icon sits level with the first line (the path), not centred on the whole row (decision #238). |
| **Status pill** | Radius 999, 12 / 600, padding 2 10. Colours: good (green), warn (amber), bad (red), rev (purple), info (blue), neutral (`--track`). |
| **Page footer** | At the bottom of every page, after the last card: 13 `--mute2` text, no card, content width 1280, padding 12 24 24. One line of text (it wraps on a narrow window): Flickr's required notice (*This product uses the Flickr API but is not endorsed or certified by SmugMug, Inc.*, word for word, no logo) then what FlickrSync keeps and where it talks (decision #251). |
| **Tag chip** | Radius 999, 13, padding 1 8, `--track` fill. Added: `--goodbg` / `--good` bold. Removed: `--badbg` / `--bad`, struck through. |
| **Button, plain** | `--card`, 1 px `--edge`, radius 8, 15 / 500 (also inside small text), padding 8 16, the shadow; hover: `--tint` fill and `--accent` edge; pressed: flat. 44 high (32 small). A link that does a job (View on Flickr) is drawn as a small plain button, not as underlined text. |
| **Button, blue** | `--fill` fill and edge, white text, no shadow; hover: slightly brighter. One main action per card. |
| **Button, outlined** | Plain with an `--accent` edge and `--info` text (Rescan); or a `--revedge` edge and `--rev` text (Open Review). |
| **Button, same-file** | A plain button with a 16 px `--good` tick icon before the label (Review's "Same file, skip" and "Mark all as already on Flickr"). No other colour; the blue button stays the one main action. |
| **Link button** | No box: `--accent` underlined text (Edit tags, and Got it, inline as the last word of a note on a Folders row, with a 32 px click area that doesn't make the line taller, decision #241). A link that does a job is a small plain button instead (above); Full rescan was a link until decision #240. |
| **Button group (two rows)** | When a row has more than two buttons (Folders, Upload once: Rescan for new files, Full rescan, Open Review), they sit in a grid of two equal columns, each at most 200 px wide, gap 8, so the row stays two buttons high instead of one long line. The buttons fill their cell. When Open Review is the only button of the group (no Rescan buttons), it takes the right column, next to Remove, so there is no empty slot between them. **Remove** is not in the group: it stands alone at the far right of the row, centred, as on every other card. Under about 440 px of room the group moves below the text, still two columns. |
| **Disabled** | Any button (plain, blue or outlined) at half strength: its own fill, edge, text and shadow, with `opacity: .5`, no hover, arrow cursor. It is never recoloured to grey, so a disabled button is still recognisably the same button. |
| **Toggle (How)** | A `--soft` track, radius 10, padding 4, holding radio labels; the chosen one is a white raised tile with ink text. |
| **Chip (filter)** | Radius 999, plain, 40 high; the selected chip is `--ink` fill with white text (Review, Skipped, and the Setup path switch *First computer* / *Adding another computer*). |
| **Text box** | `--card`, 1 px `--field`, radius 8, padding 10 12, 44 high; the label above it is 13 / 500 and the hint below is 12 `--mute2`. |
| **Pull-down menu** | A native menu for choosing one of several options (Settings): the text box look (`--card`, 1 px `--field`, radius 8, padding 10 12, 44 high) with the browser's arrow; the label above it is 13 / 500 and the hint is 12 `--mute2`. A stored value that is not in the list gets its own "(current)" entry, so the menu never shows a value that is not stored. |
| **Notice** | A banner or inline note: radius 10, 1 px edge, `--warnbg` / `--warn` (attention), `--badbg` / `--bad` (error), `--revbg` / `--rev` (review), `--tint` / `--info` (information). |
| **Step card (Setup)** | A card (padding 20, edge `--line` in every state) with a 32 round state circle on the left (`--goodbg` with a `--good` tick when done; a number on `--warn` when it needs action, `--accent` while running, `--track` when optional or not run yet), the step title (16 / 600) with a status pill, the text, then the actions. A tick box sits under the instruction it confirms; a refused action shows an error notice at the bottom of that card. |
| **Progress bar** | 6 high, radius 999, `--track` track, `--accent` fill, max 420 wide. |
| **Storage bar** | One bar split into parts (Google Drive space on Backups): 12 high, radius 999, `--mute` for other things, `--accent` for FlickrSync, `--track` for free. Under it a colour key, 13 `--mute`, one entry per part: an 8 round dot in the part's colour (the Summary tile's dot), the name and the size; entries wrap, 16 apart. |
| **Table** | Header in `--mute2` 12 / 600; rows divided by `--soft`; numbers right-aligned with tabular figures; inside a card, scrolling sideways when narrow. A row that holds a button (Backups) centres its cells vertically, so the text lines up with the button. A path or other long text goes under the item's name in its first column, never in its own narrow column; a time stays on one line. A table that is a list of its own (Requested by other apps) has a `--line` edge, radius 10 and a `--bg` header. |
| **Field grid** | The fields of a Settings card side by side: a grid of columns at least 240 wide (as many as fit), 16 apart. Each field is label (with its Shared / This computer tag), box or menu, then hint. |
| **Inset panel** | Something set apart inside a card (Settings: the Flickr account, the Drive folder list): `--bg` fill, 1 px `--line` edge, radius 10, padding 12 16. |
| **Detail list** | Label and value pairs in two columns (the new-computer package, Startup): labels `--mute2`, 13, rows 4 apart, columns 16 apart. |
| **Save card** | The last card on Settings, scrolling with the page, with its own title, the save status, **Discard changes** and **Save settings** (blue). While there are unsaved edits an **Unsaved changes** pill (warn) shows beside the page title. A confirmation that needs an answer (changing the Google Drive location) is a notice inside the card it belongs to, and the page scrolls to it. |

Rules of thumb:
- **A unit word after a number box** (KB/s, minutes, days) sits 12 away from the box, in a flex row, never after a space character.
- **Space around buttons:** buttons in a row sit in a flex group with a gap of 8 (rows) and 12 (columns), never a space character; a group of buttons sits at least 12 below the text above it and 12 away from text beside it (the card's gap, or a `.toolbar`); the card's own padding keeps them off its edge. Every `gap` and `margin` comes from 4, 8, 12, 16, 20, 24 (and 40, 48 for page-level space).
- One blue button per card at most.
- Status is shown by a pill or a dot, never by text colour alone.
- Paths and file names use the mono font and wrap anywhere, except on the Overview, where a path in a sentence or a list row is Inter (`.ptext`, as the mockup draws it, decision #186).
- Every list has an empty state: one `--mute` line saying what will appear.

## Dark theme

Every light token has a dark partner defined in the same block (`--bg #14181F`, `--card #1D232D`, `--ink #E6E9EF`, and so on, as in `dashboard.css`). Rules: the same roles map to the same variables; coloured backgrounds become dark tints of their hue with a light text colour; `--fill` is `#2F6AE0` so white text stays readable; shadows are black at .5. Dark values may change only in this file and in `dashboard.css` together.

## Changing the design

1. Draw the change in the mockup (and in the **Style guide** screen if it is a new component or token).
2. Update this file.
3. Build it in the app using the tokens and components above.
4. Update `MOCKUP.md`, `DECISIONS.md` (with the date and reason), and `STATUS.md`.

The app must never contain a one-off colour, size, radius or shadow. If something does not fit a listed component, raise it as a design question first.
