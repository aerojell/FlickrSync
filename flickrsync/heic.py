"""HEIC -> JPEG conversion, entirely in memory (PLAN.md -> HEIC conversion).

Pillow and pillow-heif are optional and live in FlickrSync's own venv. They are
imported only when a HEIC is first converted or thumbnailed, never at start-up
(about 25-30 MB saved on a computer with no HEIC work). The original file is
only read; nothing is written to disk, not even a temporary file.

Standard library only apart from those two, which are imported inside functions.
Python 3.14+.
"""
from __future__ import annotations

import importlib.util
import io
import os
import threading
from typing import NamedTuple, Optional

QUALITY = 95
THUMB_QUALITY = 80
ORIENTATION_TAG = 0x0112
#: Refuse absurd pictures before decoding (a 200-megapixel image is ~800 MB decoded).
MAX_PIXELS = 150_000_000
FULL_MAX_PIXELS = 60_000_000  #: a larger HEIC or TIFF isn't decoded to be looked at full size

_load_lock = threading.Lock()
_loaded = False


class HeicUnavailable(Exception):
    """Pillow or pillow-heif isn't installed. The file waits under Problems."""


class HeicError(Exception):
    """This file can't be converted (damaged, unsupported, or too large)."""


class Converted(NamedTuple):
    data: io.BytesIO  # positioned at 0, ready to stream
    size: int
    filename: str     # original stem + ".jpg"
    width: int
    height: int
    xmp: bytes = b""  # the HEIC's own XMP, for the names in it (the JPEG doesn't carry it)


def available() -> bool:
    """True if both libraries can be found. Finds them without importing them."""
    try:
        return (importlib.util.find_spec("PIL") is not None
                and importlib.util.find_spec("pillow_heif") is not None)
    except (ImportError, ValueError):
        return False


def _load():
    """Import the libraries on first use and register the HEIC opener (once)."""
    global _loaded
    with _load_lock:
        try:
            from PIL import Image
            import pillow_heif
        except ImportError as e:
            raise HeicUnavailable(f"HEIC support isn't installed ({e})") from None
        if not _loaded:
            pillow_heif.register_heif_opener()
            _loaded = True
    return Image


def _open(Image, path):
    Image.MAX_IMAGE_PIXELS = MAX_PIXELS
    try:
        img = Image.open(path)
        img.load()
    except Image.DecompressionBombError as e:
        raise HeicError(f"image too large: {e}") from None
    except HeicUnavailable:
        raise
    except Exception as e:  # damaged or unsupported file; the decoder raises many kinds
        raise HeicError(f"can't read HEIC: {e}") from None
    return img


def _upright_exif(img) -> Optional[bytes]:
    """The picture's EXIF with orientation reset to 1, so it isn't rotated twice.
    pillow-heif has already applied the HEIF rotation to the pixels."""
    raw = img.info.get("exif")
    if not raw:
        return None
    try:
        exif = img.getexif()
        exif[ORIENTATION_TAG] = 1
        return exif.tobytes()
    except Exception:
        return None  # keep the picture; a broken EXIF block isn't worth a failure


def _to_rgb(img):
    return img if img.mode == "RGB" else img.convert("RGB")


def _upright(img):
    """The picture turned the way its EXIF says (the same picture if there is nothing to turn)."""
    try:
        from PIL import ImageOps
        turned = ImageOps.exif_transpose(img)
    except Exception:
        return img
    return turned if turned is not None else img


def convert_to_jpeg(path: "os.PathLike[str] | str", *, quality: int = QUALITY,
                    data: Optional[bytes] = None) -> Converted:
    """Decode a HEIC and return a quality-95 JPEG in memory, keeping EXIF (date taken)
    and the colour profile. The title is the original stem (set by the caller from
    ``filename``). ``data`` is the file's content if it has already been read (and checked against its
    fingerprint); the file is then not opened. Raises HeicUnavailable or HeicError."""
    Image = _load()
    path = os.fspath(path)
    img = _open(Image, path if data is None else io.BytesIO(data))
    try:
        exif = _upright_exif(img)
        icc = img.info.get("icc_profile")
        xmp = img.info.get("xmp")
        rgb = _to_rgb(img)
        try:
            out = io.BytesIO()
            kw = {"format": "JPEG", "quality": quality}
            if exif:
                kw["exif"] = exif
            if icc:
                kw["icc_profile"] = icc
            try:
                rgb.save(out, **kw)
            except Exception as e:
                raise HeicError(f"can't write JPEG: {e}") from None
            w, h = rgb.size
        finally:
            if rgb is not img:
                rgb.close()
    finally:
        img.close()
    size = out.tell()
    out.seek(0)
    stem = os.path.splitext(os.path.basename(path))[0]
    return Converted(out, size, stem + ".jpg", w, h, xmp if isinstance(xmp, bytes) else b"")


def full_jpeg(path: "os.PathLike[str] | str") -> bytes:
    """The whole picture as an upright JPEG, for looking at a HEIC or TIFF full size in the browser."""
    Image = _load()
    Image.MAX_IMAGE_PIXELS = MAX_PIXELS
    try:
        with Image.open(os.fspath(path)) as probe:  # reads the header only
            pixels = probe.width * probe.height
    except Exception as e:
        raise HeicError(f"can't read the picture: {e}") from None
    if pixels > FULL_MAX_PIXELS:
        raise HeicError("too large to show full size")
    img = _open(Image, os.fspath(path))
    try:
        icc = img.info.get("icc_profile")
        rgb = _to_rgb(img)
        try:
            upright = _upright(rgb)
            try:
                out = io.BytesIO()
                upright.save(out, format="JPEG", quality=QUALITY, **({"icc_profile": icc} if icc else {}))
                return out.getvalue()
            finally:
                if upright is not rgb:
                    upright.close()
        finally:
            if rgb is not img:
                rgb.close()
    finally:
        img.close()


def thumbnail_jpeg(path: "os.PathLike[str] | str", max_side: int = 240) -> bytes:
    """A small JPEG for the Review tab. Pixels are already upright."""
    Image = _load()
    img = _open(Image, os.fspath(path))
    try:
        rgb = _to_rgb(img)
        try:
            upright = _upright(rgb)  # a JPEG's EXIF rotation; a HEIC is already upright
            try:
                upright.thumbnail((max_side, max_side))
                out = io.BytesIO()
                upright.save(out, format="JPEG", quality=THUMB_QUALITY)
                return out.getvalue()
            finally:
                if upright is not rgb:
                    upright.close()
        finally:
            if rgb is not img:
                rgb.close()
    finally:
        img.close()
