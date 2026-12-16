"""The farm biofix page: a cell per block and pest, a block without a biofix standing out, several set at once
(and cleared), and a trap hung after its block's biofix taking the block's date."""
import re
from datetime import datetime, time, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from sentinel_server import auth, biofix, services
from sentinel_server.app import create_app
from sentinel_server.db import session_scope
from sentinel_server.models import Capture, Event, Track, Trap, utcnow

PASSWORD = "correct horse battery"


def _photo(db, trap_id, day, moths=0, uid=""):
    card = services.open_card(db, trap_id) or services.start_new_card(db, trap_id)
    at = datetime.combine(day, time(16))
    cap = Capture(trap_id=trap_id, card_id=card.id, uid=uid or f"{trap_id}-{day}", captured_at=at, received_at=at,
                  image_path="x.jpg", status="processed", width=100, height=100)
    db.add(cap)
    db.flush()
    for _ in range(moths):
        db.add(Track(card_id=card.id, first_seen_at=at, last_seen_at=at, first_capture_id=cap.id, x1=0, y1=0, x2=1,
                     y2=1, status="confirmed", review_status="auto", species="CM", species_conf=0.95))


def _setup():
    """Block A: T1 (CM) catching 2 a week from `start` (its biofix), T2 (CM) hung 20 days later.
    Block B: T3 (CM) with no catches, T4 (OFM)."""
    today = services.local_date(utcnow())
    if today.timetuple().tm_yday < 130:
        pytest.skip("needs a season of at least four months so far")
    start = today - timedelta(days=100)
    start -= timedelta(days=start.weekday())  # a Monday
    with session_scope() as db:
        auth.add_user(db, "owner@farm.test", PASSWORD, name="Olive", farm_name="Apple Hill")
        auth.add_user(db, "advisor@farm.test", PASSWORD, name="Ada", role="consultant")
        for tid, block, lure in (("T1", "Block A", "CM"), ("T2", "Block A", "CM"), ("T3", "Block B", "CM"),
                                 ("T4", "Block B", "OFM")):
            services.create_trap(db, tid, f"Trap {tid}", block, kind="pi")
            db.get_one(Trap, tid).lure = lure
        for week in range(3):
            _photo(db, "T1", start + timedelta(days=7 * week), moths=2)
        _photo(db, "T2", start + timedelta(days=20))
        _photo(db, "T3", start)
    return today, start


def _login(client, email="owner@farm.test") -> str:
    assert client.post("/login", data={"email": email, "password": PASSWORD}, follow_redirects=False).status_code == 303
    return re.search(r'name="csrf" value="([^"]+)"', client.get("/account").text).group(1)


def test_a_trap_hung_after_the_block_s_biofix_takes_the_block_s_date():
    _, start = _setup()
    with session_scope() as db:
        t1, t2 = services.phenology_status(db, db.get_one(Trap, "T1")), services.phenology_status(db, db.get_one(Trap, "T2"))
        assert t1["biofix"] == start and t1["biofix_from"] is None
        assert t2["biofix"] == start and t2["biofix_from"].id == "T1" and t2["hung"] == start + timedelta(days=20)
        assert t2["dd"] == t1["dd"]  # same place, same weather, same clock
        db.get_one(Trap, "T2").biofix_date = start + timedelta(days=3)  # a person's date still wins
        assert services.phenology_status(db, db.get_one(Trap, "T2"))["biofix_from"] is None
    with session_scope() as db:
        db.get_one(Trap, "T2").biofix_date = None
    with TestClient(create_app()) as client:
        _login(client)
        assert "after the flight had begun" in client.get("/traps/T2").text


def test_the_page_shows_each_block_and_pest_and_marks_a_missing_one():
    _, start = _setup()
    with session_scope() as db:
        t = biofix.table(db)
    cells = {(r["block"].name, c.pest): c for r in t["rows"] for c in r["cells"]}
    assert cells[("Block A", "CM")].biofix == start and cells[("Block A", "CM")].how in ("catches", "mixed")
    assert not cells[("Block A", "OFM")].traps and cells[("Block B", "CM")].biofix is None and t["started"] == {"CM"}
    with TestClient(create_app()) as client:
        _login(client)
        page = client.get("/biofix").text
        assert 'class="missing"' in page and "No trap" in page and 'name="cell"' in page
        assert start.strftime("%b %-d") in page


def test_set_several_at_once_then_clear():
    today, start = _setup()
    with session_scope() as db:
        b = {blk.name: blk.id for blk in services.blocks(db)}
    with TestClient(create_app()) as client:
        token = _login(client)
        when = start + timedelta(days=5)
        r = client.post("/biofix", data={"csrf": token, "cell": [f"{b['Block B']}:CM", f"{b['Block B']}:OFM"],
                                         "date": when.isoformat(), "action": "set"}, follow_redirects=False)
        assert r.status_code == 303 and r.headers["location"] == "/biofix?changed=2"
        with session_scope() as db:
            assert db.get_one(Trap, "T3").biofix_date == when and db.get_one(Trap, "T4").biofix_date == when
            assert db.scalar(select(Event).where(Event.trap_id == "T3", Event.kind == "biofix_set")) is not None
        assert "2 traps changed" in client.get("/biofix?changed=2").text
        bad = client.post("/biofix", data={"csrf": token, "cell": f"{b['Block B']}:CM",
                                           "date": (today + timedelta(days=1)).isoformat(), "action": "set"})
        assert bad.status_code == 422 and "up to today" in bad.text
        assert client.post("/biofix", data={"csrf": token, "date": when.isoformat()}).status_code == 422
        r = client.post("/biofix", data={"csrf": token, "cell": f"{b['Block B']}:CM", "action": "clear"},
                        follow_redirects=False)
        assert r.headers["location"] == "/biofix?changed=1"
        with session_scope() as db:
            assert db.get_one(Trap, "T3").biofix_date is None and db.get_one(Trap, "T4").biofix_date == when


def test_who_can_see_and_set_it():
    _setup()
    with TestClient(create_app()) as visitor:
        assert visitor.get("/biofix", headers={"Tailscale-Funnel-Request": "1"}).status_code == 403
    with TestClient(create_app()) as client:
        token = _login(client, "advisor@farm.test")
        page = client.get("/biofix").text
        assert "Biofix" in page and 'name="cell"' not in page
        assert client.post("/biofix", data={"csrf": token, "cell": "1:CM", "date": "2020-01-01"}).status_code == 403
