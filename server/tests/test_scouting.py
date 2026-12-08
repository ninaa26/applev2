"""Scouting checks on a block: bloom stages (one date per stage a season), OFM fruit checks with their reading,
harvest damage kept across years, and who may record them."""
import re
from datetime import date, timedelta

from fastapi.testclient import TestClient

from sentinel_server import auth, scouting, services
from sentinel_server.app import create_app
from sentinel_server.db import session_scope
from sentinel_server.models import Block, ScoutCheck, utcnow

PASSWORD = "correct horse battery"


def _farm():
    with session_scope() as db:
        auth.add_user(db, "owner@farm.test", PASSWORD, name="Olive", farm_name="Apple Hill")
        auth.add_user(db, "scout@farm.test", PASSWORD, name="Sam", role="scout")
        services.create_trap(db, "T1", "North gate", "Block A", kind="pi")


def _login(client, who="owner@farm.test"):
    client.post("/login", data={"email": who, "password": PASSWORD})
    return re.search(r'name="csrf" value="([^"]+)"', client.get("/account").text).group(1)


def test_a_bloom_stage_entered_twice_keeps_the_later_date():
    _farm()
    with session_scope() as db:
        block = db.get_one(Block, 1)
        scouting.record(db, block, "bloom", date(2026, 5, 1), {"stage": "pink"}, None)
        scouting.record(db, block, "bloom", date(2026, 5, 3), {"stage": "pink"}, None)
        scouting.record(db, block, "bloom", date(2025, 5, 5), {"stage": "pink"}, None)  # last year's stays
        got = scouting.for_block(db, block, 2026)
        assert [(k, c.on if c else None) for k, _, c in got["bloom"]] == [
            ("green_tip", None), ("pink", date(2026, 5, 3)), ("bloom", None), ("petal_fall", None)]
        assert db.query(ScoutCheck).count() == 2


def test_fruit_checks_read_against_two_and_five_percent():
    _farm()
    with session_scope() as db:
        block = db.get_one(Block, 1)
        low, mid, high = (scouting.record(db, block, "ofm_fruit", date(2026, 7, 10), {"fruit": "100", "damaged": n}, None)
                          for n in ("1", "5", "6"))
        assert [scouting.reading(c)[0] for c in (low, mid, high)] == ["ok", "watch", "act"]
        assert scouting.summary(high) == "6 of 100 fruit damaged (6.0%)"
        for bad in ({"fruit": "10", "damaged": "11"}, {"fruit": "0", "damaged": "0"}, {"fruit": "ten", "damaged": "1"}):
            try:
                scouting.record(db, block, "ofm_fruit", date(2026, 7, 10), bad, None)
                raise AssertionError(bad)
            except ValueError:
                pass
        h = scouting.record(db, block, "harvest", date(2025, 9, 20), {"fruit": "500", "stings": "4", "entries": ""}, None)
        assert scouting.share(h) == 0.8
        assert scouting.for_block(db, block, 2026)["harvest"] == [h]  # harvests from every year


def test_the_block_page_records_checks_and_only_members_who_act_may():
    _farm()
    today = services.local_date(utcnow())
    with TestClient(create_app()) as scout:
        csrf = _login(scout, "scout@farm.test")
        r = scout.post("/blocks/1/scout", data={"csrf": csrf, "kind": "ofm_fruit", "on": str(today), "fruit": "200",
                                                "damaged": "12"}, follow_redirects=False)
        assert r.status_code == 303 and r.headers["location"] == "/blocks/1#scouting"
        page = scout.get("/blocks/1").text
        assert "12 of 200 fruit" in page and "Over 5% damaged" in page and "OFM fruit check" in scout.get("/history").text
        r = scout.post("/blocks/1/scout", data={"csrf": csrf, "kind": "ofm_fruit", "on": str(today + timedelta(days=1)),
                                                "fruit": "1", "damaged": "0"})
        assert r.status_code == 422 and "hasn&#39;t come yet" in r.text
        r = scout.post("/blocks/1/scout", data={"csrf": csrf, "kind": "harvest", "on": str(today), "fruit": "5",
                                                "stings": "4", "entries": "4"})
        assert r.status_code == 422 and "can&#39;t add up to more" in r.text
    with TestClient(create_app()) as visitor:
        page = visitor.get("/blocks/1", headers={"Tailscale-Funnel-Request": "1"})
        assert page.status_code == 403 or "<form" not in page.text
