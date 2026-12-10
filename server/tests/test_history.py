"""Who did what: every change records the person and the farm, the History page lists them, the public never
sees names, and an owner shows or hides the farm on the public address."""
import re

from fastapi.testclient import TestClient
from sqlalchemy import select

from sentinel_server import auth, services
from sentinel_server.app import create_app
from sentinel_server.db import session_scope
from sentinel_server.models import Capture, Event, Farm, Review, Track

PASSWORD = "correct horse battery"
FUNNEL = {"Tailscale-Funnel-Request": "1"}


def _farm(name: str, owner: str, scout: str, trap: str) -> tuple[int, int]:
    """A farm with an owner, a scout and a Pi camera trap with one insect waiting for review."""
    with session_scope() as db:
        auth.add_user(db, owner, PASSWORD, name=owner.split("@")[0].title(), farm_name=name)
        auth.add_user(db, scout, PASSWORD, name=scout.split("@")[0].title(), role="scout", farm_name=name)
        farm_id = db.scalar(select(Farm.id).where(Farm.name == name))
        services.create_trap(db, trap, "Gate", kind="pi", farm_id=farm_id)
        card = services.start_new_card(db, trap)
        cap = Capture(trap_id=trap, card_id=card.id, uid=f"{trap}a", captured_at=card.installed_at, image_path="x.jpg")
        db.add(cap)
        db.flush()
        track = Track(card_id=card.id, first_seen_at=cap.captured_at, last_seen_at=cap.captured_at,
                      first_capture_id=cap.id, x1=0, y1=0, x2=1, y2=1, status="confirmed", review_status="review")
        db.add(track)
        db.flush()
        return farm_id, track.id


def _login(client: TestClient, email: str) -> str:
    assert client.post("/login", data={"email": email, "password": PASSWORD}, follow_redirects=False).status_code == 303
    return re.search(r'name="csrf" value="([^"]+)"', client.get("/account").text).group(1)


def test_every_change_records_who_made_it():
    farm_id, track_id = _farm("Apple Hill", "olive@farm.test", "sam@farm.test", "T1")
    with TestClient(create_app()) as olive:
        csrf = _login(olive, "olive@farm.test")
        olive.post("/traps/T1/biofix", data={"csrf": csrf, "date": "2026-05-20"})
        olive.post("/traps/T1/new-card", data={"csrf": csrf, "lure": "CM"})
        olive.post("/people/invite", data={"csrf": csrf, "email": "new@farm.test", "role": "consultant"})
    with TestClient(create_app()) as sam:
        csrf = _login(sam, "sam@farm.test")
        sam.post(f"/tracks/{track_id}/review", data={"csrf": csrf, "label": "CM"})
        page = sam.get("/history").text
        for text in ("Biofix set", "May 20, 2026", "New liner", "Invited", "new@farm.test, consultant",
                     "Labelled codling moth", "Olive", "Sam"):
            assert text in page, text
        assert "Sam" in sam.get("/").text.split("Recent events")[1] or "Olive" in sam.get("/").text.split("Recent events")[1]
        only_sam = sam.get("/history?who=" + str(_user_id("sam@farm.test"))).text
        assert "Labelled codling moth" in only_sam and "Biofix set" not in only_sam
        assert 'href="/history" aria-current="page">Everyone' in page  # not escaped into "&#34;page&#34;"
    with session_scope() as db:
        olive_id = _user_id("olive@farm.test")
        biofix = db.scalar(select(Event).where(Event.kind == "biofix_set"))
        assert biofix.user_id == olive_id and biofix.farm_id == farm_id
        assert db.scalar(select(Event).where(Event.kind == "new_card", Event.user_id == olive_id)) is not None
        assert db.scalar(select(Review.user_id)) == _user_id("sam@farm.test")
        # what the server does by itself (a trap's upload, the photo worker) names nobody
        db.add(Event(trap_id="T1", kind="card_full", payload={"note": ""}))
    with session_scope() as db:
        full = db.scalar(select(Event).where(Event.kind == "card_full"))
        assert full.user_id is None and full.farm_id == farm_id
    with TestClient(create_app()) as sam:
        _login(sam, "sam@farm.test")
        assert "Liner is getting full" in sam.get("/history?who=server").text


def _user_id(email: str) -> int:
    with session_scope() as db:
        return auth.user_by_email(db, email).id


def test_history_only_shows_your_farm():
    _, track_a = _farm("Apple Hill", "olive@farm.test", "sam@farm.test", "TA1")
    _farm("Berry Lane", "bo@farm.test", "bea@farm.test", "B1")
    with TestClient(create_app()) as sam:
        csrf = _login(sam, "sam@farm.test")
        sam.post(f"/tracks/{track_a}/review", data={"csrf": csrf, "label": "OFM"})
        sam.post("/traps/TA1/request-photo", data={"csrf": csrf})
    with TestClient(create_app()) as bo:
        csrf = _login(bo, "bo@farm.test")
        bo.post("/people/invite", data={"csrf": csrf, "email": "x@berry.test", "role": "scout"})
        page = bo.get("/history").text
        assert "x@berry.test" in page
        assert "TA1" not in page and "oriental fruit moth" not in page and "Sam" not in page
        assert "TA1" not in bo.get("/").text


def test_the_public_never_sees_names_or_people():
    farm_id, track_id = _farm("Apple Hill", "olive@farm.test", "sam@farm.test", "T1")
    with TestClient(create_app()) as olive:
        csrf = _login(olive, "olive@farm.test")
        olive.post("/traps/T1/new-card", data={"csrf": csrf, "lure": "CM"})
        olive.post("/people/invite", data={"csrf": csrf, "email": "new@farm.test", "role": "scout"})
    with TestClient(create_app()) as visitor:
        page = visitor.get("/", headers=FUNNEL).text  # the first farm is public
        assert "New liner" in page
        assert "Olive" not in page and "new@farm.test" not in page and "Invited" not in page
        assert visitor.get("/history", headers=FUNNEL).status_code == 403


def test_an_owner_shows_or_hides_the_farm_on_the_public_address():
    _farm("Apple Hill", "olive@farm.test", "sam@farm.test", "TA1")
    _farm("Berry Lane", "bo@farm.test", "bea@farm.test", "B1")
    with TestClient(create_app()) as client:
        assert "B1" not in client.get("/", headers=FUNNEL).text  # later farms start private
        csrf = _login(client, "bea@farm.test")
        assert client.post("/people/share", data={"csrf": csrf, "on": "1"}).status_code == 403  # a scout
        client.post("/logout")
        csrf = _login(client, "bo@farm.test")
        assert "Show it on the public address" in client.get("/people").text
        client.post("/people/share", data={"csrf": csrf, "on": "1"})
        assert "Stop showing it" in client.get("/people").text
        assert "Shown on the public address" in client.get("/history").text
        with TestClient(create_app()) as visitor:  # not logged in: a logged-in person sees their farm from anywhere
            visible = visitor.get("/", headers=FUNNEL).text
            assert "B1" in visible and "TA1" in visible
            client.post("/people/share", data={"csrf": csrf, "on": "0"})
            assert "B1" not in visitor.get("/", headers=FUNNEL).text
            assert visitor.get("/traps/B1", headers=FUNNEL).status_code == 404
