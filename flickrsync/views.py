"""Read-only data for the dashboard, one function per section (PLAN.md -> *Build order* 9, decision #100).

Nothing here changes anything, calls Flickr or touches a file; it only reads what the services already know, so it is
tested without HTTP. Each function returns small, JSON-able data. 9a has the ``app`` section; 9b to 9d add the tabs'.
"""
from __future__ import annotations

from typing import Any, Dict


def app_section(services: Any) -> Dict[str, Any]:
    """What the page header and the banners need: who this is and whether uploads are paused, and why."""
    engine = services.engine
    return {
        "version": services.version,
        "computer": services.computer_name,
        "running": bool(engine.running),
        "pause": engine.pause_reason(),
        "restart_pending": services.restart_ready.is_set(),
    }


def all_sections(services: Any) -> Dict[str, Any]:
    return {"app": app_section(services)}
