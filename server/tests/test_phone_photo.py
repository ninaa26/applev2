"""Counting a liner from a phone photo (stage 15d)."""
import io

from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select

from sentinel_server import auth, services
from sentinel_server.app import create_app
from sentinel_server.db import session_scope
from sentinel_server.models import Capture
from sentinel_server.settings import get_settings

PASSWORD = "correct horse battery"


def _jpeg(w=400, h=300, rotate_tag=False) -> bytes:
    im = Image.new("RGB", (w, h), "white")
    out = io.BytesIO()
    exif = Image.Exif()
    if rotate_tag:
        exif[0x0112] = 6  # stored sideways: shown turned 90 degrees
    im.save(out, "JPEG", exif=exif)
    return out.getvalue()


def test_a_phone_photo_goes_on_the_liner_in_the_trap_and_is_counted():
    with session_scope() as db:
        auth.add_user(db, "owner@farm.test", PASSWORD, name="Olive", farm_name="Apple Hill")
        services.create_trap(db, "T1", "North gate", "Block A")
        card = services.start_new_card(db, "T1", note="installed")
        card_id = card.id
    with TestClient(create_app()) as client:
        client.post("/login", data={"email": "owner@farm.test", "password": PASSWORD})
        page = client.get("/traps/T1").text
        assert "Count from a phone photo" in page
        csrf = page.split('name="csrf" value="')[1].split('"')[0]
        r = client.post("/traps/T1/phone-photo", data={"csrf": csrf},
                        files={"image": ("IMG_1.jpg", _jpeg(rotate_tag=True), "image/jpeg")}, follow_redirects=False)
        assert r.status_code == 303 and r.headers["location"].startswith("/captures/")
        bad = client.post("/traps/T1/phone-photo", data={"csrf": csrf}, files={"image": ("x.jpg", b"not a photo", "image/jpeg")})
        assert bad.status_code == 422
        assert client.post("/traps/T9/phone-photo", data={"csrf": csrf},
                           files={"image": ("IMG_1.jpg", _jpeg(), "image/jpeg")}).status_code == 404
    with session_scope() as db:
        cap = db.scalar(select(Capture))
        assert cap.card_id == card_id and cap.status == "new" and cap.wake_reason == "phone"
        with Image.open(get_settings().media_dir / cap.image_path) as im:
            assert im.height > im.width  # turned upright from the phone's rotate tag


def test_a_card_held_at_a_slant_comes_out_flat():
    import cv2
    import numpy as np

    from sentinel_server import cardphoto

    img = np.full((1200, 900, 3), (40, 120, 40), np.uint8)  # leaves
    card = np.float32([[150, 300], [780, 250], [820, 980], [120, 1020]])  # a white card at a slant
    cv2.fillConvexPoly(img, card.astype(np.int32), (235, 238, 236))
    c = cardphoto.corners(img)
    assert c is not None and np.abs(c - card).max() < 15
    flat = cardphoto.flatten(img)
    assert flat is not None and flat.shape[1] == cardphoto.OUT_WIDTH and 0.9 < flat.shape[0] / flat.shape[1] < 1.3
    assert flat[50:-50, 50:-50].min() > 200  # all card, no leaves
    assert cardphoto.flatten(np.full((600, 400, 3), (40, 120, 40), np.uint8)) is None  # no card: kept as taken
