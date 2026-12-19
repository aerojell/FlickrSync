# FlickrSync 1.0.0

The first release. FlickrSync is a background app for Windows that uploads the photos and videos in your folders and external drives to one Flickr account. It skips what is already on Flickr, can run on several computers at once without uploading anything twice, and shows what it is doing in a dashboard in your browser.

## What it does

- **Watch** folders that keep getting new photos, or **Upload once** for archives, with optional tags.
- Skips what is already on Flickr, and lists every skipped file with the reason.
- Possible duplicates wait in **Review**, where you compare the pictures and decide.
- Converts HEIC photos to JPEG as it uploads them.
- External drives can come and go; their files wait until the drive is back, and a folder follows its drive to a new letter.
- Several computers share what they have uploaded through your Google Drive, and share one limit on Flickr calls (under 2,500 an hour).
- Automatic backups of its own data, with restore.
- Light and dark themes. The dashboard is served only to your own computer.
- A local API that lets companion photo apps ask for uploads or tell FlickrSync what to skip. It can only ask, never act.

## The safety rules

These are enforced in code and covered by tests (2,010 quick tests, plus slow soak and footprint tests, all passing for this release):

- **Nothing already on Flickr is changed.** No edits, tags, titles, moves, deletes, replacements or album changes. FlickrSync makes only three kinds of Flickr API call (check the login, list your photos, upload), and a test fails the build if the code names any other.
- **Upload permission only.** It asks Flickr for `write` access, never `delete`.
- **Your photo and video files are only read.** It writes to its own data folder, its own folder in Google Drive and, if you choose, a start-at-login entry.
- **Unsure matches are never uploaded on their own.** They wait in Review for you, or are skipped if you choose that setting.
- **People data is stripped by default.** Face areas and person names stored inside a photo are removed from the copy sent to Flickr. Your original files are never changed.
- **Other apps can only reduce uploads.** Files from companion apps can turn an upload into a skip; they can never start one.
- **Your databases never live in Google Drive.** Computers share small files, not databases.

## What it won't do

- **Names can still reach Flickr** in a file name (Flickr shows it as the title), a title or caption, or a video.
- **A photo's location goes to Flickr** with it, as the camera stored it.
- **It isn't a sync in both directions.** It doesn't download your library, and deleting a file on your computer changes nothing on Flickr.
- **It makes no albums.**
- **Windows only.** macOS and Linux are planned for a later version.
- **Telling look-alike photos apart is still being tested.** A photo already on Flickr that you have since cropped or heavily edited, and whose date differs by more than two days, can be uploaded again.
- **Videos with several look-alike candidates** go to Review, and you play each one by hand.

## Known issues

The full list is in [known issues](KNOWN-ISSUES.md) and [known limits](KNOWN-LIMITS.md). The ones that matter most:

- **One PNG on the trial drive never got Flickr's answer** after four tries, so it was left alone. FlickrSync's rule is never to guess after a lost answer, and no retry limit is built for version 1.
- **A first scan of a new folder can stick** until FlickrSync is restarted (seen once, not explained; logging added).
- **Two short display slips** after a Review decision (the status bar says *idle*, and the Review line is stale for a few minutes).
- **A *Finish about* date days away** can show on a computer that is mostly idle.
- **The top banner says Ready** while files are still unchecked.

## Checks left out of version 1

These were deferred on purpose. None can cause a duplicate upload or send people data.

- **Drive's old versions:** whether Drive keeps replaced files and counts them toward storage. If wrong, the Drive storage figure on Backups could read low.
- **Start at login after a real Windows sign-out:** untested. If FlickrSync isn't running after you sign back in, start it with `Start FlickrSync.cmd`.
- **Open full size on HEIC and TIFF** in Review: not yet seen. It affects only the Review screen.
- **By-hand and by-eye screen checks:** the new-computer banner's buttons, Setup after **This is a new computer**, and a few screens (Overview, Skipped, Folders, Review, Backups, Setup, Settings).
- **No real companion app has called the local API yet.**

## Tried on real services

FlickrSync was tried on two Windows computers with one Google Drive account and one Flickr account, including an external drive trial with a real folder of 339 files: 331 uploaded, 44 skipped as already on Flickr, none uploaded twice. Uploaded files were checked on Flickr: private, with only FlickrSync's own checksum and computer tags, and no names. The Drive space figure was checked against Google's own.

## Install

See the [README](../README.md): clone the repository, run `Start FlickrSync.cmd`, and follow the **Setup** tab. You need Windows, Python 3.14 or newer, Google Drive for desktop, and a Flickr API key (a paid Flickr Pro account is needed to create one).

## Flickr

This product uses the Flickr API but is not endorsed or certified by SmugMug, Inc.
