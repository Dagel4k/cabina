"""Task 3: REC/STOP con estado inferido y etiquetado."""

import sys, os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from osmo_studio.camera_service import CameraService


def test_rec_start_sets_on(fake_camera, fake_factory):
    svc = CameraService(factory=fake_factory)
    st = svc.record_start()
    assert st["recording"]["state"] == "on"
    assert st["recording"]["inferred"] is True
    assert ("record_toggle", ()) in fake_camera.calls


def test_stop_when_uncertain_still_sends(fake_camera, fake_factory):
    svc = CameraService(factory=fake_factory)
    svc._recording = "unknown"
    st = svc.record_stop()
    assert ("record_toggle", ()) in fake_camera.calls
    assert st["recording"]["state"] == "off"


def test_start_idempotent_no_double_toggle(fake_camera, fake_factory):
    svc = CameraService(factory=fake_factory)
    svc.record_start()
    n = len([c for c in fake_camera.calls if c[0] == "record_toggle"])
    svc.record_start()  # ya en "on": no debe togglear de nuevo
    n2 = len([c for c in fake_camera.calls if c[0] == "record_toggle"])
    assert n == 1 and n2 == 1
