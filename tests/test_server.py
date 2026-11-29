"""Task 6/7/8: endpoints REST, WebSocket del gimbal e index."""

import sys, os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest
from fastapi.testclient import TestClient
from cabina.server import create_app
from cabina.camera_service import CameraService
from cabina.presets import PresetStore


@pytest.fixture
def client(fake_camera, fake_factory, tmp_path):
    svc = CameraService(factory=fake_factory)
    store = PresetStore(str(tmp_path / "presets.json"))
    app = create_app(svc, store)
    return TestClient(app), fake_camera


def test_gimbal_center_endpoint_recenters(client):
    c, fake = client
    r = c.post("/api/gimbal/center")
    assert r.status_code == 200
    assert ("recenter", ()) in fake.calls


def test_status_endpoint(client):
    c, _ = client
    r = c.get("/api/status")
    assert r.status_code == 200
    assert "connected" in r.json()


def test_post_exposure_iso_calls_service(client):
    c, fake = client
    r = c.post("/api/exposure", json={"iso": 400})
    assert r.status_code == 200
    assert ("set_iso", (400,)) in fake.calls


def test_post_video_calls_service(client):
    c, fake = client
    c.post("/api/video", json={"resolution": "4k", "fps": 30})
    assert ("set_video", ("4k", 30)) in fake.calls


def test_post_record_start(client):
    c, fake = client
    r = c.post("/api/record", json={"action": "start"})
    assert r.json()["recording"]["state"] == "on"


def test_apply_preset_endpoint(client):
    c, fake = client
    c.post("/api/presets", json={"name": "look", "profile": {"iso": 800}})
    assert "look" in c.get("/api/presets").json()["presets"]
    c.post("/api/presets/look/apply")
    assert ("set_iso", (800,)) in fake.calls


def test_ws_gimbal_sends_speed(client):
    import time

    c, fake = client
    with c.websocket_connect("/ws/gimbal") as ws:
        ws.send_json({"yaw": 30})
        time.sleep(0.2)
    assert any(x[0] == "gimbal_speed" for x in fake.calls)


def test_ws_disconnect_stops_gimbal(client):
    import time

    c, fake = client
    with c.websocket_connect("/ws/gimbal") as ws:
        ws.send_json({"yaw": 10})
        time.sleep(0.1)
    time.sleep(0.2)
    assert any(x[0] == "gimbal_stop" for x in fake.calls)


def test_index_served(client):
    c, _ = client
    r = c.get("/")
    assert r.status_code == 200
    assert "Cabina" in r.text
