"""The photo page: boxes new since the last photo apart from ones counted before, the caption, and the photos
either side of it."""
from datetime import timedelta

from fastapi.testclient import TestClient

from sentinel_server import auth, photos, services
from sentinel_server.app import create_app
from sentinel_server.db import session_scope
from sentinel_server.models import Capture, Detection, Track, Trap, utcnow

PASSWORD = "correct horse battery"


def make_liner() -> dict:
    """T1 with two photos a day apart. A codling moth (counted) is in both; the second photo adds an OFM seen
    once so far and loses sight of a third moth counted earlier."""
    now = utcnow()
    with session_scope() as db:
        auth.add_user(db, "owner@farm.test", PASSWORD, name="Olive", farm_name="Apple Hill")
        services.create_trap(db, "T1", "North gate", kind="pi")
        card = services.start_new_card(db, "T1", at=now - timedelta(days=3))
        caps = []
        for i, at in enumerate((now - timedelta(days=2), now - timedelta(days=1))):
            cap = Capture(trap_id="T1", card_id=card.id, uid=f"u{i}", captured_at=at, received_at=at,
                          image_path="T1/x.jpg", status="processed", width=400, height=300, meta={"glare": 0.0})
            db.add(cap)
            db.flush()
            caps.append(cap)
        a, b = caps
        cm = Track(card_id=card.id, first_seen_at=a.captured_at, last_seen_at=b.captured_at, first_capture_id=a.id,
                   x1=10, y1=10, x2=40, y2=40, status="confirmed", review_status="auto", species="CM",
                   species_conf=0.92, n_seen=2)
        gone = Track(card_id=card.id, first_seen_at=a.captured_at, last_seen_at=a.captured_at, first_capture_id=a.id,
                     x1=100, y1=100, x2=130, y2=130, status="confirmed", review_status="auto", species="CM",
                     species_conf=0.9, n_seen=2)
        ofm = Track(card_id=card.id, first_seen_at=b.captured_at, last_seen_at=b.captured_at, first_capture_id=b.id,
                    x1=200, y1=50, x2=230, y2=80, status="candidate", review_status="review", species="OFM",
                    species_conf=0.6)
        db.add_all([cm, gone, ofm])
        db.flush()
        for cap, t in ((a, cm), (a, gone), (b, cm), (b, ofm)):
            db.add(Detection(capture_id=cap.id, track_id=t.id, x1=t.x1, y1=t.y1, x2=t.x2, y2=t.y2, det_conf=0.9))
        return {"a": a.id, "b": b.id, "cm": cm.id, "gone": gone.id, "ofm": ofm.id}


def test_boxes_new_counted_before_and_not_found():
    ids = make_liner()
    with session_scope() as db:
        first = photos.photo_boxes(db, db.get_one(Capture, ids["a"]))
        assert {b.track_id: b.kind for b in first} == {ids["cm"]: "new", ids["gone"]: "new"}
        second = photos.photo_boxes(db, db.get_one(Capture, ids["b"]))
        kinds = {b.track_id: (b.kind, b.counted) for b in second}
        assert kinds == {ids["cm"]: ("before", True), ids["ofm"]: ("new", False), ids["gone"]: ("missed", True)}
        assert next(b for b in second if b.track_id == ids["cm"]).sure == "CM 92%"
        assert photos.species_counts(second) == [{"label": "CM", "n": 2, "new": 0}]

        cap = db.get_one(Capture, ids["b"])
        cc = photos.caption(db, cap, db.get_one(Trap, "T1"), second)
        assert (cc["index"], cc["total"], cc["prev"].id, cc["next"]) == (2, 2, ids["a"], None)
        assert cc["since"] == "1 day" and cc["quality"] == ("ok", "Good") and cc["full"]["n"] == 2


def test_a_rejected_insect_is_not_drawn():
    ids = make_liner()
    with session_scope() as db:
        db.get_one(Track, ids["gone"]).review_status = "rejected"
        assert ids["gone"] not in {b.track_id for b in photos.photo_boxes(db, db.get_one(Capture, ids["b"]))}


def test_the_photo_page():
    ids = make_liner()
    with TestClient(create_app()) as client:
        assert client.post("/login", data={"email": "owner@farm.test", "password": PASSWORD},
                           follow_redirects=False).status_code == 303
        page = client.get(f"/captures/{ids['b']}").text
        assert "2 of 2" in page and f'href="/captures/{ids["a"]}" rel="prev"' in page
        assert "1 day since the last photo" in page and "2 codling moths on the liner" in page
        assert "New since the last photo" in page and "Counted before, not found in this photo" in page
        assert "Beside the photo before" in page and "The photo before, " in page
        assert 'class="bx new cand" data-label="OFM"' in page
        first = client.get(f"/captures/{ids['a']}").text
        assert "1 of 2" in first and "The trap's first photo" in first and "Beside the photo before" not in first
