"""Alerts by email: nothing before the address is confirmed, each alert once, the digest at the person's hour,
their choice of kinds, and wording that fits how many traps tripped."""
import email
import re
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy import select

from sentinel_server import alert_mail, alerts, auth, services
from sentinel_server.app import create_app
from sentinel_server.db import session_scope
from sentinel_server.models import Alert, AlertPref, User, utcnow
from sentinel_server.settings import get_settings

PASSWORD = "correct horse battery"


def _outbox() -> list[email.message.Message]:
    box = get_settings().data_dir / "outbox"
    return [email.message_from_bytes(p.read_bytes()) for p in sorted(box.glob("*.eml"))] if box.exists() else []


def _alerts(db, n: int, kind: str = "threshold") -> None:
    """n traps on the owner's farm, each with one fresh alert of this kind."""
    for i in range(1, n + 1):
        if db.get(services.Trap, f"T{i}") is None:
            services.create_trap(db, f"T{i}", f"Row {i}", "Block A", kind="pi")
        db.add(Alert(key=f"{kind}:T{i}:{utcnow():%H%M%S%f}", farm_id=1, trap_id=f"T{i}", kind=kind, level="act",
                     title=f"Row {i}: 6 codling moth in the week, over the act figure of 5",
                     detail="Cornell's figure for a trap a week.", on=services.local_date(utcnow()), at=utcnow()))
    db.flush()


def _owner(db, how="each", confirm=True) -> User:
    user = auth.add_user(db, "owner@farm.test", PASSWORD, name="Olive", farm_name="Apple Hill")
    alert_mail.save(db, user.id, how, 7, list(alerts.KINDS))
    if confirm:
        alert_mail.confirm(db, alert_mail.start_confirm(db, user))
    return user


def _at_local_hour(hour: int) -> datetime:
    """Today at this local hour, as the naive UTC the server keeps."""
    tz = ZoneInfo(get_settings().timezone)
    local = datetime.combine(datetime.now(tz).date(), time(hour), tzinfo=tz)
    return local.astimezone(UTC).replace(tzinfo=None)


def test_nothing_goes_to_an_address_that_isnt_confirmed():
    with session_scope() as db:
        _owner(db, confirm=False)
        _alerts(db, 1)
        assert alert_mail.send_due(db) == 0
    assert _outbox() == []


def test_each_alert_is_emailed_once_and_not_again_the_next_day():
    with session_scope() as db:
        _owner(db, how="each")
        _alerts(db, 1)
        assert alert_mail.send_due(db) == 1
        assert alert_mail.send_due(db) == 0
        assert alert_mail.send_due(db, utcnow() + timedelta(days=1)) == 0
    (msg,) = _outbox()
    assert msg["To"] == "owner@farm.test" and msg["Subject"].startswith("Row 1: 6 codling moth")
    assert "Cornell's figure" in msg.get_payload()


def test_an_alert_already_marked_seen_or_of_an_unwanted_kind_isnt_sent():
    with session_scope() as db:
        user = _owner(db, how="each")
        _alerts(db, 1)
        alerts.mark_seen(db, user.id, list(db.scalars(select(Alert.id))), None)
        _alerts(db, 1, kind="lure")
        alert_mail.save(db, user.id, "each", 7, ["threshold"])
        assert alert_mail.send_due(db) == 0


def test_the_digest_waits_for_the_persons_hour_and_goes_once_a_day():
    with session_scope() as db:
        user = _owner(db, how="digest")
        alert_mail.save(db, user.id, "digest", 9, list(alerts.KINDS))
        _alerts(db, 1)
        assert alert_mail.send_due(db, _at_local_hour(8)) == 0  # before 9
        assert alert_mail.send_due(db, _at_local_hour(9)) == 1
        _alerts(db, 1)
        assert alert_mail.send_due(db, _at_local_hour(10)) == 0  # today's has gone; this one waits for tomorrow
        assert alert_mail.send_due(db, _at_local_hour(9) + timedelta(days=1)) == 1
    assert [m["Subject"].startswith("Row 1") for m in _outbox()] == [True, True]


def test_many_traps_get_one_line_and_few_get_their_details():
    with session_scope() as db:
        _owner(db, how="each")
        _alerts(db, 2)
        alert_mail.send_due(db)
        _alerts(db, 5, kind="lure")
        alert_mail.send_due(db)
    two, five = _outbox()
    assert two["Subject"] == "2 alerts: 2 over a threshold"
    assert "Row 1: 6 codling moth" in two.get_payload() and "Row 2: 6 codling moth" in two.get_payload()
    assert five["Subject"] == "5 alerts: 5 lure due"
    body = five.get_payload()
    assert "Lure due (5 traps)" in body and "- Row 1, Row 2, Row 3, Row 4, Row 5" in body
    assert body.count("Cornell's figure") == 1


def test_choices_and_confirming_on_the_account_page():
    with session_scope() as db:
        auth.add_user(db, "owner@farm.test", PASSWORD, name="Olive", farm_name="Apple Hill")
    with TestClient(create_app()) as client:
        client.post("/login", data={"email": "owner@farm.test", "password": PASSWORD})
        page = client.get("/account").text
        assert "Nothing is emailed until you confirm" in page and 'value="digest" checked' in page
        csrf = re.search(r'name="csrf" value="([^"]+)"', page).group(1)
        r = client.post("/account/alerts", data={"csrf": csrf, "how": "each", "hour": "6", "kinds": ["threshold", "lure"]})
        assert r.status_code == 200 and "Saved" in r.text
        assert client.post("/account/alerts", data={"csrf": csrf, "how": "loud", "hour": "6"}).status_code == 422
        r = client.post("/account/confirm-email", data={"csrf": csrf})  # no mail server in tests: the link is shown
        link = re.search(r'href="(http[^"]+/confirm-email/[^"]+)"', r.text).group(1)
        path = "/confirm-email/" + link.rsplit("/", 1)[1]
    with TestClient(create_app()) as stranger:  # opened on a phone that isn't logged in
        assert "Email confirmed" in stranger.get(path).text
        assert stranger.get(path).status_code == 404  # once
    with session_scope() as db:
        p = db.get_one(AlertPref, 1)
        assert (p.how, p.hour, p.kinds, p.confirmed_email) == ("each", 6, ["threshold", "lure"], "owner@farm.test")
