"""A trap's liners: dates, catch against the lure that was in with each, last photo, and the time-lapse of one
liner (the last good photo of each day, with the count as of it)."""
import itertools
from datetime import datetime, timedelta

from fastapi.testclient import TestClient

from sentinel_server import auth, liners, services
from sentinel_server.app import create_app
from sentinel_server.db import session_scope
from sentinel_server.models import Capture, Track, Trap

PASSWORD = "correct horse battery"
_n = itertools.count()


def _photo(db, trap_id, at, species=(), status="processed"):
    card = services.open_card(db, trap_id)
    cap = Capture(trap_id=trap_id, card_id=card.id, uid=f"{trap_id}-{next(_n)}", captured_at=at, received_at=at,
                  image_path=f"p{next(_n)}.jpg", status=status, width=100, height=100)
    db.add(cap)
    db.flush()
    for sp in species:
        db.add(Track(card_id=card.id, first_seen_at=at, last_seen_at=at, first_capture_id=cap.id, x1=0, y1=0, x2=1,
                     y2=1, status="confirmed", review_status="auto", species=sp, species_conf=0.95))
    return cap


def _trap():
    """Liner 1 (CM lure): two days, 2 CM and another moth. Liner 2 went in with an OFM lure: 1 OFM, 1 CM."""
    d0 = datetime(2026, 6, 1, 12)
    with session_scope() as db:
        auth.add_user(db, "owner@farm.test", PASSWORD, name="Olive", farm_name="Apple Hill")
        services.create_trap(db, "T1", "North gate", "Block A")
        services.start_new_card(db, "T1", at=d0 - timedelta(hours=4))
        _photo(db, "T1", d0, ["CM"])
        _photo(db, "T1", d0 + timedelta(hours=5), ["other_moth"])  # the day's last photo
        _photo(db, "T1", d0 + timedelta(days=1), ["CM"])
        _photo(db, "T1", d0 + timedelta(days=1, hours=3), status="failed")  # not a frame
        services.start_new_card(db, "T1", at=d0 + timedelta(days=7), lure="OFM")
        _photo(db, "T1", d0 + timedelta(days=8), ["OFM", "CM"])


def test_each_liner_against_its_own_lure_newest_first():
    _trap()
    with session_scope() as db:
        trap = db.get_one(Trap, "T1")
        new, old = liners.history(db, trap)
        assert (new.number, new.lure, new.pest, new.all_moths, new.end) == (2, "OFM", 1, 2, None)
        assert (old.number, old.lure, old.pest, old.all_moths, old.photos) == (1, "CM", 2, 3, 3)
        assert old.end == new.start and old.days == 7
        frames = liners.frames(db, trap, old.card)
        assert [(f.day.day, f.pest, f.all_moths) for f in frames] == [(1, 1, 2), (2, 2, 3)]


def test_the_pages():
    _trap()
    with TestClient(create_app()) as client:
        client.post("/login", data={"email": "owner@farm.test", "password": PASSWORD})
        assert "Every liner, and watch one fill" in client.get("/traps/T1").text
        page = client.get("/traps/T1/liners").text
        assert page.index("Liner 2") < page.index("Liner 1") and "In the trap" in page
        with session_scope() as db:
            first = min(c.id for c in db.get_one(Trap, "T1").cards)
        page = client.get(f"/traps/T1/liners/{first}").text
        assert "Liner 1 of 2" in page and "day 2 of 2: 2 of its pest, 3 moths in all" in page
        assert client.get("/traps/T1/liners/9999").status_code == 404
