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
        assert 'data-view="satellite"' in page and "Satellite: Esri" in page  # the Map / Satellite switch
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
        assert "No trap or hub has a place yet" in page and "maplibre-gl.js" not in page


def test_a_dragged_pin_saves_the_place_and_says_so_in_json():
    _setup()
    with session_scope() as db:
        auth.add_user(db, "scout@farm.test", PASSWORD, name="Sam", role="scout")
    with TestClient(create_app()) as client:
        client.post("/login", data={"email": "owner@farm.test", "password": PASSWORD})
        page = client.get("/map").text
        csrf = re.search(r'data-csrf="([^"]+)"', page).group(1)
        assert 'id="ap-move"' in page and "Put it on the map" in page  # T3 has no place
        r = client.post("/traps/T3/location", data={"csrf": csrf, "lat": "42.443214", "lon": "-76.461234"},
                        headers={"Accept": "application/json"})
        assert r.status_code == 200 and r.json() == {"id": "T3", "lat": 42.44321, "lon": -76.46123}
        r = client.post("/traps/T3/location", data={"csrf": csrf, "lat": "north", "lon": "1"},
                        headers={"Accept": "application/json"})
        assert r.status_code == 422 and "latitude" in r.json()["error"]
        trap_page = client.get("/traps/T3").text
        assert "42.44321, -76.46123" in trap_page and "Use my location" in trap_page  # the Place form
        history = client.get("/history").text
        assert "Location set" in history and "42.44321, -76.46123" in history
    with session_scope() as db:
        assert (db.get_one(Trap, "T3").lat, db.get_one(Trap, "T3").lon) == (42.44321, -76.46123)
    with TestClient(create_app()) as scout:
        scout.post("/login", data={"email": "scout@farm.test", "password": PASSWORD})
        page = scout.get("/map").text
        assert 'id="ap-move"' not in page and 'data-csrf=""' in page
        csrf = re.search(r'name="csrf" value="([^"]+)"', scout.get("/account").text).group(1)
        assert scout.post("/traps/T1/location", data={"csrf": csrf, "lat": "1", "lon": "1"}).status_code == 403


def test_a_block_outline_drawn_on_the_map():
    _setup()
    with session_scope() as db:
        block_id = db.get_one(Trap, "T1").block_id
    square = [[-76.4612, 42.4452], [-76.4600, 42.4452], [-76.4600, 42.4443], [-76.4612, 42.4443]]
    with TestClient(create_app()) as client:
        client.post("/login", data={"email": "owner@farm.test", "password": PASSWORD})
        page = client.get("/map").text
        csrf = re.search(r'data-csrf="([^"]+)"', page).group(1)
        assert "Draw block" in page and '"features": []' in page
        r = client.post(f"/blocks/{block_id}/shape", data={"csrf": csrf, "shape": json.dumps(square + [square[0]])})
        assert r.status_code == 200 and 2 < r.json()["acres"] < 3  # about 100 m by 100 m
        shapes = json.loads(re.search(r'id="ap-shapes">(.*?)</script>', client.get("/map").text, re.S).group(1))
        (f,) = shapes["features"]
        assert f["properties"]["name"] == "Block A" and f["geometry"]["coordinates"][0] == square + [square[0]]
        for bad in ("[[1, 2], [3, 4]]", "not json", "[[500, 1], [1, 1], [2, 2]]"):
            r = client.post(f"/blocks/{block_id}/shape", data={"csrf": csrf, "shape": bad})
            assert r.status_code == 422 and r.json()["error"]
        assert "Block drawn on the map" in client.get("/history").text
        assert client.post(f"/blocks/{block_id}/shape", data={"csrf": csrf, "shape": ""}).json() == {"id": block_id, "acres": None}
        assert client.post("/blocks/999/shape", data={"csrf": csrf, "shape": ""}).status_code == 404


def test_cover_circles_and_traps_closer_than_cornells_spacing():
    assert 79 < mapview.cover_radius_m() < 81  # 5 acres is a circle about 80 m across the radius
    a = {"id": "A", "name": "A", "pest": "CM", "lat": 42.0, "lon": -76.0}
    b = {"id": "B", "name": "B", "pest": "CM", "lat": 42.0003, "lon": -76.0}  # about 33 m north
    c = {"id": "C", "name": "C", "pest": "OFM", "lat": 42.0001, "lon": -76.0}  # another pest: 60 ft is fine
    d = {"id": "D", "name": "D", "pest": "CM", "lat": 42.001, "lon": -76.0}  # about 111 m: far enough
    (pair,) = mapview.too_close([a, b, c, d])
    assert (pair["a"]["id"], pair["b"]["id"]) == ("A", "B") and 30 < pair["m"] < 36 and pair["ft"] > 100
    _setup()  # T1 and T2 sit about 111 m apart: no warning
    with TestClient(create_app()) as client:
        client.post("/login", data={"email": "owner@farm.test", "password": PASSWORD})
        page = client.get("/map").text
        assert 'data-cover="80.3"' in page and "Cover circles" in page and "Closer than that" not in page


def test_the_orchard_list_sorted_by_block_has_a_heading_per_block():
    _setup()
    with session_scope() as db:
        services.create_trap(db, "T4", "Far corner", "Block B", kind="pi")
    with TestClient(create_app()) as client:
        client.post("/login", data={"email": "owner@farm.test", "password": PASSWORD})
        page = client.get("/?sort=block").text
        heads = re.findall(r'<tr class="ap-grouprow"><th[^>]*>(?:<a [^>]*>)?([^<]+)', page)
        assert heads == ["Block A", "Block B"]
        assert 'class="ap-grouprow"' not in client.get("/").text
