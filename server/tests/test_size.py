"""How long an insect is, in mm, from the photo's scale: shown to the reviewer next to the pests' forewing ranges."""
import cv2
import numpy as np

from sentinel_server import size


def _liner(ppm: float, length_mm: float, width_mm: float, angle: float) -> np.ndarray:
    img = np.full((400, 400, 3), 235, np.uint8)
    centre = (200, 200)
    axes = (int(length_mm * ppm / 2), int(width_mm * ppm / 2))
    cv2.ellipse(img, centre, axes, angle, 0, 360, (60, 55, 50), -1)
    cv2.line(img, (0, 120), (400, 120), (150, 150, 150), 1)  # a grid line through the box
    return img


def test_a_moth_is_measured_along_its_length_whatever_way_it_lies():
    for angle in (0, 35, 90):
        img = _liner(10.0, 9.0, 3.5, angle)
        px = size.length_px(img, (110, 110, 290, 290))  # a padded box, as the detector's
        assert px is not None and abs(px / 10.0 - 9.0) < 0.5, (angle, px)


def test_which_pests_a_length_fits():
    assert size.fits(8.6) == ["oriental fruit moth"]
    assert size.fits(13.0) == ["codling moth"]
    assert size.fits(14.0) == ["codling moth", "obliquebanded leafroller"]
    assert size.fits(5.0) == [] and size.fits(30.0) == []
    assert size.length_px(np.zeros((10, 10, 3), np.uint8), (5, 5, 6, 6)) is None


def test_no_length_without_an_insect():
    blank = np.full((200, 200, 3), 235, np.uint8)
    cv2.line(blank, (0, 100), (200, 100), (150, 150, 150), 2)  # only a grid line
    assert size.length_px(blank, (20, 20, 180, 180)) is None
    noise = np.random.default_rng(1).integers(225, 245, (200, 200, 3), dtype=np.uint8)
    assert size.length_px(noise, (20, 20, 180, 180)) is None


def test_the_reviewer_sees_the_size():
    from datetime import timedelta

    from fastapi.testclient import TestClient

    from sentinel_server import auth, services
    from sentinel_server.app import create_app
    from sentinel_server.db import session_scope
    from sentinel_server.models import Capture, Detection, Track, utcnow
    from sentinel_server.settings import get_settings

    cv2.imwrite(str(get_settings().media_dir / "ofm.jpg"), _liner(10.0, 8.8, 3.0, 20))
    with session_scope() as db:
        auth.add_user(db, "owner@farm.test", "correct horse battery", name="Olive", farm_name="Apple Hill")
        services.create_trap(db, "T1", "Peach edge", "Block A", lure="OFM")
        at = utcnow() - timedelta(hours=2)
        card = services.start_new_card(db, "T1", at=at - timedelta(days=1))
        cap = Capture(trap_id="T1", card_id=card.id, uid="u1", captured_at=at, received_at=at, image_path="ofm.jpg",
                      status="processed", width=400, height=400, meta={"px_per_mm": 10.0})
        db.add(cap)
        db.flush()
        t = Track(card_id=card.id, first_seen_at=at, last_seen_at=at, first_capture_id=cap.id, x1=130, y1=130,
                  x2=270, y2=270, status="confirmed", review_status="review", species="OFM", species_conf=0.6)
        db.add(t)
        db.flush()
        db.add(Detection(capture_id=cap.id, track_id=t.id, x1=130, y1=130, x2=270, y2=270, det_conf=0.9))
    with TestClient(create_app()) as client:
        client.post("/login", data={"email": "owner@farm.test", "password": "correct horse battery"})
        page = client.get("/review").text
    assert "mm</b> long on the liner: the size of oriental fruit moth." in page
