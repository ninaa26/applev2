"""Seasons: each trap's season total against the year before, by block; disrupted blocks against the rest;
first, sustained and peak catch; catch next to the block's damage; and the page (members only)."""
import itertools
from datetime import date, datetime, time

from fastapi.testclient import TestClient
from sqlalchemy import select

from sentinel_server import auth, scouting, seasons, services
from sentinel_server.app import create_app
from sentinel_server.db import session_scope
from sentinel_server.models import Block, Capture, Track, utcnow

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
