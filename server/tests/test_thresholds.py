"""Thresholds: watch and act per block and pest, the disruption rule, later OFM flights, the Modified PETE
window, saving them (with their history), and the colours and chip they drive."""
import re
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from sentinel_server import auth, services, thresholds
from sentinel_server.app import create_app
from sentinel_server.db import session_scope
from sentinel_server.models import Block, Capture, Event, Track, Trap, utcnow

PASSWORD = "correct horse battery"


def _setup(t1_moths: int = 6) -> None:
    """Block A: T1 (CM) with t1_moths today and T2 (CM) with none. A consultant on the farm."""
    now = utcnow() - timedelta(minutes=5)
    with session_scope() as db:
        auth.add_user(db, "owner@farm.test", PASSWORD, name="Olive", farm_name="Apple Hill")
        auth.add_user(db, "advisor@farm.test", PASSWORD, name="Ada", role="consultant")
        services.create_trap(db, "T1", "North gate", "Block A", kind="pi")
        services.create_trap(db, "T2", "Pond row", "Block A", kind="pi")
        for tid, n in (("T1", t1_moths), ("T2", 0)):
            card = services.start_new_card(db, tid)
            cap = Capture(trap_id=tid, card_id=card.id, uid=tid, captured_at=now, received_at=now, image_path="x.jpg",
                          status="processed", width=100, height=100)
            db.add(cap)
            db.flush()
            for _ in range(n):
                db.add(Track(card_id=card.id, first_seen_at=now, last_seen_at=now, first_capture_id=cap.id,
                             x1=0, y1=0, x2=1, y2=1, status="confirmed", review_status="auto", species="CM",
                             species_conf=0.95))


def _login(client: TestClient, email: str = "owner@farm.test") -> str:
    assert client.post("/login", data={"email": email, "password": PASSWORD}, follow_redirects=False).status_code == 303
    return re.search(r'name="csrf" value="([^"]+)"', client.get("/account").text).group(1)


def test_levels_against_cornell_s_figures():
    assert thresholds.level(5, "CM", None).state == "act"
    assert thresholds.level(3, "CM", None).state == "watch"
    assert thresholds.level(2, "CM", None).state == "ok"
    assert thresholds.level(None, "CM", None).state == ""  # not watched: no colour
    assert thresholds.level(20, "OFM", None).state == "watch"  # first flight: act at 30
    assert thresholds.level(20, "OFM", None, later_flight=True).state == "act"  # then 10
    assert thresholds.level(99, "OBLR", None).state == ""  # no trap threshold
    assert thresholds.level(1, "CM", None, masked=True).state == "disrupted"
    assert thresholds.level(0, "CM", None, masked=True).state == "ok"


def test_a_block_s_own_figures_are_saved_with_their_history():
    _setup()
    with session_scope() as db:
        block = db.scalar(select(Block).where(Block.name == "Block A"))
        with pytest.raises(ValueError, match="below act"):
            thresholds.set_for_block(db, block, {"CM": {"watch": 5, "act": 5}})
        thresholds.set_for_block(db, block, {"CM": {"watch": 2, "act": 4}, "OFM": dict(thresholds.DEFAULTS["OFM"])})
        assert block.thresholds == {"CM": {"watch": 2, "act": 4}}  # Cornell's OFM figures aren't copied in
        assert thresholds.level(4, "CM", block).state == "act"
        e = db.scalar(select(Event).where(Event.kind == "thresholds_set"))
        assert e.payload["old"]["CM"]["act"] == 5 and e.payload["new"]["CM"]["act"] == 4
        thresholds.set_for_block(db, block, {"CM": {"watch": 2, "act": 4}})  # no change: no new event
        assert len(thresholds.history(db, block)) == 1


def test_disruption_turns_any_catch_on_a_1x_lure_into_a_warning():
    _setup(t1_moths=1)
    with session_scope() as db:
        trap = db.get_one(Trap, "T1")
        assert not thresholds.masked(db, trap)
        trap.block.disrupted = True
        services.record_lure(db, trap, "CM", "1X", services.local_date(utcnow()))
        assert thresholds.rule(db, trap).level(1).state == "disrupted"
        services.record_lure(db, trap, "CM", "CM-DA", services.local_date(utcnow()))
        assert thresholds.rule(db, trap).level(1).state == "ok"  # a CM-DA lure is read against the figures


def test_a_week_over_threshold_opens_a_spray_window_200_to_250_dd_later():
    week = date(2026, 6, 7)
    days = {week + timedelta(days=i): (70.0, 50.0) for i in range(1, 40)}  # 10 DD50 a day
    [w] = thresholds.pete_windows({week: 6, week + timedelta(days=7): 2, week + timedelta(days=14): None}, 5, days,
                                  week + timedelta(days=22))
    assert w["week"] == week and w["state"] == "open" and w["opened"] == week + timedelta(days=20)
    [w] = thresholds.pete_windows({week: 6}, 5, days, week + timedelta(days=30))
    assert w["state"] == "past" and w["closed"] == week + timedelta(days=25)
    assert thresholds.pete_windows({week: 4}, 5, days, week + timedelta(days=30)) == []


def test_the_pages_colour_counts_and_offer_an_over_threshold_chip():
    _setup()
    with TestClient(create_app()) as client:
        _login(client)
        page = client.get("/").text
        assert re.search(r"Over threshold <b>1</b>", page)
        assert re.search(r'class="one n  lvl-act" title="At or over 5 a trap a week">6<', page)
        assert re.findall(r'class="name" href="/traps/(T\d)"', client.get("/?only=over").text) == ["T1"]
        assert "1 fine · 0 watch · 1 act now" in page
        assert 'lvl-act" title="At or over 5' in client.get("/weeks").text
        trap = client.get("/traps/T1").text
        assert "Over threshold</span>" in trap and "6 this week (since Monday): at or over 5, the act figure." in trap
        assert "large delta" in trap


def test_setting_thresholds_on_their_page():
    _setup()
    with session_scope() as db:
        block_id = db.scalar(select(Block.id).where(Block.name == "Block A"))
    with TestClient(create_app()) as client:
        csrf = _login(client)
        assert "Block A" in client.get("/thresholds").text
        form = {"csrf": csrf, "CM_watch": "4", "CM_act": "8"}
        r = client.post(f"/thresholds/{block_id}", data=form, follow_redirects=False)
        assert r.status_code == 303
        assert "under the watch figure" not in client.get("/traps/T1").text and \
            "6 this week (since Monday): at or over 4, the watch figure." in client.get("/traps/T1").text
        r = client.post(f"/thresholds/{block_id}", data={**form, "CM_watch": "9"})
        assert r.status_code == 422 and "has to be below act" in r.text
        assert client.post(f"/thresholds/{block_id}", data={**form, "CM_act": "lots"}).status_code == 422
    with TestClient(create_app()) as client:
        csrf = _login(client, "advisor@farm.test")
        assert 'name="CM_act"' not in client.get("/thresholds").text  # a consultant sees them, can't change them
        assert client.post(f"/thresholds/{block_id}", data={"csrf": csrf, "CM_act": "1"}).status_code == 403
    with TestClient(create_app()) as visitor:
        assert visitor.get("/thresholds", headers={"Tailscale-Funnel-Request": "1"}).status_code == 403
