"""The canteen's clock: Lagos time (APP_TIMEZONE), whatever time zone the server itself runs in.

Vercel's servers run on UTC, so date.today()/datetime.now() would be an hour behind Lagos and the day would
change at 1 am. Everything that needs "today" or "now" calls these instead.
"""
from datetime import datetime
from zoneinfo import ZoneInfo

from flask import current_app, has_app_context

DEFAULT_TZ = "Africa/Lagos"


def local_now():
    """Current Lagos date-time (naive, so it compares with stored DATE/TIME values)."""
    name = current_app.config.get("APP_TIMEZONE", DEFAULT_TZ) if has_app_context() else DEFAULT_TZ
    return datetime.now(ZoneInfo(name)).replace(tzinfo=None)


def local_today():
    return local_now().date()
