"""How full a liner is, a full liner as a to-do, and notes and sprays written on one trap or several."""
import re
from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select

from sentinel_server import auth, services
from sentinel_server.app import create_app
from sentinel_server.db import session_scope
from sentinel_server.models import Capture, Detection, Event, utcnow

PASSWORD = "correct horse battery"
FUNNEL = {"Tailscale-Funnel-Request": "1"}


def _setup(stuck: int = 0) -> None:
    """A farm with three traps in two blocks; T1's liner has a photo with `stuck` things on it."""
    with session_scope() as db:
        auth.add_user(db, "owner@farm.test", PASSWORD, name="Olive", farm_name="Apple Hill")
        auth.add_user(db, "scout@farm.test", PASSWORD, name="Sam", role="scout")
        auth.add_user(db, "advisor@farm.test", PASSWORD, name="Ada", role="consultant")
        services.create_trap(db, "T1", "North gate", "Block A", kind="pi")
        services.create_trap(db, "T2", "Pond row", "Block A", kind="pi")
        services.create_trap(db, "T3", "Hedge", "Block B", kind="pi")
        card = services.start_new_card(db, "T1")
        cap = Capture(trap_id="T1", card_id=card.id, uid="a", captured_at=utcnow(), image_path="x.jpg",
                      width=1000, height=1000, status="processed")
        db.add(cap)
        db.flush()
        for i in range(stuck):
            db.add(Detection(capture_id=cap.id, x1=i, y1=0, x2=i + 50, y2=40, det_conf=0.9))


def _login(client: TestClient, email: str) -> str:
    assert client.post("/login", data={"email": email, "password": PASSWORD}, follow_redirects=False).status_code == 303
    return re.search(r'name="csrf" value="([^"]+)"', client.get("/account").text).group(1)


def test_a_liner_s_fullness_from_its_newest_photo():
    _setup(stuck=12)
    with TestClient(create_app()) as client:
        _login(client, "scout@farm.test")
        page = client.get("/traps/T1").text
        assert "12 things stuck on it in the last photo, covering 2% of it" in page
        assert "A new liner is due at about 60" in page and "ap-badge crit\">Full" not in page
        assert "No photo of this liner yet" in client.get("/traps/T2").text or "No liner recorded" in client.get("/traps/T2").text
        assert "is full" not in client.get("/").text


def test_a_full_liner_is_a_to_do():
    _setup(stuck=services.CARD_FULL_DETECTIONS)
    with TestClient(create_app()) as client:
        _login(client, "scout@farm.test")
        assert "the count gets less accurate: put in a new liner" in client.get("/traps/T1").text
        page = client.get("/").text
        assert "The liner in North gate is full: 60 things stuck on it" in page
        assert 'href="/traps/T1#liner">Record a new liner' in page


def test_a_spray_written_on_every_trap_in_a_block():
    _setup()
    with TestClient(create_app()) as client:
        csrf = _login(client, "scout@farm.test")
        page = client.get("/traps/T1").text
        assert "Every trap in Block A" in page and 'value="T2" data-block' in page and 'value="T3">' in page
        yesterday = (services.local_date(utcnow()) - timedelta(days=1)).isoformat()
        r = client.post("/traps/T1/notes", data={"csrf": csrf, "kind": "spray", "text": "  Altacor,   3 oz/acre ",
                                                 "on": yesterday, "also": ["T2", "T1", "nope"]}, follow_redirects=False)
        assert r.status_code == 303
        t2 = client.get("/traps/T2").text
        day = (services.local_date(utcnow()) - timedelta(days=1)).strftime("%b %-d, %Y")
        assert "Spray" in t2 and "Altacor, 3 oz/acre" in t2 and "(also on T1)" in t2 and day in t2 and "Sam" in t2
        assert "Altacor" not in client.get("/traps/T3").text
        assert client.post("/traps/T1/notes", data={"csrf": csrf, "kind": "note", "text": " "}).status_code == 422
        assert client.post("/traps/T1/notes", data={"csrf": csrf, "kind": "party", "text": "x"}).status_code == 422
    with session_scope() as db:
        assert sorted(e.trap_id for e in db.scalars(select(Event).where(Event.kind == "note_spray"))) == ["T1", "T2"]


def test_notes_stay_with_the_farm():
    _setup()
    with TestClient(create_app()) as client:
        csrf = _login(client, "owner@farm.test")
        client.post("/traps/T1/notes", data={"csrf": csrf, "kind": "note", "text": "Gate code 1234"})
    with TestClient(create_app()) as visitor:  # the farm is public: the first one is
        assert "Gate code" not in visitor.get("/traps/T1", headers=FUNNEL).text
        assert "Gate code" not in visitor.get("/", headers=FUNNEL).text
    with TestClient(create_app()) as client:
        csrf = _login(client, "advisor@farm.test")
        page = client.get("/traps/T1").text
        assert "Gate code" in page and 'action="/traps/T1/notes"' not in page
        assert client.post("/traps/T1/notes", data={"csrf": csrf, "kind": "note", "text": "x"}).status_code == 403
