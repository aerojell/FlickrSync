"""Logging (PLAN.md -> *Engine scheduling* -> *Logging*, decision #77).

The standard ``logging`` module, one rotating file in the data folder (5 files of 5 MB, so at most
25 MB). INFO by default, so a quiet day writes little. ``--debug`` or ``FLICKRSYNC_DEBUG=1`` adds
detail; it is not a setting. Nothing is written until :func:`setup` is called, and never into the code
folder.
"""
import logging
import logging.handlers
import os
from pathlib import Path
from typing import Optional

LOG_NAME = "flickrsync"
LOG_FILE = "flickrsync.log"
MAX_BYTES = 5 * 1024 * 1024
BACKUPS = 4  #: plus the current file: 5 files of 5 MB
FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"
_HANDLER_TAG = "_flickrsync_file_handler"


def wants_debug(flag: bool = False) -> bool:
    return bool(flag) or os.environ.get("FLICKRSYNC_DEBUG", "").strip().lower() in ("1", "true", "yes", "on")


def setup(data_folder: Path, debug: bool = False) -> logging.Logger:
    """Send FlickrSync's log to ``<data folder>/flickrsync.log``. Safe to call again: it replaces its own
    handler and never adds a second one."""
    logger = logging.getLogger(LOG_NAME)
    for handler in list(logger.handlers):
        if getattr(handler, _HANDLER_TAG, False):
            logger.removeHandler(handler)
            handler.close()
    folder = Path(data_folder)
    folder.mkdir(parents=True, exist_ok=True)
    handler = logging.handlers.RotatingFileHandler(folder / LOG_FILE, maxBytes=MAX_BYTES, backupCount=BACKUPS,
                                                   encoding="utf-8", delay=True)
    handler.setFormatter(logging.Formatter(FORMAT))
    setattr(handler, _HANDLER_TAG, True)
    logger.addHandler(handler)
    logger.setLevel(logging.DEBUG if wants_debug(debug) else logging.INFO)
    logger.propagate = False
    return logger


def get(name: Optional[str] = None) -> logging.Logger:
    """A logger under ``flickrsync``. Without :func:`setup` it logs nothing (the standard "no handler"
    behaviour is silenced by a null handler on the parent)."""
    parent = logging.getLogger(LOG_NAME)
    if not parent.handlers:
        parent.addHandler(logging.NullHandler())
    return logging.getLogger(f"{LOG_NAME}.{name}" if name else LOG_NAME)
