"""The trap map: pins for traps with a place, everyone in the list, the state colours, and not public."""
import json
import re
from datetime import timedelta

from fastapi.testclient import TestClient

from sentinel_server import auth, mapview, services
from sentinel_server.app import create_app
from sentinel_server.db import session_scope
from sentinel_server.models import Capture, Track, Trap, utcnow

PASSWORD = "correct horse battery"


def _photo(db, trap_id, moths):
    at = utcnow() - timedelta(hours=1)
    card = services.open_card(db, trap_id) or services.start_new_card(db, trap_id, at=at - timedelta(days=1))
    cap = Capture(trap_id=trap_id, card_id=card.id, uid=f"{trap_id}-1", captured_at=at, received_at=at,
                  image_path="x.jpg", status="processed", width=100, height=100)
    db.add(cap)
    db.flush()
    for _ in range(moths):
        db.add(Track(card_id=card.id, first_seen_at=at, last_seen_at=at, first_capture_id=cap.id, x1=0, y1=0, x2=1,
                     y2=1, status="confirmed", review_status="auto", species="CM", species_conf=0.95))


def _setup():
    with session_scope() as db:
        auth.add_user(db, "owner@farm.test", PASSWORD, name="Olive", farm_name="Apple Hill")
        for tid, name, lat in (("T1", "North gate", 42.445), ("T2", "Pond row", 42.444), ("T3", "Shed", None)):
            services.create_trap(db, tid, name, "Block A", kind="pi")
            t = db.get_one(Trap, tid)
            t.lat, t.lon = lat, (-76.46 if lat else None)
        _photo(db, "T1", 6)
        _photo(db, "T2", 1)


def test_pins_carry_the_catch_and_the_threshold_state():
    _setup()
    with session_scope() as db:
        pins = {p["id"]: p for p in mapview.pins(db, services.camera_traps(db))}
        assert pins["T1"]["state"] == "act" and pins["T1"]["counts"]["d7"] == 6
        assert pins["T2"]["state"] == "ok" and pins["T2"]["state_text"] == "Under the threshold"
        assert pins["T3"]["state"] == "silent" and pins["T3"]["lat"] is None  # no photo at all
        lat, lon = mapview.centre([pins["T1"], pins["T2"]])
        assert round(lat, 6) == 42.4445 and lon == -76.46


def test_the_page_lists_every_trap_and_maps_the_placed_ones():
    _setup()
    with TestClient(create_app()) as client:
        client.post("/login", data={"email": "owner@farm.test", "password": PASSWORD})
        page = client.get("/map").text
        data = json.loads(re.search(r'<script type="application/json" id="ap-pins">(.*?)</script>', page, re.S).group(1))
        assert sorted(p["id"] for p in data) == ["T1", "T2"]
        assert all(f'href="/traps/{t}"' in page for t in ("T1", "T2", "T3"))  # the list has everyone
        assert "Not on the map: no place set." in page and 'integrity="sha384-' in page
        assert client.get("/map?show=today").status_code == 200
        assert client.get("/map?show=nonsense").status_code == 200
    with TestClient(create_app()) as visitor:
        assert visitor.get("/map", headers={"Tailscale-Funnel-Request": "1"}).status_code == 403


def test_no_places_yet_says_where_to_set_them():
    with session_scope() as db:
        auth.add_user(db, "owner@farm.test", PASSWORD, name="Olive", farm_name="Apple Hill")
        services.create_trap(db, "T1", "North gate", "Block A", kind="pi")
    with TestClient(create_app()) as client:
        client.post("/login", data={"email": "owner@farm.test", "password": PASSWORD})
        page = client.get("/map").text
        assert "No trap has a place yet" in page and "maplibre-gl.js" not in page
