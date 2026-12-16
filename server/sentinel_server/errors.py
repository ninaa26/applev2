"""Error reports (stage 17): with SENTINEL_SENTRY_DSN set, errors go to Sentry, which emails about new ones.

Both a request that fails and a worker step that logs an error (log.exception) are reported. Nothing is sent
when the DSN is empty, which is the default, or when the sentry extra isn't installed (`uv sync --extra sentry`).
No personal data: no user details, cookies, request bodies (form fields, passwords), query strings or
local variables in the stack traces; no performance tracing.
"""

from __future__ import annotations

import logging

from . import __version__
from .settings import get_settings

log = logging.getLogger(__name__)
_started = False


def start() -> bool:
    """Turn error reports on if a DSN is set. True when they are on."""
    global _started
    dsn = get_settings().sentry_dsn
    if not dsn or _started:
        return _started
    try:
        import sentry_sdk  # type: ignore[import-not-found, unused-ignore]  # the optional sentry extra
        from sentry_sdk.integrations.logging import LoggingIntegration  # type: ignore[import-not-found, unused-ignore]
    except ImportError:
        log.warning("SENTINEL_SENTRY_DSN is set but sentry-sdk isn't installed: `uv sync --extra sentry`")
        return False
    off = {"mode": "off"}
    sentry_sdk.init(dsn=dsn, release=f"apple-pi@{__version__}", traces_sample_rate=0.0,
                    # an error logged (the worker's log.exception) becomes an issue; ordinary logs aren't sent
                    integrations=[LoggingIntegration(level=None, event_level=logging.ERROR)],
                    data_collection={"user_info": False, "cookies": off, "http_bodies": [], "url_query_params": off,
                                     "stack_frame_variables": False})
    _started = True
    log.info("error reports go to Sentry")
    return True
