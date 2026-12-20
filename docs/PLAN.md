# FlickrSync: build plan

A background app for native Windows (it also works on macOS and Linux). It watches photo and video folders, including external drives, and uploads anything not already on Flickr. A browser dashboard on localhost shows what's happening, including an estimate of when this computer will finish. It never changes anything already on Flickr. Any number of computers can upload to the same Flickr account at the same time without duplicating each other's work.

**This file is the index.** The plan is split into one file per section in `docs/plan/`. Open only the section you need. A reference such as "PLAN.md -> *Storage*" means the section of that name below. The sections are the source of truth, unchanged from the single-file plan.

## Sections

| Section | File |
|---|---|
| Decisions | `docs/plan/01-decisions.md` |
| Safety guarantees (enforced in code) | `docs/plan/02-safety-guarantees.md` |
| Duplicate detection | `docs/plan/03-duplicate-detection.md` |
| Multiple computers (n) | `docs/plan/04-multiple-computers.md` |
| Sharing between computers | `docs/plan/04b-sharing-between-computers.md` |
| Your other photo apps | `docs/plan/05-other-photo-apps.md` |
| Database design and footprint | `docs/plan/06-database-design-and-footprint.md` |
| Upload statistics and time estimate | `docs/plan/07-upload-statistics.md` |
| Backups and recovery | `docs/plan/08-backups-and-recovery.md` |
| Setup tab | `docs/plan/09-setup-tab.md` |
| Skip log | `docs/plan/10-skip-log.md` |
| HEIC conversion | `docs/plan/11-heic-conversion.md` |
| Folders and drives | `docs/plan/12-folders-and-drives.md` |
| Uploading | `docs/plan/13-uploading.md` |
| Resource use | `docs/plan/14-resource-use.md` |
| Memory | `docs/plan/15-memory.md` |
| Storage | `docs/plan/16-storage.md` |
| Efficiency | `docs/plan/17-efficiency.md` |
| Dashboard | `docs/plan/18-dashboard.md` |
| Installing and updating | `docs/plan/19-installing-and-updating.md` |
| Running in the background | `docs/plan/20-running-in-the-background.md` |
| Files | `docs/plan/21-files.md` |
| Build order | `docs/plan/22-build-order.md` |
| Video support (ffmpeg), proposed | `docs/plan/23-video-support.md` |

## Sub-sections that other files refer to by name

| Sub-section | In section | File |
|---|---|---|
| Regular sharing between computers | Sharing between computers | `docs/plan/04b-sharing-between-computers.md` |
| New-computer package (one-time) | Sharing between computers | `docs/plan/04b-sharing-between-computers.md` |
| One shared snapshot | Sharing between computers | `docs/plan/04b-sharing-between-computers.md` |
| Your local photo app | Your other photo apps | `docs/plan/05-other-photo-apps.md` |
| Local API for your other apps | Your other photo apps | `docs/plan/05-other-photo-apps.md` |
| Engine scheduling | Resource use | `docs/plan/14-resource-use.md` |
| Hidden space | Storage | `docs/plan/16-storage.md` |

`tools/check_docs.py` checks that every such reference leads to a heading or bold lead-in in `docs/plan/`.
