"""Blocks: made from the name typed on a trap, edited by owners, shown with their traps and Cornell's placement
advice, and moving a trap between them."""
import re

from fastapi.testclient import TestClient
from sqlalchemy import select

from sentinel_server import auth, services
from sentinel_server.app import create_app
from sentinel_server.db import session_scope
from sentinel_server.models import Block, Event, Trap

PASSWORD = "correct horse battery"


def _setup() -> int:
    with session_scope() as db:
        auth.add_user(db, "owner@farm.test", PASSWORD, name="Olive", farm_name="Apple Hill")
        auth.add_user(db, "scout@farm.test", PASSWORD, name="Sam", role="scout")
        auth.add_user(db, "advisor@farm.test", PASSWORD, name="Ada", role="consultant")
        services.create_trap(db, "T1", "North gate", "Block A", kind="pi")
        services.create_trap(db, "T2", "Pond row", " block  a", lure="OFM", kind="pi")
        services.create_trap(db, "T3", "Hedge", kind="pi")
        return db.scalar(select(Block.id))


def _login(client: TestClient, email: str) -> str:
    assert client.post("/login", data={"email": email, "password": PASSWORD}, follow_redirects=False).status_code == 303
    return re.search(r'name="csrf" value="([^"]+)"', client.get("/account").text).group(1)


def test_a_block_is_made_once_from_the_name_on_a_trap():
    block_id = _setup()
    with session_scope() as db:
        assert db.scalar(select(Block.name)) == "Block A" and len(list(db.scalars(select(Block)))) == 1
        assert {t.id: t.block_id for t in db.scalars(select(Trap))} == {"T1": block_id, "T2": block_id, "T3": None}
        assert db.get_one(Block, block_id).farm_id is not None
        assert db.scalar(select(Event.payload).where(Event.kind == "block_added")) == {"note": "Block A"}


def test_an_owner_fills_in_a_block_and_sees_the_advice():
    block_id = _setup()
    with TestClient(create_app()) as owner:
        csrf = _login(owner, "owner@farm.test")
        page = owner.get(f"/blocks/{block_id}").text
        assert "North gate" in page and "Pond row" in page and "Hedge" not in page
        assert "1 codling moth trap, 1 oriental fruit moth trap" in page and "Cultivar not entered" in page
        r = owner.post(f"/blocks/{block_id}", data={"csrf": csrf, "name": "Block A", "cultivar": "Honeycrisp",
                                                   "acres": "12", "disrupted": "1", "disruption_product": "Isomate CM",
                                                   "disrupted_on": "2026-05-01"}, follow_redirects=False)
        assert r.status_code == 303
        page = owner.get(f"/blocks/{block_id}").text
        assert "Honeycrisp, 12 acres" in page and "Isomate CM" in page and "since May 1, 2026" in page
        assert "this 12-acre block needs 3 and has 2" in page
        assert "Block A" in owner.get("/manage").text and "Honeycrisp" in owner.get("/manage").text
        assert "Block changed" in owner.get("/history").text
        assert owner.post(f"/blocks/{block_id}", data={"csrf": csrf, "name": "Block A", "acres": "lots"}).status_code == 422
        r = owner.post(f"/blocks/{block_id}", data={"csrf": csrf, "name": "Block A", "cultivar": "Honeycrisp", "acres": "12"},
                       follow_redirects=False)
        assert r.status_code == 303  # disruption off: its product and date go too
    with session_scope() as db:
        block = db.get_one(Block, block_id)
        assert not block.disrupted and block.disruption_product == "" and block.disrupted_on is None


def test_moving_a_trap_and_adding_blocks():
    block_id = _setup()
    with TestClient(create_app()) as owner:
        csrf = _login(owner, "owner@farm.test")
        owner.post("/traps/T3/block", data={"csrf": csrf, "block": "Block B"})
        owner.post("/traps/T1/block", data={"csrf": csrf, "block": ""})
        r = owner.post("/blocks", data={"csrf": csrf, "name": "Block C"}, follow_redirects=False)
        assert r.status_code == 303
        new_id = int(r.headers["location"].rsplit("/", 1)[1])
        r = owner.post(f"/blocks/{new_id}", data={"csrf": csrf, "name": "block b"})
        assert r.status_code == 422 and "already has a block called block b" in r.text
        assert "Moved to a block" in owner.get("/history").text
    with session_scope() as db:
        b = db.scalar(select(Block).where(Block.name == "Block B"))
        assert db.get_one(Trap, "T3").block_id == b.id and db.get_one(Trap, "T1").block_id is None
        assert db.get_one(Trap, "T2").block_id == block_id


def test_only_owners_change_blocks():
    block_id = _setup()
    for email in ("scout@farm.test", "advisor@farm.test"):
        with TestClient(create_app()) as client:
            csrf = _login(client, email)
            page = client.get(f"/blocks/{block_id}")
            assert page.status_code == 200 and "North gate" in page.text and "Block details" not in page.text
            assert client.post(f"/blocks/{block_id}", data={"csrf": csrf, "name": "X"}).status_code == 403
            assert client.post("/traps/T1/block", data={"csrf": csrf, "block": "X"}).status_code == 403
            assert client.post("/blocks", data={"csrf": csrf, "name": "X"}).status_code == 403
    with session_scope() as db:
        assert db.get_one(Block, block_id).name == "Block A"
