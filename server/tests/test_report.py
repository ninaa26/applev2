"""The weekly report: what it says, the page, and the Monday email (once, to confirmed people and the farm's
report contact)."""
import email
import itertools
import re
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy import select

from sentinel_server import alert_mail, alerts, auth, report, services
from sentinel_server.app import create_app
from sentinel_server.db import session_scope
from sentinel_server.models import Capture, Farm, Track, User, utcnow
from sentinel_server.settings import get_settings

PASSWORD = "correct horse battery"
_n = itertools.count()


def _photo(db, trap_id, day, moths=0):
    card = services.open_card(db, trap_id) or services.start_new_card(db, trap_id, at=datetime.combine(day, time(8)))
    at = datetime.combine(day, time(17))  # noon-ish local: the same local day whatever the hour now
    cap = Capture(trap_id=trap_id, card_id=card.id, uid=f"{trap_id}-{next(_n)}", captured_at=at, received_at=at,
                  image_path="x.jpg", status="processed", width=100, height=100)
    db.add(cap)
    db.flush()
    for _ in range(moths):
        db.add(Track(card_id=card.id, first_seen_at=at, last_seen_at=at, first_capture_id=cap.id, x1=0, y1=0, x2=1,
                     y2=1, status="confirmed", review_status="auto", species="CM", species_conf=0.95))


def _local(day: date, hour: int) -> datetime:
    """That local day and hour, as the naive UTC the server keeps."""
    tz = ZoneInfo(get_settings().timezone)
    return datetime.combine(day, time(hour), tzinfo=tz).astimezone(UTC).replace(tzinfo=None)


def _outbox() -> list[email.message.Message]:
    box = get_settings().data_dir / "outbox"
    return [email.message_from_bytes(p.read_bytes()) for p in sorted(box.glob("*.eml"))] if box.exists() else []


def _farm() -> date:
    """Owner (confirmed), scout (not confirmed), two traps; last full week: North gate 6 CM, Pond row 1."""
    today = services.local_date(utcnow())
    week = report.last_full_week(today)
    with session_scope() as db:
        owner = auth.add_user(db, "owner@farm.test", PASSWORD, name="Olive", farm_name="Apple Hill")
        alert_mail.confirm(db, alert_mail.start_confirm(db, owner))
        auth.add_user(db, "scout@farm.test", PASSWORD, name="Sam", role="scout")
        services.create_trap(db, "T1", "North gate", "Block A", kind="pi")
        services.create_trap(db, "T2", "Pond row", "Block A", kind="pi")
        _photo(db, "T1", week - timedelta(days=2), moths=6)
        _photo(db, "T2", week - timedelta(days=2), moths=1)
        _photo(db, "T1", week - timedelta(days=9), moths=2)
    return week


def test_the_report_puts_traps_over_threshold_first_with_last_weeks_count():
    week = _farm()
    with session_scope() as db:
        alerts.check(db)
        r = report.build(db, db.get_one(Farm, 1), week)
        assert [ln.trap.id for ln in r.lines] == ["T1", "T2"] and r.lines[0].level.state == "act"
        assert (r.lines[0].count, r.lines[0].last, r.lines[1].last) == (6, 2, None)
        assert r.pests == [{"pest": "CM", "label": "Codling moth", "traps": 2, "reporting": 2, "total": 7, "act": 1,
                            "watch": 0}]
        assert any("North gate: 6 codling moth" in a.title for a in r.highlights)
        body = report.text(r)
        assert "Codling moth: 7 in 2 of 2 traps, 1 at or over the act figure" in body
        assert "- North gate, Codling moth: 6, 2 - over the act figure" in body
        assert "- Pond row, Codling moth: 1, no photo" in body
        older = report.build(db, db.get_one(Farm, 1), week - timedelta(weeks=3))
        assert all(not ln.outlook and not ln.todo[1:] for ln in older.lines)  # no "as of today" lines on old weeks


def test_sent_once_on_monday_morning_to_confirmed_people_and_the_contact():
    week = _farm()
    monday = week + timedelta(days=1)
    with session_scope() as db:
        db.get_one(Farm, 1).report_to = "educator@cornell.test"
        assert report.send_due(db, _local(monday, 6)) == 0  # before 7
        assert report.send_due(db, _local(monday, 7)) == 2  # owner + contact; the scout hasn't confirmed
        assert report.send_due(db, _local(monday, 9)) == 0  # once
        assert report.send_due(db, _local(monday + timedelta(days=1), 7)) == 0  # not on Tuesday
    sent = _outbox()
    assert sorted(m["To"] for m in sent) == ["educator@cornell.test", "owner@farm.test"]
    assert sent[0]["Subject"] == f"Apple Hill: the week of {week - timedelta(days=6):%b %-d} to {week:%b %-d}"
    with session_scope() as db:  # the owner turns it off
        owner = db.scalar(select(User).where(User.email == "owner@farm.test"))
        alert_mail.save(db, owner.id, "digest", 7, [], weekly=False)
        assert report.recipients(db, db.get_one(Farm, 1)) == ["educator@cornell.test"]


def test_the_page_and_the_contact():
    week = _farm()
    with TestClient(create_app()) as client:
        client.post("/login", data={"email": "owner@farm.test", "password": PASSWORD})
        page = client.get("/report").text
        assert f"Apple Hill, {week - timedelta(days=6):%b %-d} to {week:%b %-d, %Y}" in page
        assert "North gate" in page and "Print or save as PDF" in page and "owner@farm.test." in page
        assert client.get(f"/report?week={week - timedelta(weeks=1)}").status_code == 200
        assert client.get("/report?week=soon").status_code == 422
        csrf = re.search(r'name="csrf" value="([^"]+)"', page).group(1)
        r = client.post("/report/contact", data={"csrf": csrf, "email": "not an address"}, follow_redirects=False)
        assert "error=" in r.headers["location"]
        client.post("/report/contact", data={"csrf": csrf, "email": "Educator@Cornell.test"})
        assert 'value="educator@cornell.test"' in client.get("/report").text
    with TestClient(create_app()) as scout:
        scout.post("/login", data={"email": "scout@farm.test", "password": PASSWORD})
        page = scout.get("/report").text
        assert "North gate" in page and "Who gets it" not in page and "<form method=\"post\"" not in page
        csrf = re.search(r'name="csrf" value="([^"]+)"', scout.get("/account").text).group(1)
        assert scout.post("/report/contact", data={"csrf": csrf, "email": "x@y.test"}).status_code == 403
    with TestClient(create_app()) as visitor:
        assert visitor.get("/report", headers={"Tailscale-Funnel-Request": "1"}).status_code == 403
