"""The box editor: a person moves, adds, relabels and removes boxes on a photo. The counts follow everywhere, and
the change is recorded with who made it."""
import json
import re

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from test_photo_view import PASSWORD, make_liner

from sentinel_server import auth, catches, corrections, photos
from sentinel_server.app import create_app
from sentinel_server.db import session_scope
from sentinel_server.models import ACTOR, Capture, Correction, Detection, Review, Track, Trap, User


def _login(client: TestClient, email: str) -> str:
    assert client.post("/login", data={"email": email, "password": PASSWORD}, follow_redirects=False).status_code == 303
    return re.search(r'name="csrf" value="([^"]+)"', client.get("/account").text).group(1)


def _season(db) -> int:
    return catches.trap_counts(db, db.get_one(Trap, "T1")).counts["season"]


def test_each_change_and_what_it_does_to_the_counts():
    ids = make_liner()
    with session_scope() as db:
        olive = db.scalar(select(User)).id
        ACTOR.set(olive)
        cap = db.get_one(Capture, ids["b"])
        assert _season(db) == 2  # the two codling moths
        det = next(d for d in cap.detections if d.track_id == ids["cm"])
        n = corrections.apply_edits(db, cap, [
            {"op": "move", "det": det.id, "box": [12, 11, 44, 42]},
            {"op": "add", "box": [300, 200, 330, 230], "label": "CM", "n": 2},
            {"op": "label", "track": ids["ofm"], "label": "OFM"},
            {"op": "delete", "track": ids["gone"]},
        ], reviewer="Olive")
        assert n == 4
        cm = db.get_one(Track, ids["cm"])
        assert (det.x1, det.y2) == (12, 42) and (cm.x1, cm.y2) == (12, 42)  # the newest photo of it: the track follows
        assert db.get_one(Track, ids["gone"]).review_status == "rejected"
        added = db.scalar(select(Track).where(Track.first_capture_id == cap.id, Track.reviewed_label == "CM"))
        assert added.status == "confirmed" and added.n_insects == 2
        assert db.scalar(select(Detection).where(Detection.track_id == added.id)).model_version == corrections.PERSON
        assert _season(db) == 3  # 2 - the removed one + the 2 added
        actions = [c.action for c in db.scalars(select(Correction).order_by(Correction.id))]
        assert actions == ["move", "add", "label", "delete"]
        assert {c.user_id for c in db.scalars(select(Correction))} == {olive}
        assert sorted(r.label for r in db.scalars(select(Review))) == ["CM", "OFM", "reject"]
        # a fix holds on the liner's other photos: the added insect shows on none before it, the removed one on neither
        first = photos.photo_boxes(db, db.get_one(Capture, ids["a"]))
        assert ids["gone"] not in {b.track_id for b in first} and added.id not in {b.track_id for b in first}
        ACTOR.set(None)


@pytest.mark.parametrize("edit", [
    {"op": "move", "det": 999999, "box": [1, 1, 20, 20]},
    {"op": "label", "track": 999999, "label": "CM"},
    {"op": "add", "box": [1, 1, 1, 1], "label": "CM"},
    {"op": "add", "box": [1, 1, 20, 20], "label": "bee"},
    {"op": "paint"},
])
def test_a_wrong_change_saves_nothing(edit):
    ids = make_liner()
    with TestClient(create_app()) as client:
        csrf = _login(client, "owner@farm.test")
        good = {"op": "delete", "track": ids["gone"]}
        r = client.post(f"/captures/{ids['b']}/boxes", data={"csrf": csrf, "edits": json.dumps([good, edit])})
        assert r.status_code == 422
    with session_scope() as db:
        assert db.get_one(Track, ids["gone"]).review_status == "auto" and not list(db.scalars(select(Correction)))


def test_a_corrected_box_changes_the_orchard_count_and_says_who():
    """Stage 7's "done when"."""
    ids = make_liner()
    with TestClient(create_app()) as client:
        csrf = _login(client, "owner@farm.test")
        page = client.get(f"/captures/{ids['b']}").text
        assert f'data-capture="{ids["b"]}"' in page and "Fix boxes" in page

        def season() -> str:
            table = client.get("/").text
            row = table[table.index("North gate"):]
            return re.findall(r"<td class=\"n[^\"]*\"[^>]*>(\d+)", row[:row.index("</tr>")])[-1]

        assert season() == "2"
        r = client.post(f"/captures/{ids['b']}/boxes",
                        data={"csrf": csrf, "edits": json.dumps([{"op": "delete", "track": ids["gone"]}])})
        assert r.status_code == 200 and r.json() == {"saved": 1}
        assert season() == "1"
        assert "Fixed by Olive" in client.get("/").text
        assert "Removed a box" not in client.get("/history").text  # a removal is a review: listed once
        assert "Marked not an insect" in client.get("/history").text
        client.post(f"/captures/{ids['b']}/boxes",
                    data={"csrf": csrf, "edits": json.dumps([{"op": "add", "box": [5, 5, 30, 30], "label": "CM"}])})
        assert "Added a box" in client.get("/history").text
        assert "Added a box, by Olive" in client.get(f"/captures/{ids['b']}").text


def test_only_people_who_review_can_fix_boxes():
    ids = make_liner()
    with session_scope() as db:
        auth.add_user(db, "advisor@farm.test", PASSWORD, name="Ada", role="consultant", farm_name="Apple Hill")
        auth.add_user(db, "other@farm.test", PASSWORD, name="Otto", farm_name="Other farm")
    edits = json.dumps([{"op": "delete", "track": ids["gone"]}])
    with TestClient(create_app()) as client:
        csrf = _login(client, "advisor@farm.test")
        assert "Fix boxes" not in client.get(f"/captures/{ids['b']}").text
        assert client.post(f"/captures/{ids['b']}/boxes", data={"csrf": csrf, "edits": edits}).status_code == 403
    with TestClient(create_app()) as client:
        csrf = _login(client, "other@farm.test")
        assert client.post(f"/captures/{ids['b']}/boxes", data={"csrf": csrf, "edits": edits}).status_code == 404
    with TestClient(create_app()) as client:
        funnel = {"Tailscale-Funnel-Request": "1"}
        page = client.get(f"/captures/{ids['b']}", headers=funnel).text
        assert "Fix boxes" not in page and "<form" not in page and "Corrected" not in page
        assert client.post(f"/captures/{ids['b']}/boxes", data={"edits": edits}, headers=funnel).status_code == 403
    with session_scope() as db:
        assert db.get_one(Track, ids["gone"]).review_status == "auto"
