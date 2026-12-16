"""Adding and removing cameras on the dashboard, the hub's node list, and the orchard and per-trap pages."""
import io
import json
import re
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from PIL import Image

from sentinel_server import services
from sentinel_server.app import create_app
from sentinel_server.db import session_scope
from sentinel_server.models import Trap


def _jpeg() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (64, 48), (230, 230, 210)).save(buf, "JPEG")
    return buf.getvalue()


def _add(client, **form) -> tuple[int, str | None]:
    r = client.post("/manage/traps", data={"name": "", "block": "", "lure": "CM", **form})
    m = re.search(r'(?:API_KEY |api_key = )"([^"]+)"', r.text)
    return r.status_code, m.group(1) if m else None


def _upload(client, key, trap_id, uid, when=None):
    when = when or datetime.now(UTC)
    meta = {"capture_uid": uid, "trap_id": trap_id, "captured_at": when.isoformat()}
    return client.post("/api/v1/captures", headers={"Authorization": f"Bearer {key}"},
                       files={"image": (f"{uid}.jpg", _jpeg(), "image/jpeg")}, data={"meta": json.dumps(meta)})


def test_add_esp32_cameras_through_a_hub_and_remove_them():
    with TestClient(create_app()) as client:
        status, _ = _add(client, trap_id="T1", kind="esp32", hub_id="T9")
        assert status == 422  # no Pi trap to be its hub yet

        status, hub_key = _add(client, trap_id="T1", kind="pi", name="Hub at the shed")
        assert status == 200 and hub_key
        page = client.get("/manage").text
        assert 'value="T2"' in page  # suggests the next free id

        status, cam_key = _add(client, trap_id="T2", kind="esp32", hub_id="T1", name="Row 4 east")
        assert status == 200 and cam_key and cam_key != hub_key
        assert _add(client, trap_id="T2", kind="esp32", hub_id="T1")[0] == 422  # id taken

        nodes = client.get("/api/v1/hub/nodes", headers={"Authorization": f"Bearer {hub_key}"}).json()["nodes"]
        assert nodes == {"T2": services.hash_key(cam_key)}
        assert _upload(client, cam_key, "T2", "a1").status_code == 201

        client.post("/manage/traps/T2/remove")
        assert client.get("/api/v1/hub/nodes", headers={"Authorization": f"Bearer {hub_key}"}).json()["nodes"] == {}
        assert _upload(client, cam_key, "T2", "a2").status_code == 410
        assert "/traps/T2" not in client.get("/").text.split("Recent events")[0]  # gone from the trap table
        assert client.get("/traps/T2").status_code == 200  # its history is kept

        client.post("/manage/traps/T2/restore")
        assert _upload(client, cam_key, "T2", "a3").status_code == 201

        r = client.post("/manage/traps/T2/new-key")
        new_key = re.search(r'API_KEY "([^"]+)"', r.text).group(1)
        assert _upload(client, cam_key, "T2", "a4").status_code == 401
        assert _upload(client, new_key, "T2", "a4").status_code == 201


def test_adding_shows_the_one_command_that_sets_up_the_device():
    with TestClient(create_app()) as client:
        page = client.post("/manage/traps", data={"trap_id": "T1", "kind": "hub"}).text
        key = re.search(r'api_key = "([^"]+)"', page).group(1)
        assert f"sudo ./install-hub.sh T1 {key} http://testserver</pre>" in page
        page = client.post("/manage/traps", data={"trap_id": "T2", "kind": "esp32", "hub_id": "T1", "lure": "CM"}).text
        key = re.search(r'API_KEY "([^"]+)"', page).group(1)
        assert f"flash-camera.sh T2 {key}</pre>" in page


def test_hub_list_needs_the_hub_key():
    with TestClient(create_app()) as client:
        assert client.get("/api/v1/hub/nodes").status_code == 401
        assert client.get("/api/v1/hub/nodes", headers={"Authorization": "Bearer nope"}).status_code == 401


def test_orchard_view_and_each_traps_photos():
    with session_scope() as db:
        k1 = services.create_trap(db, "T1", "Hub", lure="CM")
        k2 = services.create_trap(db, "T2", "Row 4", lure="OFM", kind="esp32", hub_id="T1")
    with TestClient(create_app()) as client:
        start = datetime.now(UTC) - timedelta(days=3)
        for i in range(50):
            assert _upload(client, k2, "T2", f"p{i:02d}", start + timedelta(hours=i)).status_code == 201
        _upload(client, k1, "T1", "h1")
        page = client.get("/").text
        assert "Whole orchard" in page and "2 of 2 traps reporting" in page and "ESP32 via T1" in page

        photos = client.get("/traps/T2/photos").text
        assert "50 photos" in photos and photos.count('class="ap-thumbs"') == 1
        assert len(re.findall(r'href="/captures/\d+"', photos)) == 48 and "page 1 of 2" in photos
        older = client.get("/traps/T2/photos?page=2").text
        assert len(re.findall(r'href="/captures/\d+"', older)) == 2
        assert "1 photo," in client.get("/traps/T1/photos").text


def test_cli_add_trap_esp32_needs_a_hub(capsys):
    from sentinel_server.cli import main

    assert main(["add-trap", "T5", "--lure", "CM", "--kind", "esp32"]) == 1
    assert main(["add-trap", "T1", "--lure", "CM"]) == 0
    assert main(["add-trap", "T5", "--lure", "OFM", "--kind", "esp32", "--hub", "T1"]) == 0
    assert "node_config.h" in capsys.readouterr().out
    with session_scope() as db:
        assert db.get(Trap, "T5").hub_id == "T1"


def test_hub_without_a_camera_relays_esp32s_and_shows_when_it_last_checked_in():
    with TestClient(create_app()) as client:
        status, hub_key = _add(client, trap_id="T1", kind="hub", name="Fieldhouse")
        assert status == 200 and hub_key
        assert "/etc/sentinel/config.toml" in client.post("/manage/traps/T1/new-key").text
        hub_key = re.search(r'api_key = "([^"]+)"', client.post("/manage/traps/T1/new-key").text).group(1)
        status, cam_key = _add(client, trap_id="T2", kind="esp32", hub_id="T1", lure="OFM", name="Row 4")
        assert status == 200

        page = client.get("/").text
        assert "Not heard from yet" in page
        for url in ("/traps/T1", "/traps/T1/photos", "/manage"):  # a hub has no photos: every page still works
            assert client.get(url).status_code == 200, url
        table = page.split("Each trap")[1]
        assert "/traps/T2" in table and "/traps/T1" not in table  # the hub has no row of counts
        assert "0 of 1 traps reporting" in page  # one camera in the orchard, not two

        assert client.get("/api/v1/hub/nodes", headers={"Authorization": f"Bearer {hub_key}"}).status_code == 200
        page = client.get("/").text
        assert "checked in" in page and "1 camera" in page
        hub_page = client.get("/traps/T1")
        assert hub_page.status_code == 200 and "checked in" in hub_page.text and "/traps/T2" in hub_page.text
        assert client.get("/manage").status_code == 200
        with session_scope() as db:
            seen = db.get(Trap, "T1").last_seen_at
            assert seen is not None and services.trap_health(db, db.get(Trap, "T1"))["state"] == "online"
        client.get("/api/v1/hub/nodes", headers={"Authorization": f"Bearer {hub_key}"})
        with session_scope() as db:
            assert db.get(Trap, "T1").last_seen_at == seen  # not rewritten on every request

        with session_scope() as db:
            db.get(Trap, "T1").last_seen_at = datetime.now(UTC).replace(tzinfo=None) - timedelta(hours=2)
        assert "Offline" in client.get("/").text.split("Each trap")[0]
        assert _upload(client, cam_key, "T2", "b1").status_code == 201


def test_cli_hub_and_set_kind(capsys):
    from sentinel_server.cli import main

    assert main(["add-trap", "T1", "--kind", "hub", "--name", "Fieldhouse"]) == 0
    assert "config.toml" in capsys.readouterr().out
    assert main(["add-trap", "T2", "--kind", "esp32", "--hub", "T1"]) == 1  # a camera needs a lure
    assert main(["add-trap", "T2", "--kind", "esp32", "--hub", "T1", "--lure", "CM"]) == 0
    assert main(["add-trap", "T3", "--lure", "CM"]) == 0
    assert main(["set-kind", "T3", "hub"]) == 0
    assert main(["set-kind", "T2", "hub"]) == 1  # an ESP32 stays a camera
    assert main(["set-scale", "T2", "10.3"]) == 0
    assert main(["set-scale", "T2", "0"]) == 1
    with session_scope() as db:
        assert db.get(Trap, "T2").px_per_mm == 10.3
    assert main(["set-scale", "T2", "--none"]) == 0
    with session_scope() as db:
        assert db.get(Trap, "T3").kind == "hub"


def test_take_a_photo_now_reaches_the_hub_and_clears_when_a_newer_photo_arrives():
    with TestClient(create_app()) as client:
        _, hub_key = _add(client, trap_id="T1", kind="hub")
        _, cam_key = _add(client, trap_id="T2", kind="esp32", hub_id="T1")
        hub = {"Authorization": f"Bearer {hub_key}"}
        assert client.get("/api/v1/hub/nodes", headers=hub).json()["photo_requests"] == {}
        assert client.post("/traps/T1/request-photo").status_code == 422  # a hub has no camera
        assert "Take a photo now" in client.get("/traps/T2").text

        before = datetime.now(UTC) - timedelta(minutes=5)
        assert client.post("/traps/T2/request-photo", follow_redirects=False).status_code == 303
        assert "taken at the next check-in" in client.get("/traps/T2").text
        asked = client.get("/api/v1/hub/nodes", headers=hub).json()["photo_requests"]
        assert list(asked) == ["T2"] and datetime.fromisoformat(asked["T2"]).tzinfo is not None

        assert _upload(client, cam_key, "T2", "old", when=before).status_code == 201  # taken before the request
        assert "T2" in client.get("/api/v1/hub/nodes", headers=hub).json()["photo_requests"]
        assert _upload(client, cam_key, "T2", "new").status_code == 201
        assert client.get("/api/v1/hub/nodes", headers=hub).json()["photo_requests"] == {}
        assert "Take a photo now" in client.get("/traps/T2").text


def test_error_status_says_why_on_hover_and_links_to_the_photo():
    from sentinel_server.models import Capture
    with TestClient(create_app()) as client:
        _add(client, trap_id="T1", kind="hub", name="Fieldhouse")
        _, cam_key = _add(client, trap_id="T2", kind="esp32", hub_id="T1")
        assert _upload(client, cam_key, "T2", "e1").status_code == 201
        with session_scope() as db:
            cap = db.query(Capture).filter_by(trap_id="T2").one()
            cap.status, cap.error, cap_id = "failed", "photo not used: no liner grid found", cap.id
        link = f'<a class="ap-badge warn" href="/captures/{cap_id}" title="Newest photo failed: photo not used: no liner grid found">Error'
        for url in ("/", "/traps/T2", "/traps/T1", "/manage"):
            assert link in client.get(url).text, url


def test_overview_shows_a_hub_before_any_camera_is_added():
    """A fresh install has a hub and no cameras yet: the hub table sat inside the trap-rows block, so the
    page couldn't say whether the hub was checking in."""
    with TestClient(create_app()) as client:
        _add(client, trap_id="T1", kind="hub", name="Fieldhouse hub")
        page = client.get("/").text
    assert "No cameras yet" in page
    assert '>Hubs</h2>' in page and "Fieldhouse hub" in page and "0 cameras" in page


def test_stylesheet_url_changes_with_its_contents():
    # A deploy must not leave browsers on a cached old app.css with the new pages.
    import hashlib

    from sentinel_server import app as app_module
    css = (app_module.HERE / "static" / "app.css").read_bytes()
    with TestClient(create_app()) as client:
        page = client.get("/").text
        assert f'href="/static/app.css?v={hashlib.sha256(css).hexdigest()[:12]}"' in page


def test_dashboard_forms_from_another_site_are_refused():
    with TestClient(create_app()) as client:  # TestClient sends Host: testserver
        form = {"trap_id": "T1", "kind": "pi", "name": "", "block": "", "lure": "CM"}
        r = client.post("/manage/traps", data=form, headers={"Origin": "https://evil.example"})
        assert r.status_code == 403
        assert client.post("/manage/traps", data=form, headers={"Origin": "null"}).status_code == 403
        r = client.post("/manage/traps", data=form, headers={"Referer": "https://evil.example/page"})
        assert r.status_code == 403
        with session_scope() as db:
            assert db.get(Trap, "T1") is None

        # the dashboard's own form, and a script with no Origin, still work
        assert client.post("/manage/traps", data=form, headers={"Origin": "http://testserver"}).status_code == 200
        assert _add(client, trap_id="T2", kind="pi")[0] == 200
        # the device API is signed with the trap's own key, so Origin doesn't matter there
        r = client.post("/api/v1/hub/claim", json={"code": "ABCDEFGHJK"}, headers={"Origin": "https://evil.example"})
        assert r.status_code == 404

        page = client.get("/manage")
        assert page.headers["x-frame-options"] == "DENY"
        assert page.headers["x-content-type-options"] == "nosniff"
