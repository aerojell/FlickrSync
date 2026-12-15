"""The duplicate-matching rules (PLAN.md -> Duplicate detection, step 3), shared
by every Flickr app so they agree on what "the same item" is.

Pure functions, no I/O. The caller finds candidates (library items and
tombstones near the local file's date or with its name), and, when asked,
looks up the original file sizes of a few candidates with HEAD requests.

Rules, in order:

* **exact**: the local SHA-1 equals a candidate's ``flickrsync:sha1`` tag.
* **strong** (photo): date taken to the second, dimensions (either
  orientation), format and filename, with exactly one candidate.
* **heic**: a HEIC photo with date taken and dimensions, exactly one
  candidate. HEIC counts as JPG, because Flickr's copy of an iPhone upload
  is a converted JPEG.
* **video**: filename, date within 26 hours (time zones), compatible
  dimensions, exactly one candidate.
* **size**: among similar candidates, exactly one whose original size equals
  the local file's size.
* otherwise **review** if anything is similar (bursts, edited copies, several
  candidates), or **none**.

A photo that only shares its name and pixel size, while its date is more than 48
hours from the local file's, is weak (camera names repeat over the years): equal
size sends it to review, never to a skip; a different or unreported size rules it
out; beyond the size-check limit the date alone rules it out. A date within 14
hours of the item's upload time is one Flickr filled in, so it counts as unknown.
Tombstones keep no upload time, so this never applies to them.

Library items are tried before tombstones. A file that matches a deleted item
is reported with ``deleted=True``: "Deleted on Flickr", never re-uploaded
unless the user says so. Aliases (earlier dates and titles) count like the
current values.

Contains no Flickr method names. Standard library only; Python 3.14+.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

EXACT, STRONG, SIZE, HEIC, VIDEO = "exact", "strong", "size", "heic", "video"
REVIEW, NONE = "review", "none"
#: Results that mean "already on Flickr" (or "deleted from Flickr" with ``deleted``).
CERTAIN = (EXACT, STRONG, SIZE, HEIC, VIDEO)

#: Videos: the local date is the container's UTC time; Flickr's is wall-clock.
VIDEO_WINDOW = 26 * 3600
#: Most candidates whose sizes are checked for one file (HEAD requests are polite).
MAX_SIZE_CHECKS = 6
#: A name-only photo match dated further than this from the local file is weak.
NAME_ONLY_WINDOW = 48 * 3600
#: A date this close to the upload time was filled in by Flickr (any time zone).
UPLOAD_TIME_SLACK = 14 * 3600
#: In ``sizes``: asked, but there was no answer to go by (nothing to ask, or the original wasn't there). Unlike
#: ``None`` (the server answered and gave no size), it never rules a candidate out.
UNKNOWN_SIZE = -1
#: Videos: dimensions "compatible" if aspect ratios differ by at most this.
_ASPECT_TOLERANCE = 0.02

_FORMAT_ALIASES = {"jpeg": "jpg", "jpe": "jpg", "tif": "tiff", "heif": "heic", "hif": "heic", "qt": "mov", "m4v": "mp4"}


def norm_format(fmt: Optional[str]) -> Optional[str]:
    if not fmt:
        return None
    fmt = fmt.lower().lstrip(".")
    return _FORMAT_ALIASES.get(fmt, fmt)


#: Extensions removed when comparing names (a title like "Trip.v2" keeps its ".v2").
MEDIA_EXTENSIONS = frozenset({
    "jpg", "jpeg", "jpe", "png", "gif", "tif", "tiff", "heic", "heif", "hif", "webp", "bmp",
    "dng", "cr2", "cr3", "nef", "arw", "orf", "rw2", "raf",
    "mov", "mp4", "m4v", "avi", "mts", "m2ts", "3gp", "mpg", "mpeg", "wmv", "mkv", "qt",
})


def norm_name(name: Optional[str]) -> Optional[str]:
    """A filename or title for comparing: folded case, a photo or video
    extension removed, surrounding spaces stripped. Flickr's default title is
    the file name without its extension."""
    if name is None:
        return None
    name = name.strip()
    stem, ext = os.path.splitext(name)
    if stem and ext[1:].lower() in MEDIA_EXTENSIONS:
        name = stem
    name = name.strip().casefold()
    return name or None


@dataclass(frozen=True)
class Local:
    """What's known about a local file."""

    kind: str  #: ``photo`` or ``video``
    name: str  #: the file name, e.g. ``IMG_0042.JPG``
    format: Optional[str] = None  #: from the file's content, e.g. ``jpg``, ``heic``, ``mov``
    width: Optional[int] = None  #: as displayed (after EXIF rotation)
    height: Optional[int] = None
    taken: Optional[int] = None  #: wall-clock seconds; for videos the container's UTC time
    size: Optional[int] = None
    sha1: Optional[bytes] = None


@dataclass(frozen=True)
class Candidate:
    """A library item or a tombstone."""

    id: int
    media: str  #: ``photo`` or ``video``
    taken: Optional[int] = None
    taken_gran: Optional[int] = 0  #: 0 means exact; anything else can't confirm a date
    width: Optional[int] = None
    height: Optional[int] = None
    format: Optional[str] = None
    title: Optional[str] = None
    sha1: Optional[bytes] = None
    deleted: bool = False  #: a tombstone
    size: Optional[int] = None  #: original size, when already known (tombstones may have it)
    alias_taken: Tuple[int, ...] = ()
    alias_titles: Tuple[str, ...] = ()
    uploaded: Optional[int] = None  #: upload time (UTC seconds); tombstones have none


@dataclass(frozen=True)
class Result:
    how: str  #: one of :data:`CERTAIN`, ``review`` or ``none``
    id: Optional[int] = None  #: the matched item, for certain results
    deleted: bool = False  #: the match is a tombstone
    similar: Tuple[int, ...] = ()  #: for ``review``: the candidates to show
    need_sizes: Tuple[int, ...] = ()  #: look these sizes up, then call :func:`match` again
    ruled: Tuple[int, ...] = ()  #: similar items the size ruled out (a name-only match whose size differs)

    @property
    def certain(self) -> bool:
        return self.how in CERTAIN


# --------------------------------------------------------------------------- comparisons


def _dims_equal(a: Local, c: Candidate) -> bool:
    if not (a.width and a.height and c.width and c.height):
        return False
    return (a.width, a.height) in ((c.width, c.height), (c.height, c.width))


def _dims_compatible_video(a: Local, c: Candidate) -> bool:
    """Unknown dimensions don't rule a video out; otherwise equal either way,
    or the same shape (Flickr may report a re-encoded size)."""
    if not (a.width and a.height and c.width and c.height):
        return True
    if _dims_equal(a, c):
        return True
    ra = max(a.width, a.height) / min(a.width, a.height)
    rc = max(c.width, c.height) / min(c.width, c.height)
    return abs(ra - rc) <= _ASPECT_TOLERANCE * rc


def _dates(c: Candidate) -> Tuple[int, ...]:
    out = c.alias_taken
    if c.taken is not None and (c.taken_gran or 0) == 0:
        out = (c.taken,) + out
    return out


def _same_date(a: Local, c: Candidate) -> bool:
    return a.taken is not None and a.taken in _dates(c)


def _near_date(a: Local, c: Candidate) -> bool:
    return a.taken is not None and any(abs(a.taken - d) <= VIDEO_WINDOW for d in _dates(c))


def _same_name(a: Local, c: Candidate) -> bool:
    mine = norm_name(a.name)
    if mine is None:
        return False
    return any(norm_name(t) == mine for t in (c.title,) + c.alias_titles if t is not None)


def is_upload_time(taken: int, uploaded: Optional[int]) -> bool:
    """Is this "date taken" just the moment of upload?"""
    return bool(uploaded) and abs(taken - uploaded) <= UPLOAD_TIME_SLACK


def _far_name_only(a: Local, c: Candidate) -> bool:
    """A live photo sharing only name and pixel size, known to be from another time."""
    if a.kind != "photo" or c.deleted or a.taken is None or a.size is None or _same_date(a, c):
        return False
    if c.taken is None or (c.taken_gran or 0) != 0 or is_upload_time(c.taken, c.uploaded):
        return False  # its date is unknown
    return all(abs(a.taken - d) > NAME_ONLY_WINDOW for d in _dates(c) if not is_upload_time(d, c.uploaded))


def _format_key(fmt: Optional[str]) -> Optional[str]:
    fmt = norm_format(fmt)
    return "jpg" if fmt == "heic" else fmt


def _same_format(a: Local, c: Candidate) -> bool:
    fa, fc = _format_key(a.format), _format_key(c.format)
    return fa is not None and fa == fc


def _is_heic(a: Local) -> bool:
    return norm_format(a.format) == "heic"


# --------------------------------------------------------------------------- rules


def _certain_in(a: Local, group: Sequence[Candidate]) -> Optional[Tuple[str, Candidate]]:
    """The one certain metadata match in ``group``, if there is exactly one."""
    if a.kind == "photo":
        dated = [c for c in group if c.media == "photo" and _same_date(a, c) and _dims_equal(a, c)]
        strong = [c for c in dated if _same_format(a, c) and _same_name(a, c)]
        if len(strong) == 1:
            return STRONG, strong[0]
        if _is_heic(a) and len(dated) == 1:
            return HEIC, dated[0]
        return None
    videos = [c for c in group if c.media == "video" and _same_name(a, c) and _near_date(a, c)
              and _dims_compatible_video(a, c)]
    if len(videos) == 1:
        return VIDEO, videos[0]
    return None


def _similar(a: Local, group: Sequence[Candidate]) -> List[Candidate]:
    """Candidates worth a size check or a look in Review."""
    out = []
    for c in group:
        if c.media != a.kind:
            continue
        if a.kind == "photo":
            if _same_date(a, c) or (_same_name(a, c) and _dims_equal(a, c)):
                out.append(c)
        elif _same_name(a, c) or (_near_date(a, c) and _dims_equal(a, c)):
            out.append(c)
    return out


def match(local: Local, candidates: Iterable[Candidate], sizes: Optional[Mapping[int, Optional[int]]] = None) -> Result:
    """Apply the rules to one local file.

    ``sizes`` maps candidate IDs to their original file sizes: ``None`` if the
    server answered with no size, :data:`UNKNOWN_SIZE` if there was no answer to go by. If the result's ``need_sizes`` is not empty, look those up
    and call again with ``sizes``; until then the file isn't certain.
    """
    sizes = dict(sizes or {})
    cands = list(candidates)
    live = [c for c in cands if not c.deleted]
    gone = [c for c in cands if c.deleted]

    # Exact: the hidden fingerprint tag.
    if local.sha1 is not None:
        for group in (live, gone):
            hits = sorted((c for c in group if c.sha1 == local.sha1), key=lambda c: c.id)
            if hits:
                return Result(EXACT, hits[0].id, hits[0].deleted)

    for group in (live, gone):
        found = _certain_in(local, group)
        if found:
            return Result(found[0], found[1].id, found[1].deleted)

    similar = _similar(local, live) + _similar(local, gone)
    weak = {c.id for c in similar if _far_name_only(local, c)}
    ruled: Tuple[int, ...] = ()
    if weak:
        # the others get the size checks first, then the name-only ones closest in date
        similar.sort(key=lambda c: (True, min(abs(local.taken - d) for d in _dates(c))) if c.id in weak else (False, 0))

        def differs(c: Candidate) -> bool:
            if c.size is not None:
                return c.size != local.size
            return c.id in sizes and sizes[c.id] not in (local.size, UNKNOWN_SIZE)  # ``None``: Flickr reports no size

        kept = [c for i, c in enumerate(similar) if c.id not in weak or (i < MAX_SIZE_CHECKS and not differs(c))]
        ruled = tuple(c.id for c in similar if c not in kept)
        similar = kept
    if not similar:
        return Result(NONE, ruled=ruled)

    # Size check: exactly one similar candidate with the local file's size.
    if local.size is not None:
        checked = similar[:MAX_SIZE_CHECKS]
        known: Dict[int, Optional[int]] = {}
        need = []
        for c in checked:
            if c.size is not None:
                known[c.id] = c.size
            elif c.id in sizes:
                known[c.id] = sizes[c.id]
            else:
                need.append(c.id)
        for group in (live, gone):
            ids = {c.id for c in group}
            equal = [c for c in checked if c.id in ids and known.get(c.id) == local.size]
            if len(equal) == 1 and not need and equal[0].id not in weak:
                return Result(SIZE, equal[0].id, equal[0].deleted, ruled=ruled)
            if len(equal) > 1 or (equal and equal[0].id in weak):
                break  # identical sizes in several items, or only the size agrees: the user decides
        if need:
            return Result(REVIEW, similar=tuple(c.id for c in similar), need_sizes=tuple(need), ruled=ruled)
    return Result(REVIEW, similar=tuple(c.id for c in similar), ruled=ruled)


def local_twins(a: Local, b: Local) -> bool:
    """True if two local photos are the same shot: a HEIC and its exported JPG
    twin, matched by date taken and dimensions."""
    if a.kind != "photo" or b.kind != "photo" or a.taken is None or a.taken != b.taken:
        return False
    formats = {norm_format(a.format), norm_format(b.format)}
    if formats != {"heic", "jpg"}:
        return False
    if not (a.width and a.height and b.width and b.height):
        return False
    return (a.width, a.height) in ((b.width, b.height), (b.height, b.width))
