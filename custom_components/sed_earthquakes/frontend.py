"""Serving of the bundled dashboard strategy.

The strategy file is served from this integration's frontend/ directory under
a static URL. Registering it as a Lovelace resource is deliberately left to
the user: an integration must not write into the Lovelace storage, which
belongs to the user's dashboard configuration. The README documents the
one-time registration.

The file is served with "Cache-Control: no-cache" (see static_files.py): the
browser asks on every page load whether it has changed, so an updated file
arrives on its own, without a version query string on the URL.
"""
from __future__ import annotations

from pathlib import Path

from homeassistant.core import HomeAssistant

from .const import DOMAIN
from .static_files import async_serve_files

FRONTEND_URL_BASE = f"/{DOMAIN}_files"
STRATEGY_FILENAME = "swiss-earthquakes-dashboard.js"
STRATEGY_URL = f"{FRONTEND_URL_BASE}/{STRATEGY_FILENAME}"
_SERVED_FLAG = f"{DOMAIN}_frontend_served"


async def async_serve_frontend(hass: HomeAssistant) -> None:
    """Serve the frontend/ directory under FRONTEND_URL_BASE.

    Idempotent per HA run; safe to call from every config entry setup."""
    if hass.data.get(_SERVED_FLAG):
        return
    hass.data[_SERVED_FLAG] = True

    frontend_dir = Path(__file__).parent / "frontend"
    await async_serve_files(hass, FRONTEND_URL_BASE, frontend_dir)
