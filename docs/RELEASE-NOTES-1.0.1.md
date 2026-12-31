# FlickrSync 1.0.1

Fixes for upload safety and retries, found after 1.0.0. Update every computer that runs FlickrSync.

## What's fixed

- **A possible duplicate upload** when many items on Flickr shared a file's name or date: only 40 were looked at. Up to 250 of each kind are now looked at, and if there are more, the file waits in **Review** (or is skipped with the *skip* setting).
- **Pause uploads** is now kept over a restart, until you press **Resume uploads**.
- **One file is no longer retried for ever.** A file that can't be read, or whose uploads Flickr never confirms, becomes a Problem for you to decide.
- **A file is sent only if it still has the content that was checked.** One that changed under the same size and time is checked again.
- **A skipped local copy is checked again** when the other file is edited or deleted before it is sent.
- **Lost answers from Flickr:** an upload no longer goes over a connection that has been sitting idle, which made uploads fail.

Files already in Review are checked once more after you update.

## How to update

1. Press **Pause uploads**, or quit FlickrSync.
2. Run `git pull` in the code folder (or unpack a newer zip over it).
3. Run `Start FlickrSync.cmd` again. If you pressed **Pause uploads**, press **Resume uploads** when you're ready.

The database format hasn't changed.

**Going back to 1.0.0:** press **Pause uploads** as soon as it starts. It doesn't keep the pause, and it checks the files waiting in Review again with the old limit of 40.

## Known issues

The full list is in [known issues](KNOWN-ISSUES.md) and [known limits](KNOWN-LIMITS.md). New or worth repeating:

- **After restoring the database from a backup,** a file that was uploaded and then edited since the backup could release its local copy to be uploaded; only the library list on Flickr then stands in the way.
- **A skipped local copy can stay skipped** when the other file is a Problem or was skipped for another reason.
- **The retry limits are covered by automated tests only,** not yet tried in the running app.
- **A first scan of a new folder can stick** until FlickrSync is restarted (seen once, not explained).
- **A name can still reach Flickr** in a file name, title, caption or video, and a photo's location goes with it.

The [1.0.0 notes](RELEASE-NOTES-1.0.0.md) say what FlickrSync does and its safety rules.

## Flickr

This product uses the Flickr API but is not endorsed or certified by SmugMug, Inc.
