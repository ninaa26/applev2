"""Push alerts to phones: subscribing, what each phone gets, and phones that are gone."""
from datetime import timedelta
from unittest import mock

from fastapi.testclient import TestClient
from sqlalchemy import select

from sentinel_server import auth, push, services
from sentinel_server.app import create_app
from sentinel_server.db import session_scope
from sentinel_server.models import Alert, AlertSeen, Farm, PushSub, User, utcnow

PASSWORD = "correct horse battery"
UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148 Safari/604.1"


def _alert(db, n=1, kind="threshold", minutes_ago=5):
    farm = db.scalar(select(Farm.id))
    rows = []
    for i in range(n):
        a = Alert(farm_id=farm, trap_id="T1", kind=kind, level="act", title=f"North gate is over {i}",
                  detail="6 this week", at=utcnow() - timedelta(minutes=minutes_ago), key=f"k{kind}{i}{minutes_ago}",
                  on=services.local_date(utcnow()))
        db.add(a)
        rows.append(a)
    db.flush()
    return rows


def _setup():
    with session_scope() as db:
        auth.add_user(db, "owner@farm.test", PASSWORD, name="Olive", farm_name="Apple Hill")
        services.create_trap(db, "T1", "North gate", "Block A")
        _alert(db, minutes_ago=30)  # from before the phone was on: never pushed
        user = db.scalar(select(User))
        push.subscribe(db, user.id, "https://push.example/abc", "p" * 87, "a" * 22, UA)
        return user.id


def test_a_phone_gets_new_alerts_once_and_old_ones_never():
    uid = _setup()
    with mock.patch.object(push, "webpush") as wp, session_scope() as db:
        assert push.send_due(db) == 0
        _alert(db)
        assert push.send_due(db) == 1
        assert '"title": "North gate is over 0"' in wp.call_args.args[1]
        assert '"url": "/traps/T1"' in wp.call_args.args[1]
        assert push.send_due(db) == 0  # once
        many = _alert(db, n=5, kind="silent")
        db.add(AlertSeen(alert_id=many[0].id, user_id=uid))
        db.flush()
        assert push.send_due(db) == 1 and '"title": "4 alerts"' in wp.call_args.args[1]  # more than 3: one message
        assert db.scalar(select(PushSub)).label == "iPhone"


def test_a_phone_that_is_gone_is_dropped():
    _setup()

    class Gone(push.WebPushException):
        def __init__(self):
            super().__init__("gone", response=mock.Mock(status_code=410))

    with mock.patch.object(push, "webpush", side_effect=Gone()), session_scope() as db:
        _alert(db)
        assert push.send_due(db) == 0 and db.scalar(select(PushSub)) is None


def test_turning_it_on_from_the_account_page():
    _setup()
    with TestClient(create_app()) as client:
        client.post("/login", data={"email": "owner@farm.test", "password": PASSWORD})
        page = client.get("/account").text
        assert 'id="push" data-key="' in page and "Turn on for this phone" in page and "iPhone" in page
        csrf = page.split('name="csrf" value="')[1].split('"')[0]
        r = client.post("/account/push", data={"csrf": csrf, "endpoint": "https://push.example/def", "p256dh": "k" * 87,
                                               "auth": "s" * 22}, headers={"User-Agent": "Mozilla/5.0 (Linux; Android 15) Chrome/131"})
        assert r.status_code == 200 and r.json()["label"] == "Android phone, Chrome"
        assert client.post("/account/push", data={"csrf": csrf, "endpoint": "http://x"}).status_code == 422
        with mock.patch.object(push, "webpush"):
            sid = r.json()["id"]
            assert "Sent a test to Android phone" in client.post(f"/account/push/{sid}/test", data={"csrf": csrf}).text
        client.post(f"/account/push/{sid}/remove", data={"csrf": csrf})
        assert "Android phone" not in client.get("/account").text
    assert len(push.public_key()) > 80
