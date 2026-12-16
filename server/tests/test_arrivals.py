"""When moths arrived: the gap between photos each one came in, by night or by day, and the first of the season."""
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient

from sentinel_server import arrivals, auth, services, sun
from sentinel_server.app import create_app
from sentinel_server.db import session_scope
from sentinel_server.models import Capture, Track, Trap, utcnow
from sentinel_server.settings import get_settings

PASSWORD = "correct horse battery"
Y = services.local_date(utcnow()).year  # the page shows this year's


def _utc(y, mo, d, h, mi=0) -> datetime:
    tz = ZoneInfo(get_settings().timezone)
    return datetime(y, mo, d, h, mi, tzinfo=tz).astimezone(UTC).replace(tzinfo=None)


def test_sunrise_and_sunset_at_ithaca():
    rise, set_ = sun.times(date(2026, 6, 21), 42.44, -76.50)
    assert abs(rise - datetime(2026, 6, 21, 9, 28)) < timedelta(minutes=5)  # 5:28 AM EDT
    assert abs(set_ - datetime(2026, 6, 22, 0, 47)) < timedelta(minutes=5)  # 8:47 PM EDT
    assert sun.times(date(2026, 6, 21), 80.0, 0.0) is None  # midnight sun


def _setup():
    with session_scope() as db:
        auth.add_user(db, "owner@farm.test", PASSWORD, name="Olive", farm_name="Apple Hill")
        services.create_trap(db, "T1", "North gate", "Block A")
        trap = db.get_one(Trap, "T1")
        trap.lat, trap.lon = 42.44, -76.50
        card = services.start_new_card(db, "T1", at=_utc(Y, 6, 9, 16))
        shots = {}
        for d, h, mi in [(9, 19, 30), (9, 22, 0), (10, 7, 0), (10, 10, 0), (10, 13, 0), (10, 16, 0)]:
            at = _utc(Y, 6, d, h, mi)
            cap = Capture(trap_id="T1", card_id=card.id, uid=f"u{d}{h}", captured_at=at, received_at=at,
                          image_path="x.jpg", status="processed", width=100, height=100)
            db.add(cap)
            db.flush()
            shots[(d, h)] = cap
        for key in [(9, 19), (10, 7), (10, 7), (10, 13)]:  # one before the first gap, two overnight, one by day
            cap = shots[key]
            db.add(Track(card_id=card.id, first_seen_at=cap.captured_at, last_seen_at=cap.captured_at,
                         first_capture_id=cap.id, x1=0, y1=0, x2=1, y2=1, status="confirmed", review_status="auto",
                         species="CM", species_conf=0.95))


def test_each_moth_by_its_gap():
    _setup()
    with session_scope() as db:
        got = arrivals.season(db, db.get_one(Trap, "T1"), Y)
        assert [a.when for a in got] == ["by the liner's first photo, Jun 9 7:30 PM", "the night of Jun 9 to 10",
                                         "the night of Jun 9 to 10", "Jun 10, 10 AM to 1 PM"]
        assert [a.by_day for a in got] == [False, False, False, True]
        s = arrivals.summary(db, db.get_one(Trap, "T1"), Y)
        assert s.total == 4 and s.daytime == 1 and s.first.when.startswith("by the liner's first photo")
        assert s.slots == [("10 PM to 7 AM", 2, False), ("10 AM to 1 PM", 1, True), ("before 7:30 PM", 1, False)]


def test_evening_gaps_are_never_by_day():
    where = (42.44, -76.50)
    assert not arrivals.by_day(_utc(2026, 6, 10, 16), _utc(2026, 6, 10, 19, 30), where)  # within 3 h of sunset
    assert arrivals.by_day(_utc(2026, 6, 10, 13), _utc(2026, 6, 10, 16), where)
    assert not arrivals.by_day(_utc(2026, 6, 10, 13), _utc(2026, 6, 10, 16), None)  # nowhere to work out the sun


def test_the_trap_page_says_when_they_arrived():
    _setup()
    with TestClient(create_app()) as client:
        client.post("/login", data={"email": "owner@farm.test", "password": PASSWORD})
        page = client.get("/traps/T1").text
    assert "When they arrived" in page


def test_photo_times_go_to_the_quarter_hour():
    assert arrivals._clock(datetime(2026, 6, 10, 22, 3)) == "10 PM"
    assert arrivals._clock(datetime(2026, 6, 10, 19, 32)) == "7:30 PM"
    assert arrivals._clock(datetime(2026, 6, 10, 6, 58)) == "7 AM"


def test_the_temperature_at_each_sunset():
    from sentinel_server import dusk

    # Ithaca, Jun 21: sunset at 00:47 UTC on the 22nd, so the hour nearest is 01:00 UTC
    hourly = {datetime(2026, 6, 22, 0): 70.0, datetime(2026, 6, 22, 1): 66.0, datetime(2026, 6, 22, 2): 62.0}
    assert dusk.at_sunset(hourly, 42.44, -76.50) == {date(2026, 6, 21): 66.0}


def test_cold_evenings_on_the_trap_page():
    from unittest import mock

    from sentinel_server import dusk

    _setup()
    today = services.local_date(utcnow())
    hourly = {}
    for i in range(1, 15):
        d = today - timedelta(days=i)
        rise_set = sun.times(d, 42.44, -76.50)
        hour = (rise_set[1] + timedelta(minutes=30)).replace(minute=0, second=0, microsecond=0)
        hourly[hour] = 50.0 if i <= 5 else 68.0
    with mock.patch.object(dusk, "_fetch", return_value=hourly), session_scope() as db:
        assert dusk.refresh(db) == 14
    with session_scope() as db:
        s = arrivals.summary(db, db.get_one(Trap, "T1"), today=today)
        assert len(s.nights) == 14 and s.cold == 5 and s.nights[-1].dusk_f == 50.0
    with TestClient(create_app()) as client:
        client.post("/login", data={"email": "owner@farm.test", "password": PASSWORD})
        page = client.get("/traps/T1").text
    assert "5 of the last 14 evenings were under 60 °F at sunset" in page and "not fewer moths" in page
