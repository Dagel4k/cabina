"""Task 3: REC/STOP con estado inferido y etiquetado."""

import sys, os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from osmo_studio.camera_service import CameraService


def test_rec_start_sends_on(fake_camera, fake_factory):
    svc = CameraService(factory=fake_factory)
    st = svc.record_start()
    assert st["recording"]["state"] == "on"
    assert st["recording"]["inferred"] is True
    assert ("record", (True,)) in fake_camera.calls


def test_stop_sends_off_explicitly(fake_camera, fake_factory):
    # STOP manda [0x00] siempre (no es toggle), incluso si creíamos "off" o "unknown"
    svc = CameraService(factory=fake_factory)
    svc._recording = "unknown"
    st = svc.record_stop()
    assert ("record", (False,)) in fake_camera.calls
    assert st["recording"]["state"] == "off"
