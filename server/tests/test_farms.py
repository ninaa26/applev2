"""Farms kept apart: two farms in one database never see each other's traps, photos, insects or counts, on any
route; the farm switcher; what the public sees; and the first farm taking the traps from before farms."""
import io
import json
import re
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select

from sentinel_server import auth, fleet, services
from sentinel_server.app import create_app
from sentinel_server.db import session_scope
from sentinel_server.models import (
    Capture,
    Detection,
    Farm,
    Invite,
    Membership,
    PendingCamera,
    Track,
    Trap,
    User,
    utcnow,
)

PASSWORD = "correct horse battery"
SECRET = "K7QM3XTP9RWAB2CD"  # the waiting cameras' sticker secret


def _jpeg() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (64, 48), (230, 230, 210)).save(buf, "JPEG")
    return buf.getvalue()


def _farm(client: TestClient, db_farm: str, owner: str, prefix: str) -> dict:
    """A farm with an owner, a hub, an ESP32 camera with one photo and one insect on it, and a camera waiting
    to be added at its hub. Returns the ids."""
    with session_scope() as db:
        user = auth.add_user(db, owner, PASSWORD, name=owner.split("@")[0].title(), farm_name=db_farm)
        farm_id = db.scalar(select(Membership.farm_id).where(Membership.user_id == user.id))
        services.create_trap(db, f"{prefix}H", "Hub", kind="hub", farm_id=farm_id)
        key = services.create_trap(db, f"{prefix}-cam-trap", "Camera", f"Block {prefix}", lure="CM", kind="esp32",
                                   hub_id=f"{prefix}H", farm_id=farm_id)
        block_id = db.get_one(Trap, f"{prefix}-cam-trap").block_id
        code = f"{prefix}0000"[:6]
        db.add(PendingCamera(code=code, hub_id=f"{prefix}H", proof=fleet.pairing_proof(fleet.pairing_key(code, SECRET))))
        auth.invite(db, farm_id, f"new-{prefix}@farm.test", "scout")
        invite_id = db.scalar(select(Invite.id).where(Invite.farm_id == farm_id))
    meta = {"capture_uid": f"{prefix}1", "trap_id": f"{prefix}-cam-trap", "captured_at": datetime.now(UTC).isoformat()}
    r = client.post("/api/v1/captures", headers={"Authorization": f"Bearer {key}"},
                    files={"image": ("a.jpg", _jpeg(), "image/jpeg")}, data={"meta": json.dumps(meta)})
    assert r.status_code == 201
    with session_scope() as db:
        cap = db.get_one(Capture, r.json()["capture_id"])
        cap.status = "processed"
        track = Track(card_id=cap.card_id, first_seen_at=cap.captured_at, last_seen_at=cap.captured_at,
                      first_capture_id=cap.id, x1=1, y1=1, x2=20, y2=20, status="confirmed", review_status="review")
        db.add(track)
        db.flush()
        det = Detection(capture_id=cap.id, track_id=track.id, x1=1, y1=1, x2=20, y2=20, det_conf=0.9)
        db.add(det)
        db.flush()
        return {"farm_id": farm_id, "trap_id": f"{prefix}-cam-trap", "hub_id": f"{prefix}H", "capture_id": cap.id,
                "track_id": track.id, "detection_id": det.id, "code": f"{prefix}0000"[:6],
                "media": f"/media/{cap.image_path}", "owner": owner, "user_id": user.id, "invite_id": invite_id,
                "block_id": block_id}


@pytest.fixture
def two_farms():
    app = create_app()
    with TestClient(app) as client:
        a = _farm(client, "Apple Hill", "a@farm.test", "A")
        b = _farm(client, "Berry Lane", "b@farm.test", "B")
    return app, a, b


def _login(client: TestClient, email: str) -> str:
    r = client.post("/login", data={"email": email, "password": PASSWORD}, follow_redirects=False)
    assert r.status_code == 303, r.text
    m = re.search(r'name="csrf" value="([^"]+)"', client.get("/account").text)
    assert m
    return m.group(1)


def _routes(app, ids: dict) -> list[tuple[str, str]]:
    """Every dashboard route that names a trap, photo, insect or camera, filled in with that farm's ids. The
    device API is left out: traps and hubs use their own keys there, not a login."""
    out = []
    for route in app.routes:
        path, methods = getattr(route, "path", ""), getattr(route, "methods", None) or set()
        if "{" not in path or path.startswith(("/api/v1/hub/", "/media", "/static", "/invite/", "/reset/")):
            continue
        filled = re.sub(r"\{(\w+)(?::\w+)?\}", lambda m: str(ids.get(m.group(1), "remove")), path)
        out += [(method, filled) for method in sorted(methods & {"GET", "POST"})]
    return out


def test_two_farms_never_see_each_others_traps(two_farms):
    app, a, b = two_farms
    routes = _routes(app, a)
    assert {p for _, p in routes} >= {f"/traps/{a['trap_id']}", f"/captures/{a['capture_id']}",
                                      f"/crops/{a['detection_id']}.jpg", f"/tracks/{a['track_id']}/review",
                                      f"/manage/waiting/{a['code']}", f"/manage/traps/{a['trap_id']}/remove",
                                      f"/blocks/{a['block_id']}", f"/traps/{a['trap_id']}/block"}
    with TestClient(app) as client:
        csrf = _login(client, b["owner"])
        form = {"csrf": csrf, "label": "CM", "trap_id": "Z9", "lure": "CM", "date": "", "species": "CM", "kind": "1X"}
        for method, path in routes:
            r = client.request(method, path, data=form if method == "POST" else None, follow_redirects=False)
            if path.startswith("/manage/waiting/") and not path.endswith("/swap"):  # same words as for a made-up code
                assert r.status_code == 422 and "is waiting to be added" in r.text
                continue
            assert r.status_code == 404, (method, path, r.status_code)
        assert client.get(a["media"]).status_code == 404
        assert client.get(b["media"]).status_code == 200

        # nothing of farm A on B's pages and lists
        for page in ("/", "/review", "/manage", "/api/v1/traps", f"/traps/{b['hub_id']}", "/history"):
            text = client.get(page).text
            assert b["trap_id"] in text or page == "/review", page
            assert a["trap_id"] not in text and a["hub_id"] not in text and a["code"] not in text, page
        assert f"/tracks/{b['track_id']}/review" in client.get("/review").text
        page = client.get("/").text
        assert '<span class="count">1</span>' in page and "Review 1 insect<" in page  # B's one insect, not A's too

        # a camera can't be put on the other farm's hub, nor a waiting camera taken from it
        r = client.post("/manage/traps", data={"csrf": csrf, "trap_id": "B9", "kind": "esp32", "hub_id": a["hub_id"]})
        assert r.status_code == 422
        r = client.post(f"/manage/waiting/{a['code']}", data={"csrf": csrf, "trap_id": "B9", "secret": SECRET})
        assert r.status_code == 422
        r = client.post(f"/manage/waiting/{a['code']}/swap", data={"csrf": csrf, "trap_id": b["trap_id"], "secret": SECRET})
        assert r.status_code == 422 and "is waiting to be added" in r.text  # nor swapped into one of B's traps
        # "all" sends firmware to this farm's cameras only
        client.post("/manage/firmware/target", data={"csrf": csrf, "version": "", "trap_id": "all"})

    with TestClient(app) as client:  # the same routes work for A's own owner, so the ids above were real
        csrf = _login(client, a["owner"])
        for path in (f"/traps/{a['trap_id']}", f"/captures/{a['capture_id']}", f"/crops/{a['detection_id']}.jpg",
                     a["media"], f"/api/v1/traps/{a['trap_id']}/counts"):
            assert client.get(path).status_code == 200, path
        r = client.post(f"/tracks/{a['track_id']}/review", data={"csrf": csrf, "label": "CM"}, follow_redirects=False)
        assert r.status_code == 303


def test_new_traps_go_on_the_farm_being_looked_at(two_farms):
    app, a, b = two_farms
    with TestClient(app) as client:
        csrf = _login(client, b["owner"])
        assert client.post("/manage/traps", data={"csrf": csrf, "trap_id": "B5", "kind": "esp32",
                                                  "hub_id": b["hub_id"]}).status_code == 200
        assert client.post("/manage/traps", data={"csrf": csrf, "trap_id": "B6", "kind": "hub"}).status_code == 200
        assert client.post(f"/manage/waiting/{b['code']}", data={"csrf": csrf, "trap_id": "B7", "secret": SECRET}).status_code == 200
    with session_scope() as db:
        assert {t: db.get_one(Trap, t).farm_id for t in ("B5", "B6", "B7")} == dict.fromkeys(("B5", "B6", "B7"), b["farm_id"])


def test_only_we_upload_firmware(two_farms):
    app, a, b = two_farms
    with TestClient(app) as client:
        csrf = _login(client, a["owner"])
        r = client.post("/manage/firmware", data={"csrf": csrf}, files={"file": ("x.bin", b"x")})
        assert r.status_code == 403
        assert 'action="/manage/firmware"' not in client.get("/manage").text


def test_someone_on_two_farms_switches_between_them(two_farms):
    app, a, b = two_farms
    with session_scope() as db:  # the owner of A is a consultant on B
        user = db.scalar(select(User).where(User.email == a["owner"]))
        db.add(Membership(user_id=user.id, farm_id=b["farm_id"], role="consultant"))
    with TestClient(app) as client:
        csrf = _login(client, a["owner"])
        page = client.get("/").text
        assert a["trap_id"] in page and b["trap_id"] not in page and "Berry Lane" in page  # in the switcher
        r = client.post("/farm", data={"csrf": csrf, "farm_id": str(b["farm_id"]), "next": f"/traps/{a['trap_id']}"},
                        follow_redirects=False)
        assert r.status_code == 303 and r.headers["location"] == "/"  # the trap page left behind isn't on B
        page = client.get("/").text
        assert b["trap_id"] in page and a["trap_id"] not in page
        assert "Set up traps" not in page  # a consultant on B
        assert client.get("/manage").status_code == 403
        assert client.post("/farm", data={"csrf": csrf, "farm_id": "999"}).status_code == 404
        assert client.post("/farm", data={"csrf": csrf, "farm_id": ""}).status_code == 404  # every farm: admins only


def test_an_admin_sees_every_farm_or_one(two_farms):
    app, a, b = two_farms
    with session_scope() as db:
        auth.add_user(db, "us@team.test", PASSWORD, name="Us", role=None, is_admin=True)
    with TestClient(app) as client:
        csrf = _login(client, "us@team.test")
        page = client.get("/").text
        assert a["trap_id"] in page and b["trap_id"] in page and "Every farm" in page
        client.post("/farm", data={"csrf": csrf, "farm_id": str(a["farm_id"])})
        page = client.get("/").text
        assert a["trap_id"] in page and b["trap_id"] not in page


def test_the_public_sees_only_farms_shown_to_it(two_farms):
    app, a, b = two_farms
    funnel = {"Tailscale-Funnel-Request": "1"}
    with TestClient(app) as client:
        page = client.get("/", headers=funnel).text  # the first farm is public, as the dashboard was
        assert a["trap_id"] in page and b["trap_id"] not in page
        assert client.get(f"/traps/{b['trap_id']}", headers=funnel).status_code == 404
        assert client.get(b["media"], headers=funnel).status_code == 404
        assert client.get(a["media"], headers=funnel).status_code == 200
        assert client.get(f"/crops/{b['detection_id']}.jpg", headers=funnel).status_code == 404


def test_the_first_farm_takes_the_traps_from_before_farms():
    with session_scope() as db:
        services.create_trap(db, "T1", kind="hub")
        services.create_trap(db, "T2", kind="esp32", hub_id="T1")
        assert db.get_one(Trap, "T1").farm_id is None
        auth.add_user(db, "nina@farm.test", PASSWORD, farm_name="Cornell orchards")
        farm = db.scalar(select(Farm))
        assert farm.public and {t.farm_id for t in db.scalars(select(Trap))} == {farm.id}
        auth.add_user(db, "other@farm.test", PASSWORD, farm_name="Second farm")
        second = db.scalar(select(Farm).where(Farm.name == "Second farm"))
        assert not second.public
        services.create_trap(db, "T3", kind="hub")  # from the command line, with two farms: on none yet
        assert db.get_one(Trap, "T3").farm_id is None


def test_someone_on_no_farm_sees_nothing(two_farms):
    app, a, b = two_farms
    with session_scope() as db:
        auth.add_user(db, "new@farm.test", PASSWORD, role=None)
        db.scalar(select(User).where(User.email == "new@farm.test")).last_login_at = utcnow()
    with TestClient(app) as client:
        _login(client, "new@farm.test")
        page = client.get("/").text
        assert a["trap_id"] not in page and b["trap_id"] not in page and "On no farm yet" in page
        assert client.get(f"/traps/{a['trap_id']}").status_code == 404
