"""Fixing a whole photo: a count typed in, a junk photo left out of the counts, a problem marked fixed, every box
confirmed at once; and the all-photos page that finds them."""
import re

from fastapi.testclient import TestClient
from sqlalchemy import select
from test_photo_view import PASSWORD, make_liner

from sentinel_server import auth, catches, corrections, services
from sentinel_server.app import create_app
from sentinel_server.db import session_scope
from sentinel_server.models import Capture, Correction, Review, Track, Trap


def _login(client: TestClient, email: str = "owner@farm.test") -> str:
    assert client.post("/login", data={"email": email, "password": PASSWORD}, follow_redirects=False).status_code == 303
    return re.search(r'name="csrf" value="([^"]+)"', client.get("/account").text).group(1)


def _season(db) -> int:
    return catches.trap_counts(db, db.get_one(Trap, "T1")).counts["season"]


def test_a_typed_count_replaces_the_boxes_for_that_photo():
    ids = make_liner()
    with session_scope() as db:
        cap = db.get_one(Capture, ids["b"])
        corrections.set_count(db, cap, {"CM": 3, "OFM": None, "OBLR": 0}, {"CM": 0})
        assert cap.count_fix == {"CM": 3}  # OBLR 0 is what the boxes say: left to them
        assert _season(db) == 5  # the 2 from the first photo + 3 typed in for the second
        assert sum(t.n_insects for t in services.counted_tracks(db, "T1") if t.first_capture_id == cap.id) == 3
        corrections.set_count(db, cap, {"CM": None}, {"CM": 0})
        assert cap.count_fix is None and _season(db) == 2
        assert [c.action for c in db.scalars(select(Correction))] == ["count", "count"]


def test_a_photo_left_out_of_the_counts():
    ids = make_liner()
    with session_scope() as db:
        a = db.get_one(Capture, ids["a"])
        corrections.set_ignored(db, a, True)
        # the moth seen again in the second photo counts from it; the one only in the first doesn't count
        tracks = services.counted_tracks(db, "T1")
        assert [(t.id, t.first_capture_id) for t in tracks] == [(ids["cm"], ids["b"])]
        assert _season(db) == 1
        assert db.get_one(Track, ids["cm"]).first_capture_id == ids["a"]  # the database itself is untouched
        corrections.set_ignored(db, a, False)
        assert _season(db) == 2


def test_every_box_looks_right_confirms_the_unchecked_ones():
    ids = make_liner()
    with session_scope() as db:
        db.get_one(Track, ids["cm"]).review_status = "review"
        assert services.pending_reviews(db, "T1")
        n = corrections.check_all(db, db.get_one(Capture, ids["b"]), reviewer="Olive")
        cm = db.get_one(Track, ids["cm"])
        assert n == 2 and cm.reviewed_label == "CM" and not services.pending_reviews(db, "T1")
        assert {r.track_id for r in db.scalars(select(Review))} == {ids["cm"], ids["ofm"]}


def test_fixing_a_photo_on_its_page_and_finding_it_on_all_photos():
    ids = make_liner()
    with session_scope() as db:
        db.get_one(Track, ids["cm"]).review_status = "review"
        db.add(Capture(trap_id="T1", card_id=db.get_one(Capture, ids["a"]).card_id, uid="dark",
                       captured_at=db.get_one(Capture, ids["b"]).captured_at, received_at=services.utcnow(),
                       image_path="T1/y.jpg", status="failed", error="photo not used: too dark"))
        db.flush()
        dark = db.scalar(select(Capture.id).where(Capture.uid == "dark"))
    with TestClient(create_app()) as client:
        csrf = _login(client)
        page = client.get(f"/captures/{ids['b']}").text
        assert "Waiting for review" in page and "Every box looks right" in page and "Type the right count" in page
        all_photos = client.get("/traps/T1/photos").text
        assert "Waiting for review <b>2</b>" in all_photos and "With a problem <b>1</b>" in all_photos
        assert "<b>0</b> new · 2" in all_photos  # the second photo: nothing new, 2 on the liner
        assert "Week ending" in client.get("/traps/T1/photos?group=week").text
        assert "Liner " in client.get("/traps/T1/photos?group=liner").text

        assert client.post(f"/captures/{dark}/fixed", data={"csrf": csrf}).status_code == 200
        assert "With a problem <b>0</b>" in client.get("/traps/T1/photos").text
        client.post(f"/captures/{ids['b']}/checked", data={"csrf": csrf})
        assert "Every box checked by Olive" in client.get(f"/captures/{ids['b']}").text
        client.post(f"/captures/{ids['b']}/count", data={"csrf": csrf, "CM": "4"})
        assert "4 new codling moths, typed in by Olive" in client.get(f"/captures/{ids['b']}").text
        assert client.post(f"/captures/{ids['b']}/count", data={"csrf": csrf, "CM": "lots"}).status_code == 422
        client.post(f"/captures/{ids['a']}/ignore", data={"csrf": csrf})
        left_out = client.get("/traps/T1/photos?show=ignored").text
        assert "Left out of the counts <b>1</b>" in left_out and f'href="/captures/{ids["a"]}"' in left_out
        assert "Bring it back into the counts" in client.get(f"/captures/{ids['a']}").text
        history = client.get("/history").text
        assert "Typed in the count" in history and "Left a photo out of the counts" in history
        assert "Marked a photo&#39;s problem fixed" in history or "Marked a photo's problem fixed" in history


def test_only_people_who_review_can_fix_a_photo():
    ids = make_liner()
    with session_scope() as db:
        auth.add_user(db, "advisor@farm.test", PASSWORD, name="Ada", role="consultant", farm_name="Apple Hill")
    with TestClient(create_app()) as client:
        csrf = _login(client, "advisor@farm.test")
        page = client.get(f"/captures/{ids['b']}").text
        assert "Fix this photo" not in page and "Leave out of the counts" not in page
        for action in ("ignore", "checked", "fixed", "count"):
            assert client.post(f"/captures/{ids['b']}/{action}", data={"csrf": csrf}).status_code == 403
    with TestClient(create_app()) as client:
        funnel = {"Tailscale-Funnel-Request": "1"}
        page = client.get(f"/captures/{ids['b']}", headers=funnel).text
        assert "Fix this photo" not in page and "<form" not in page
        assert client.post(f"/captures/{ids['b']}/ignore", headers=funnel).status_code == 403
    with session_scope() as db:
        assert db.get_one(Capture, ids["b"]).ignored_at is None
