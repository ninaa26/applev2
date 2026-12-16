"""Lures: recorded like liners, days left from their type (or the farm's own figure), red on the Orchard page
once overdue, and one new lure for every trap of a pest in a block."""
import re
from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select

from sentinel_server import auth, services
from sentinel_server.app import create_app
from sentinel_server.db import session_scope
from sentinel_server.models import Block, Event, Farm, Lure, Trap, utcnow

PASSWORD = "correct horse battery"


def _today():
    return services.local_date(utcnow())


def _setup() -> None:
    with session_scope() as db:
        auth.add_user(db, "owner@farm.test", PASSWORD, name="Olive", farm_name="Apple Hill")
        auth.add_user(db, "scout@farm.test", PASSWORD, name="Sam", role="scout")
        auth.add_user(db, "advisor@farm.test", PASSWORD, name="Ada", role="consultant")
        for tid, lure in (("T1", "CM"), ("T2", "CM"), ("T3", "OFM")):
            services.create_trap(db, tid, f"Trap {tid}", "Block A", lure=lure, kind="pi")


def _login(client: TestClient, email: str) -> str:
    assert client.post("/login", data={"email": email, "password": PASSWORD}, follow_redirects=False).status_code == 303
    return re.search(r'name="csrf" value="([^"]+)"', client.get("/account").text).group(1)


def test_a_nine_week_old_lure_is_red_on_the_orchard_page():
    _setup()
    with session_scope() as db:
        services.record_lure(db, db.get_one(Trap, "T1"), "CM", "1X", _today() - timedelta(weeks=9))
        services.record_lure(db, db.get_one(Trap, "T2"), "CM", "10X", _today() - timedelta(days=16))
        services.record_lure(db, db.get_one(Trap, "T3"), "OFM", "1X", _today() - timedelta(days=3))
    with TestClient(create_app()) as client:
        _login(client, "scout@farm.test")
        page = client.get("/").text
        assert '<span class="ap-badge crit"' in page and "7 days overdue" in page  # 63 days, lasts 56
        assert '<span class="ap-badge warn"' in page and "5 days left" in page  # 10X lasts 21
        assert "Lures: 1 overdue, 1 due within a week, 1 fine." in page
        assert 'href="/traps/T1#lure">Record a new lure' in page
        trap = client.get("/traps/T1").text
        assert "in since" in trap and "an old lure draws fewer moths" in trap


def test_recording_a_new_lure_replaces_the_last():
    _setup()
    with session_scope() as db:
        services.record_lure(db, db.get_one(Trap, "T1"), "CM", "1X", _today() - timedelta(days=40))
    with TestClient(create_app()) as client:
        csrf = _login(client, "scout@farm.test")
        r = client.post("/traps/T1/lure", data={"csrf": csrf, "species": "OFM", "kind": "L2", "on": ""},
                        follow_redirects=False)
        assert r.status_code == 303
        assert client.post("/traps/T1/lure", data={"csrf": csrf, "species": "OFM", "kind": "10X"}).status_code == 422
        tomorrow = (_today() + timedelta(days=1)).isoformat()
        assert client.post("/traps/T1/lure", data={"csrf": csrf, "species": "CM", "kind": "1X", "on": tomorrow}).status_code == 422
        assert "New lure" in client.get("/history").text
        assert "Earlier lures" in client.get("/traps/T1").text
    with session_scope() as db:
        lures = list(db.scalars(select(Lure).where(Lure.trap_id == "T1").order_by(Lure.id)))
        assert [(lu.kind, lu.taken_out_on) for lu in lures] == [("1X", _today()), ("L2", None)]
        assert db.get_one(Trap, "T1").lure == "OFM"  # the trap's pest follows its lure
        assert lures[1].user_id is not None


def test_one_new_lure_for_every_codling_moth_trap_in_a_block():
    _setup()
    with session_scope() as db:
        block_id = db.scalar(select(Block.id))
    with TestClient(create_app()) as client:
        csrf = _login(client, "scout@farm.test")
        page = client.get(f"/blocks/{block_id}").text
        assert "New lure in the 2 codling moth traps" in page and "New lure in the 1 oriental fruit moth trap" in page
        r = client.post(f"/blocks/{block_id}/lure", data={"csrf": csrf, "species": "CM", "kind": "10X"},
                        follow_redirects=False)
        assert r.status_code == 303
        assert client.post(f"/blocks/{block_id}/lure", data={"csrf": csrf, "species": "OBLR", "kind": "OBLR"}).status_code == 422
    with session_scope() as db:
        assert {lu.trap_id for lu in db.scalars(select(Lure))} == {"T1", "T2"}
        assert len(list(db.scalars(select(Event).where(Event.kind == "lure_changed")))) == 2


def test_a_farm_sets_how_long_its_lures_last():
    _setup()
    with session_scope() as db:
        services.record_lure(db, db.get_one(Trap, "T1"), "CM", "1X", _today() - timedelta(days=40))
    with TestClient(create_app()) as client:
        csrf = _login(client, "owner@farm.test")
        assert "16 days left" in client.get("/traps/T1").text
        form = {"csrf": csrf, "days_1X": "42", "days_10X": "21", "days_L2": "56", "days_CM-DA": "56", "days_OBLR": "28"}
        assert client.post("/manage/lure-days", data=form, follow_redirects=False).status_code == 303
        assert "2 days left" in client.get("/traps/T1").text
        assert "usually 56" in client.get("/manage").text
        assert client.post("/manage/lure-days", data={**form, "days_1X": "0"}).status_code == 422
    with session_scope() as db:
        assert db.scalar(select(Farm.lure_days)) == {"1X": 42}  # only what differs from the usual figure
    with TestClient(create_app()) as client:
        csrf = _login(client, "scout@farm.test")
        assert client.post("/manage/lure-days", data=form).status_code == 403


def test_consultants_see_lures_but_record_none():
    _setup()
    with TestClient(create_app()) as client:
        csrf = _login(client, "advisor@farm.test")
        page = client.get("/traps/T1").text
        assert "No lure recorded yet" in page and "Record a new lure" not in page
        assert client.post("/traps/T1/lure", data={"csrf": csrf, "species": "CM", "kind": "1X"}).status_code == 403
