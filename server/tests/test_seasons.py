"""Seasons: each trap's season total against the year before, by block; disrupted blocks against the rest;
first, sustained and peak catch; catch next to the block's damage; and the page (members only)."""
import itertools
from datetime import date, datetime, time, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select

from sentinel_server import auth, scouting, seasons, services
from sentinel_server.app import create_app
from sentinel_server.db import session_scope
from sentinel_server.models import Block, Capture, Track, WeatherDay, utcnow

PASSWORD = "correct horse battery"
_n = itertools.count()


def _photo(db, trap_id, day, moths=0):
    card = services.open_card(db, trap_id) or services.start_new_card(db, trap_id, at=datetime.combine(day, time(8)))
    at = datetime.combine(day, time(17))
    cap = Capture(trap_id=trap_id, card_id=card.id, uid=f"{trap_id}-{next(_n)}", captured_at=at, received_at=at,
                  image_path="x.jpg", status="processed", width=100, height=100)
    db.add(cap)
    db.flush()
    for _ in range(moths):
        db.add(Track(card_id=card.id, first_seen_at=at, last_seen_at=at, first_capture_id=cap.id, x1=0, y1=0, x2=1,
                     y2=1, status="confirmed", review_status="auto", species="CM", species_conf=0.95))


def _farm() -> int:
    """Last year (Y) and the year before: North gate (Block A, disrupted from Y) 4 then 12 CM, Shed (Block B) 10
    then 6. Returns Y."""
    y = services.local_date(utcnow()).year - 1
    with session_scope() as db:
        auth.add_user(db, "owner@farm.test", PASSWORD, name="Olive", farm_name="Apple Hill")
        services.create_trap(db, "T1", "North gate", "Block A")
        services.create_trap(db, "T2", "Shed", "Block B")
        a = db.scalar(select(Block).where(Block.name == "Block A"))
        a.disrupted, a.disrupted_on = True, date(y, 4, 1)
        _photo(db, "T1", date(y - 1, 6, 10), 4)
        _photo(db, "T2", date(y - 1, 6, 10), 10)
        for d, n in ((date(y, 6, 1), 1), (date(y, 6, 9), 3), (date(y, 6, 16), 6), (date(y, 6, 23), 2)):
            _photo(db, "T1", d, n)
        _photo(db, "T2", date(y, 7, 1), 6)
        scouting.record(db, a, "harvest", date(y, 9, 20), {"fruit": "200", "stings": "3", "entries": "1"}, None)
    return y


def test_two_seasons_by_block_with_the_flight_in_words():
    y = _farm()
    with session_scope() as db:
        blocks = seasons.build(db, services.camera_traps(db), "CM", y)
        assert [(b.name, b.per_trap, b.per_trap_last, b.disrupted, b.disrupted_last) for b in blocks] == [
            ("Block A", 12, 4, True, False), ("Block B", 6, 10, False, False)]
        gate = blocks[0].traps[0]
        assert (gate.first, gate.sustained, gate.peak_n) == (date(y, 6, 1), date(y, 6, 9), 6)
        assert gate.spread.startswith("Tight: most moths came within")
        assert scouting.share(blocks[0].harvest) == 2.0
        assert seasons.disruption(blocks) == {"on": 12, "off": 6, "n_on": 1, "n_off": 1, "on_last": None,
                                              "off_last": 7}  # nothing was disrupted the year before
        assert seasons.build(db, services.camera_traps(db), "OFM", y) == []


def test_change_in_words():
    assert seasons.change(12, 4) == "up 200%"
    assert seasons.change(6, 10) == "down 40%"
    assert seasons.change(10.5, 10) == "about the same"
    assert seasons.change(3, 0) == "none last year" and seasons.change(3, None) == ""
    assert seasons.flight([date(2026, 6, 1)])[2].startswith("Too few")


def test_the_page():
    y = _farm()
    with TestClient(create_app()) as client:
        client.post("/login", data={"email": "owner@farm.test", "password": PASSWORD})
        page = client.get(f"/seasons?year={y}").text
        assert "Block A carried the most: 12 a trap (up 200% on" in page
        assert "Disrupted blocks caught 12 a trap against 6 in the rest" in page and "Disruption isn't showing" in page
        assert "2.0% of 200 fruit" in page and "Fruit checks" not in page  # OFM fruit checks only for OFM
        assert client.get("/seasons?year=nonsense").status_code == 200
    with TestClient(create_app()) as visitor:
        assert visitor.get("/seasons", headers={"Tailscale-Funnel-Request": "1"}).status_code == 403


def _days(week: date, counts: list[int]) -> list[date]:
    """Catch dates: counts[i] moths on the Wednesday of the i-th week after `week`."""
    return [week + timedelta(weeks=i, days=3) for i, n in enumerate(counts) for _ in range(n)]


def test_flights_read_off_the_weekly_catch():
    mon = date(2026, 5, 4)
    one = _days(mon, [1, 4, 8, 3, 1, 0, 1])
    assert len(seasons.flights(one)) == 1  # a straggler after the fall isn't a flight
    two = _days(mon, [2, 6, 9, 2, 0, 1, 4, 7, 3])
    assert seasons.flights(two) == [date(2026, 5, 10), date(2026, 6, 21)]
    three = two + _days(mon + timedelta(weeks=9), [1, 0, 3, 5])
    assert len(seasons.flights(three)) == 3
    assert seasons.flights(_days(mon, [1, 0, 2])) == [date(2026, 5, 10)]  # too small to call two flights
    assert seasons.flights([]) == []


def test_the_model_check_on_two_traps():
    y = services.local_date(utcnow()).year - 1
    mon = date(y, 5, 4) - timedelta(days=date(y, 5, 4).weekday())
    with session_scope() as db:
        auth.add_user(db, "owner@farm.test", PASSWORD, name="Olive", farm_name="Apple Hill")
        services.create_trap(db, "T1", "North gate", "Block A", lure="OFM")
        services.create_trap(db, "T2", "Shed", "Block B", lure="OFM")
        for trap, counts in (("T1", [2, 6, 9, 2, 0, 1, 4, 7, 3]), ("T2", [0, 0, 2, 5, 3])):
            for d in _days(mon, counts):
                _photo(db, trap, d, 1)
        for t in db.scalars(select(Track)):
            t.species = "OFM"
        db.add_all(WeatherDay(day=mon + timedelta(days=i), tmax_f=75, tmin_f=55, source="newa:test")
                   for i in range(120))  # 20 DD45 a day
        db.flush()
        mc = seasons.model_check(db, services.camera_traps(db), "OFM", y, date(y + 1, 1, 1))
        gate, shed = mc["rows"]
        assert gate.biofix == mon + timedelta(days=3) and shed.biofix == mon + timedelta(weeks=2, days=3)
        assert mc["spread"] == 14 and mc["most_flights"] == 2
        # Degree days from the biofix through the Monday the second flight's week began, both days counted.
        assert gate.second_dd == 20 * (((gate.flights[1] - timedelta(days=6)) - gate.biofix).days + 1)
        assert gate.predicted == gate.biofix + timedelta(days=48)  # 965 DD at 20 a day: day 49
        assert gate.days_off == ((gate.flights[1] - timedelta(days=6)) - gate.predicted).days
