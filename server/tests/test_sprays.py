"""Spray notes on a block: the reason kept with each (every trap's catch that week, biofix and DD), the marks and
the bar for the days it lasts on the traps' timing charts, who may add or take one off."""
import itertools
import re
from datetime import date, datetime, time, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select

from sentinel_server import auth, catches, chart, services, sprays
from sentinel_server.app import create_app
from sentinel_server.db import session_scope
from sentinel_server.models import Block, Capture, Event, Spray, Track, Trap, utcnow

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


def _farm() -> date:
    """North gate (CM) with 6 moths in the spray's week; Peach edge (OFM) in the same block. Returns the day."""
    today = services.local_date(utcnow())
    day = catches.week_ending(today) - timedelta(weeks=1)  # last Sunday
    with session_scope() as db:
        auth.add_user(db, "owner@farm.test", PASSWORD, name="Olive", farm_name="Apple Hill")
        auth.add_user(db, "consultant@farm.test", PASSWORD, name="Val", role="consultant")
        services.create_trap(db, "T1", "North gate", "Block A")
        services.create_trap(db, "T2", "Peach edge", "Block A", lure="OFM")
        _photo(db, "T1", day - timedelta(days=2), 6)
    return day


def test_the_reason_is_each_trap_for_the_pest_as_it_was():
    day = _farm()
    with session_scope() as db:
        block = db.scalar(select(Block))
        s = sprays.add(db, block, {"product": "  Altacor ", "pest": "CM", "lasts": "14"}, day, None)
        assert (s.product, s.lasts_days, sprays.until(s)) == ("Altacor", 14, day + timedelta(days=13))
        [r] = s.reason  # the OFM trap isn't part of a codling moth spray's reason
        assert (r["name"], r["catch"], r["level"]) == ("North gate", 6, "act")
        assert sprays.why(r).startswith("North gate: 6 that week (over the act figure)")
        other = sprays.add(db, block, {"product": "Captan", "pest": "", "lasts": ""}, day, None)
        assert other.reason == [] and sprays.until(other) is None
        assert [x.product for x in sprays.for_trap(db, db.get_one(Trap, "T2"))] == ["Captan"]
        for bad in ({"product": "", "pest": "CM"}, {"product": "X", "pest": "fungus"},
                    {"product": "X", "pest": "CM", "lasts": "0"}, {"product": "X", "pest": "CM", "lasts": "ninety"}):
            try:
                sprays.add(db, block, bad, day, None)
                raise AssertionError(bad)
            except ValueError:
                pass


def test_a_spray_is_a_mark_and_a_bar_on_the_chart():
    day = _farm()
    with session_scope() as db:
        sprays.add(db, db.scalar(select(Block)), {"product": "Altacor", "pest": "CM", "lasts": "3"}, day, None)
        c = chart.build(db, db.get_one(Trap, "T1"), day - timedelta(days=20), services.local_date(utcnow()))
        assert any(m.kind == "spray" and m.on == day for m in c.markers)
        assert c.covers[0][:2] == (day, min(day + timedelta(days=2), c.last_day))
        assert chart.geometry(c, 860)["covers"]


def test_the_block_page_adds_and_takes_off_sprays():
    day = _farm()
    with TestClient(create_app()) as client:
        client.post("/login", data={"email": "owner@farm.test", "password": PASSWORD})
        csrf = re.search(r'name="csrf" value="([^"]+)"', client.get("/account").text).group(1)
        r = client.post("/blocks/1/sprays", data={"csrf": csrf, "product": "Altacor", "pest": "CM", "on": str(day),
                                                   "lasts": "14"}, follow_redirects=False)
        assert r.headers["location"] == "/blocks/1#sprays"
        page = client.get("/blocks/1").text
        assert "Altacor for codling moth, lasts to" in page
        assert "Why: North gate: 6 that week" in page
        r = client.post("/blocks/1/sprays", data={"csrf": csrf, "product": "X", "pest": "CM",
                                                   "on": str(services.local_date(utcnow()) + timedelta(days=1))})
        assert r.status_code == 422
        with session_scope() as db:
            sid = db.scalar(select(Spray.id))
        client.post(f"/blocks/1/sprays/{sid}/remove", data={"csrf": csrf})
        assert "Altacor for codling" not in client.get("/blocks/1").text
        with session_scope() as db:
            assert [e.kind for e in db.scalars(select(Event).where(Event.kind.like("spray%")))] == [
                "spray_added", "spray_removed"]
    with TestClient(create_app()) as viewer:
        viewer.post("/login", data={"email": "consultant@farm.test", "password": PASSWORD})
        csrf = re.search(r'name="csrf" value="([^"]+)"', viewer.get("/account").text).group(1)
        assert viewer.post("/blocks/1/sprays", data={"csrf": csrf, "product": "X", "pest": "CM",
                                                      "on": str(day)}).status_code == 403


def test_the_trap_page_lays_sprays_and_a_what_if_over_the_stages():
    day = _farm()
    with session_scope() as db:
        trap = db.get_one(Trap, "T1")
        trap.biofix_date = day - timedelta(days=10)
        sprays.add(db, db.scalar(select(Block)), {"product": "Altacor", "pest": "CM", "lasts": "7"}, day, None)
    with TestClient(create_app()) as client:
        client.post("/login", data={"email": "owner@farm.test", "password": PASSWORD})
        page = client.get("/traps/T1").text
        assert "Sprays against the stages" in page and "<b>Altacor</b>" in page
        page = client.get(f"/traps/T1?try_on={day - timedelta(days=12)}&try_days=5").text
        assert 'role="status">Covers' in page or "outside the stages" in page
        assert "Give a date and a number of days." in client.get("/traps/T1?try_on=soon").text
    with TestClient(create_app()) as visitor:  # sprays are the farm's own; the public view has no forms
        page = visitor.get("/traps/T1", headers={"Tailscale-Funnel-Request": "1"}).text
        assert "Sprays against the stages" not in page and "try_on" not in page
