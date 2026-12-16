"""The set-up walkthrough (stage 16): a hub, then a camera, each step finishing when the device reports in."""
import io
import json

from fastapi.testclient import TestClient
from PIL import Image

from sentinel_server import fleet
from sentinel_server.app import create_app


def _jpeg() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (64, 48), (230, 230, 210)).save(buf, "JPEG")
    return buf.getvalue()


def test_a_hub_then_a_camera_step_by_step():
    with TestClient(create_app()) as client:
        start = client.get("/setup").text
        assert "Add the hub" in start and "Where the code is" in start and "disabled" in start
        assert "Set up step by step" in client.get("/manage").text

        bad = client.post("/setup/hub", data={"code": "0000"})
        assert bad.status_code == 422 and "pairing code is 10 letters" in bad.text
        code = fleet.new_hub_code()
        r = client.post("/setup/hub", data={"code": code, "name": "Packing shed"}, follow_redirects=False)
        hub_id = r.headers["location"].rsplit("/", 1)[1]
        assert r.headers["location"] == f"/setup/wait/{hub_id}"
        assert "Waiting for hub Packing shed" in client.get(r.headers["location"]).text
        assert client.get(f"/setup/status/{hub_id}").json() == {"done": False, "text": "Not heard from yet"}

        key = client.post("/api/v1/hub/claim", json={"code": code}).json()["api_key"]
        hub = {"Authorization": f"Bearer {key}"}
        k = fleet.pairing_key("7F3A2C", "K7QM3XTP9RWAB2CD")  # the camera's, from the secret on its sticker
        client.post("/api/v1/hub/pairing", headers=hub,
                    json={"waiting": [{"code": "7f3a2c", "rssi": -61, "proof": fleet.pairing_proof(k)}]})
        assert client.get(f"/setup/status/{hub_id}").json() == {"done": True, "text": "Heard from just now"}

        assert "Add a camera" in client.get("/setup").text  # a hub now, so it starts at the camera
        assert client.get("/setup/waiting").json() == [{"code": "7F3A2C", "hub": hub_id, "rssi": -61, "seen": "just now"}]
        assert client.post("/setup/camera", data={"code": "AAAAAA"}).status_code == 422
        assert client.post("/setup/camera", data={"code": "7F3A2C", "secret": "K7QM3XTP9RWAB2CE"}).status_code == 422
        r = client.post("/setup/camera", data={"code": "7F3A2C", "secret": "K7QM-3XTP-9RWA-B2CD", "name": "Row 4",
                                               "lure": "OFM"}, follow_redirects=False)
        cam_id = r.headers["location"].rsplit("/", 1)[1]
        assert r.headers["location"] == f"/setup/place/{cam_id}"
        place = client.get(r.headers["location"]).text
        assert "Oriental fruit moth traps go 5 to 6 ft up" in place and f'value="/setup/wait/{cam_id}"' in place
        moved = client.post(f"/traps/{cam_id}/location", data={"lat": "42.44", "lon": "-76.47", "next": f"/setup/wait/{cam_id}"},
                            follow_redirects=False)
        assert moved.headers["location"] == f"/setup/wait/{cam_id}"
        assert client.get(f"/setup/status/{cam_id}").json()["done"] is False

        sealed = client.post("/api/v1/hub/pairing", headers=hub, json={"waiting": []}).json()["assigned"]["7F3A2C"]
        cam_key = fleet.open_key(k, cam_id, sealed)
        meta = {"capture_uid": "first", "trap_id": cam_id, "captured_at": "2026-12-10T15:00:00+00:00"}
        client.post("/api/v1/captures", headers={"Authorization": f"Bearer {cam_key}"},
                    files={"image": ("first.jpg", _jpeg(), "image/jpeg")}, data={"meta": json.dumps(meta)})
        s = client.get(f"/setup/status/{cam_id}").json()
        assert s["done"] is True and s["text"] == "First photo just now" and s["url"].startswith("/captures/")
