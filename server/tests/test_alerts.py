"""Alerts: each thing once (stage 8's "done when": a trap crossing its threshold is told once and not again the
next day), old things kept quiet, act standing in for watch, seen per person, and the page."""
import itertools
import re
from datetime import datetime, time, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from sentinel_server import alerts, auth, services
from sentinel_server.app import create_app
from sentinel_server.db import session_scope
from sentinel_server.models import Alert, AlertSeen, Capture, Track, Trap, User, utcnow
from sentinel_server.pipeline import worker

PASSWORD = "correct horse battery"
_n = itertools.count()


def _photo(db, trap_id, day, moths=0):
    card = services.open_card(db, trap_id) or services.start_new_card(db, trap_id, at=datetime.combine(day, time(8)))
    at = min(utcnow() - timedelta(minutes=5), datetime.combine(day, time(16)))
    cap = Capture(trap_id=trap_id, card_id=card.id, uid=f"{trap_id}-{day}-{moths}-{next(_n)}", captured_at=at, received_at=at,
                  image_path="x.jpg", status="processed", width=100, height=100)
    db.add(cap)
    db.flush()
    for _ in range(moths):
        db.add(Track(card_id=card.id, first_seen_at=at, last_seen_at=at, first_capture_id=cap.id, x1=0, y1=0, x2=1,
                     y2=1, status="confirmed", review_status="auto", species="CM", species_conf=0.95))


def _setup():
    today = services.local_date(utcnow())
    with session_scope() as db:
        auth.add_user(db, "owner@farm.test", PASSWORD, name="Olive", farm_name="Apple Hill")
        auth.add_user(db, "scout@farm.test", PASSWORD, name="Sam", role="scout")
        services.create_trap(db, "T1", "North gate", "Block A", kind="pi")
        services.create_trap(db, "T2", "Pond row", "Block A", kind="pi")
    return today


def _keys(db, kind):
    return list(db.scalars(select(Alert.key).where(Alert.kind == kind)))


def test_over_threshold_is_told_once_and_not_again_the_next_day():
    today = _setup()
    with session_scope() as db:
        _photo(db, "T1", today, moths=6)  # this week: over CM's act figure of 5
        _photo(db, "T2", today, moths=1)
        made = alerts.check(db)
        over = [a for a in made if a.kind == "threshold"]
        assert len(over) == 1 and over[0].trap_id == "T1" and over[0].level == "act" and not over[0].quiet
        assert "6 codling moth" in over[0].title and "act figure of 5" in over[0].title
        assert not _keys(db, "threshold")[0].endswith(":watch")  # straight to act: no watch alert as well
    with session_scope() as db:
        tomorrow = utcnow() + timedelta(days=1)
        assert [a for a in alerts.check(db, tomorrow) if a.kind == "threshold"] == []
        assert len(_keys(db, "threshold")) == 1
        assert alerts.check(db) == []  # and nothing at all the second time round
    assert worker.check_alerts() == 0


def test_watch_then_act_is_two_alerts():
    today = _setup()
    with session_scope() as db:
        _photo(db, "T1", today, moths=3)
        alerts.check(db)
        (key,) = _keys(db, "threshold")  # the photo's week (late at night UTC, it is still yesterday locally)
        assert key.startswith("threshold:T1:") and key.endswith(":watch")
        week = key.split(":")[2]
        _photo(db, "T1", today, moths=3)
        alerts.check(db)
        assert sorted(_keys(db, "threshold")) == [f"threshold:T1:{week}:act", f"threshold:T1:{week}:watch"]


def test_something_already_old_when_first_noticed_is_kept_quiet():
    today = _setup()
    with session_scope() as db:
        _photo(db, "T1", today - timedelta(days=20), moths=1)
        _photo(db, "T1", today, moths=0)
        first = [a for a in alerts.check(db) if a.kind == "first_catch"]
        assert len(first) == 1 and first[0].quiet  # caught 20 days ago: a fresh server says nothing
        assert all(r["alert"].kind != "first_catch" for r in alerts.listed(db, None, None))


def test_seen_is_per_person_and_the_page_groups_a_kind_on_a_day():
    today = _setup()
    with session_scope() as db:
        _photo(db, "T1", today, moths=6)
        _photo(db, "T2", today, moths=7)
        alerts.check(db)
        n_shown = len(alerts.listed(db, None, None))
    with TestClient(create_app()) as client:
        assert client.post("/login", data={"email": "owner@farm.test", "password": PASSWORD},
                           follow_redirects=False).status_code == 303
        page = client.get("/alerts").text
        assert "Over a threshold" in page and "2 traps, 2 new" in page and f"{n_shown} you haven" in page
        assert re.search(r'href="/alerts"[^>]*>.*?<span class="count">' + str(n_shown) + "</span>", page, re.S)
        csrf = re.search(r'name="csrf" value="([^"]+)"', page).group(1)
        assert client.post("/alerts/seen", data={"csrf": csrf, "all": "1"}, follow_redirects=False).status_code == 303
        assert "Nothing new." in client.get("/alerts").text
    with session_scope() as db:
        owner = db.scalar(select(User).where(User.email == "owner@farm.test"))
        scout = db.scalar(select(User).where(User.email == "scout@farm.test"))
        assert alerts.unseen_count(db, None, owner.id) == 0 and alerts.unseen_count(db, None, scout.id) == n_shown
        assert db.scalar(select(func.count()).select_from(AlertSeen)) == n_shown
    with TestClient(create_app()) as visitor:
        assert visitor.get("/alerts", headers={"Tailscale-Funnel-Request": "1"}).status_code == 403


def test_a_camera_that_stops_sending_photos():
    today = _setup()
    with session_scope() as db:
        for d in range(6, 0, -1):
            _photo(db, "T1", today - timedelta(days=d))
        later = utcnow() + timedelta(days=2)  # a photo a day for six days, then two days of nothing
        found = {f.kind: f for f in alerts.for_trap(db, db.get_one(Trap, "T1"), later)}
        assert "photos" in found and found["photos"].level == "fix"
        assert found["photos"].key.startswith("photos:T1:")
