## HEIC conversion

- **Loaded only when needed.** Pillow and `pillow-heif` are imported the first time a HEIC needs converting, a Review thumbnail is made or a picture is compared (*Duplicate detection* 7), not at start-up. A computer with no HEIC work saves about 25–30 MB of memory. The daily health check only confirms they can be found, without loading them.
- Decoded with `pillow-heif`, rotation applied, saved as a quality-95 JPEG.
- EXIF orientation is reset so the image isn't rotated twice.
- EXIF and the color profile are kept, so Flickr shows the correct date taken. With people tags being removed, names are also taken out of the EXIF `XPKeywords` of the converted JPEG.
- The title is the original filename stem.
- The fingerprint tag uses the SHA-1 of the original HEIC. The file is read into memory once, checked against that fingerprint, and converted from those bytes (decision #277).

