"""Swapping a dead camera while keeping the trap, starred traps, and the pre-season list."""
import json
import re
from datetime import date, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select

from sentinel_server import auth, fleet, services
from sentinel_server.app import create_app
from sentinel_server.db import session_scope
from sentinel_server.models import Capture, Event, PendingCamera, Trap, utcnow

PASSWORD = "correct horse battery"
SECRET = "K7QM3XTP9RWAB2CD"  # on the waiting camera's sticker


def _setup() -> None:
    """A hub with two cameras: T1 has a biofix and an old, low-battery photo; T2 has a lure in."""
    with session_scope() as db:
        auth.add_user(db, "owner@farm.test", PASSWORD, name="Olive", farm_name="Apple Hill")
        auth.add_user(db, "advisor@farm.test", PASSWORD, name="Ada", role="consultant")
        services.create_trap(db, "H1", "Barn", kind="hub")
        services.create_trap(db, "T1", "North gate", "Block A", kind="esp32", hub_id="H1")
        services.create_trap(db, "T2", "Pond row", "Block A", lure="OFM", kind="esp32", hub_id="H1")
        db.get_one(Trap, "T1").biofix_date = date(2026, 5, 20)
        card = services.start_new_card(db, "T1")
        db.add(Capture(trap_id="T1", card_id=card.id, uid="a", captured_at=utcnow() - timedelta(days=5),
                       image_path="x.jpg", battery_v=3.41, status="processed"))
        services.start_new_card(db, "T2")
        services.record_lure(db, db.get_one(Trap, "T2"), "OFM", "1X", services.local_date(utcnow()))
        db.add(PendingCamera(code="ABC123", hub_id="H1", fw="1.5.0", first_seen_at=utcnow(), last_seen_at=utcnow(),
                             proof=fleet.pairing_proof(fleet.pairing_key("ABC123", SECRET))))


def _login(client: TestClient, email: str) -> str:
    assert client.post("/login", data={"email": email, "password": PASSWORD}, follow_redirects=False).status_code == 303
    return re.search(r'name="csrf" value="([^"]+)"', client.get("/account").text).group(1)


def test_a_new_camera_takes_a_dead_one_s_place():
    _setup()
    with session_scope() as db:
        old_key = db.get_one(Trap, "T1").api_key_hash
    with TestClient(create_app()) as client:
        csrf = _login(client, "owner@farm.test")
        assert "in place of a dead camera" in client.get("/manage").text
        wrong = client.post("/manage/waiting/ABC123/swap", data={"csrf": csrf, "trap_id": "T1", "secret": "K7QM3XTP9RWAB2CE"})
        assert wrong.status_code == 422 and "check the sticker" in wrong.text
        r = client.post("/manage/waiting/ABC123/swap", data={"csrf": csrf, "trap_id": "T1", "secret": SECRET})
        assert r.status_code == 200 and "T1 added" in r.text
        assert client.post("/manage/waiting/ABC123/swap", data={"csrf": csrf, "trap_id": "T2", "secret": SECRET}).status_code == 422
        assert client.post("/manage/waiting/ZZZ999/swap", data={"csrf": csrf, "trap_id": "H1"}).status_code == 422
        assert "Camera swapped" in client.get("/traps/T1").text
    with session_scope() as db:
        trap = db.get_one(Trap, "T1")
        assert trap.api_key_hash != old_key and trap.firmware_version == "1.5.0"
        assert trap.biofix_date == date(2026, 5, 20) and trap.name == "North gate"  # kept
        row = db.get_one(PendingCamera, "ABC123")
        assert row.trap_id == "T1" and row.api_key is None  # goes to the camera via H1, sealed with its secret
        key = fleet.open_key(fleet.pairing_key("ABC123", SECRET), "T1", json.loads(row.sealed))
        assert services.hash_key(key) == trap.api_key_hash == row.key_hash


def test_starred_traps_go_first_for_whoever_starred_them():
    _setup()
    with TestClient(create_app()) as client:
        csrf = _login(client, "advisor@farm.test")  # a consultant can star: it changes nothing on the farm
        page = client.get("/").text
        assert page.index("North gate") < page.index("Pond row")
        r = client.post("/traps/T2/star", data={"csrf": csrf, "next": "/"}, follow_redirects=False)
        assert r.status_code == 303 and r.headers["location"] == "/"
        page = client.get("/").text
        assert page.index("Pond row") < page.index("North gate") and 'title="Starred"' in page
        assert 'aria-pressed="true"' in client.get("/traps/T2").text
    with TestClient(create_app()) as client:
        _login(client, "owner@farm.test")
        page = client.get("/").text
        assert page.index("North gate") < page.index("Pond row")  # Ada's star is hers
    with TestClient(create_app()) as client:
        csrf = _login(client, "advisor@farm.test")
        client.post("/traps/T2/star", data={"csrf": csrf})
        assert 'aria-pressed="false"' in client.get("/traps/T2").text


def test_the_pre_season_list():
    _setup()
    with TestClient(create_app()) as client:
        _login(client, "advisor@farm.test")
        page = client.get("/preseason").text
        assert "2 of 2 traps need something before the season" in page
        assert "Charge the battery (3.41 V)" in page and "Put in a lure and record it" in page  # T1
        assert "Check the camera: no recent photo" in page  # T2 has never sent one
        assert "Codling moth: by bloom" in page and "Oriental fruit moth: by pink" in page
        assert page.index("North gate") < page.index("Pond row")
    with TestClient(create_app()) as visitor:  # not logged in: a logged-in person sees their farm from anywhere
        assert visitor.get("/preseason", headers={"Tailscale-Funnel-Request": "1"}).status_code == 403
    with session_scope() as db:
        assert db.scalar(select(Event).where(Event.kind == "camera_swapped")) is None
