"""Installing on a phone and the pages kept for no signal (stage 15a)."""
from fastapi.testclient import TestClient

from sentinel_server import auth
from sentinel_server.app import create_app
from sentinel_server.db import session_scope

PASSWORD = "correct horse battery"


def test_the_manifest_and_worker_need_no_login_and_reach_the_public_view():
    with TestClient(create_app()) as client:
        m = client.get("/manifest.webmanifest")
        assert m.status_code == 200 and m.headers["content-type"].startswith("application/manifest+json")
        assert m.json()["display"] == "standalone" and {i["sizes"] for i in m.json()["icons"]} == {"192x192", "512x512"}
        sw = client.get("/sw.js")
        assert sw.status_code == 200 and "javascript" in sw.headers["content-type"] and "caches.open" in sw.text
        for path in ("/manifest.webmanifest", "/sw.js", "/static/icon-192.png"):
            assert client.get(path, headers={"Tailscale-Funnel-Request": "1"}).status_code == 200


def test_pages_link_the_manifest_and_logging_out_clears_what_was_kept():
    with session_scope() as db:
        auth.add_user(db, "owner@farm.test", PASSWORD, name="Olive", farm_name="Apple Hill")
    with TestClient(create_app()) as client:
        client.post("/login", data={"email": "owner@farm.test", "password": PASSWORD})
        page = client.get("/").text
        assert 'rel="manifest"' in page and 'id="offline"' in page and "data-at=" in page
        csrf = client.cookies.get("ap_csrf") or ""
        out = client.post("/logout", data={"csrf": csrf}, follow_redirects=False)
        assert out.status_code == 303 and out.headers["clear-site-data"] == '"cache", "storage"'


def test_sampling_forms_can_wait_on_the_phone():
    from sqlalchemy import select

    from sentinel_server import services
    from sentinel_server.models import Block

    with session_scope() as db:
        auth.add_user(db, "owner@farm.test", PASSWORD, name="Olive", farm_name="Apple Hill")
        services.create_trap(db, "T1", "North gate", "Block A")
        block_id = db.scalar(select(Block.id))
    with TestClient(create_app()) as client:
        client.post("/login", data={"email": "owner@farm.test", "password": PASSWORD})
        page = client.get(f"/blocks/{block_id}").text
        for what in ("Bloom stage", "Fruit check", "Harvest count"):
            assert f'data-outbox="{what}"' in page
        assert "/static/outbox.js" in page
        assert 'data-outbox="Leafroller sample"' in client.get(f"/blocks/{block_id}/oblr").text
        assert client.get("/static/outbox.js").status_code == 200
