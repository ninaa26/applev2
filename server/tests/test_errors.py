"""Error reports go to Sentry only when a DSN is set, without personal data."""
import logging

import pytest

from sentinel_server import errors
from sentinel_server.settings import get_settings


def test_nothing_is_sent_without_a_dsn():
    assert get_settings().sentry_dsn == ""
    assert errors.start() is False


def test_a_logged_error_is_reported_with_no_personal_data(monkeypatch):
    sentry_sdk = pytest.importorskip("sentry_sdk")
    sent = []
    monkeypatch.setattr(get_settings(), "sentry_dsn", "https://key@o1.ingest.sentry.io/1")
    monkeypatch.setattr(errors, "_started", False)
    assert errors.start() is True
    try:
        sentry_sdk.get_client().transport.capture_envelope = sent.append
        try:
            raise RuntimeError("weather lookup failed")
        except RuntimeError:
            logging.getLogger("sentinel_server.pipeline.worker").exception("spray weather failed")
        sentry_sdk.flush()
        events = [i.payload.json for e in sent for i in e.items if i.type == "event"]
        assert events and events[0]["logentry"]["message"] == "spray weather failed"
        options = sentry_sdk.get_client().options["data_collection"]
        assert options["user_info"] is False and options["http_bodies"] == [] and options["stack_frame_variables"] is False
    finally:
        sentry_sdk.init(dsn=None)
