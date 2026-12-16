"""Is a Flickr copy the same picture as a local file? (PLAN.md -> Duplicate detection, 7; decision #228)

Both are turned upright, made grey and ``SIDE`` x ``SIDE``; the score is the mean difference (0 to 255), the smallest
over the four quarter turns. Everything is held in memory and nothing is written. A picture that can't be compared
fairly (transparent, more than 8 bits a channel, very large, damaged) gives ``None``, never a score.

Needs Pillow (``flickrsync.heic``); imported only when first used. Python 3.14+.
"""
from __future__ import annotations

import io
import os
import threading
from typing import Any, Callable, Optional

from flickrsync import heic

SIDE = 128
DIFFERENT_AT = 12  #: a score this high or higher is a different picture (measured: same 0.2 to 1.0, others 16 or more)
_PLAIN_MODES = ("RGB", "L", "CMYK", "YCbCr", "P", "1")
_one_at_a_time = threading.Lock()

Score = Callable[[bytes], Optional[float]]


def _small(source: Any) -> Optional[Any]:
    """The picture at ``source`` (a path or a file object) as a small upright grey one, or ``None``."""
    Image = heic._load()
    Image.MAX_IMAGE_PIXELS = heic.MAX_PIXELS
    with Image.open(source) as img:
        if img.width * img.height > heic.FULL_MAX_PIXELS:
            return None
        if img.format in ("JPEG", "MPO"):  # MPO: many cameras' JPEGs
            img.draft("RGB", (SIDE * 4, SIDE * 4))  # decoded smaller: much less memory
        if img.mode not in _PLAIN_MODES or "transparency" in img.info:
            return None
        img.load()
        return heic._upright(img).convert("L").resize((SIDE, SIDE))


def _difference(a: Any, b: Any) -> float:
    from PIL import Image, ImageChops, ImageStat
    turns = (None, Image.Transpose.ROTATE_90, Image.Transpose.ROTATE_180, Image.Transpose.ROTATE_270)
    return min(ImageStat.Stat(ImageChops.difference(a, b if t is None else b.transpose(t))).mean[0] for t in turns)


def comparer(path: "os.PathLike[str] | str") -> Optional[Score]:
    """A function that scores other pictures' bytes against the file at ``path``; ``None`` if that file can't be
    compared (no Pillow, can't be opened)."""
    if not heic.available():
        return None
    try:
        with _one_at_a_time:
            mine = _small(os.fspath(path))
    except Exception:  # damaged or unsupported: the decoders raise many kinds
        return None
    if mine is None:
        return None

    def score(data: bytes) -> Optional[float]:
        try:
            with _one_at_a_time:
                theirs = _small(io.BytesIO(data))
                return None if theirs is None else _difference(mine, theirs)
        except Exception:
            return None

    return score
