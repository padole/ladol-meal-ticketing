"""The canteen's clock: Lagos time (APP_TIMEZONE), whatever time zone the server itself runs in.

Vercel's servers run on UTC, so date.today()/datetime.now() would be an hour behind Lagos and the day would
change at 1 am. Everything that needs "today" or "now" calls these instead.
"""
from datetime import datetime
from functools import lru_cache
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from flask import current_app, has_app_context

DEFAULT_TZ = "Africa/Lagos"


@lru_cache(maxsize=8)
def zone(name):
    """ZoneInfo for the name; an unknown/mistyped APP_TIMEZONE falls back to Lagos (logged) instead of crashing."""
    try:
        return ZoneInfo((name or DEFAULT_TZ).strip())
    except (ZoneInfoNotFoundError, ValueError):
        if has_app_context():
            current_app.logger.warning("APP_TIMEZONE %r is not a valid time zone - using %s", name, DEFAULT_TZ)
        return ZoneInfo(DEFAULT_TZ)


def local_now():
    """Current Lagos date-time (naive, so it compares with stored DATE/TIME values)."""
    name = current_app.config.get("APP_TIMEZONE", DEFAULT_TZ) if has_app_context() else DEFAULT_TZ
    return datetime.now(zone(name)).replace(tzinfo=None)


def local_today():
    return local_now().date()
