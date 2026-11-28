"""Task 5: lector de telemetría marca el link como vivo."""

import sys, os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from osmo_studio.camera_service import CameraService


def test_reader_marks_link_alive(fake_camera, fake_factory):
    svc = CameraService(factory=fake_factory)
    svc.connect()
    assert svc.status()["link"]["alive"] is False  # aún sin push
    fake_camera.push_frames = [{"cmd_set": 0x02, "cmd_id": 0xDC, "flags": 0x00}]
    svc.poll_once()
    assert svc.status()["link"]["alive"] is True


def test_no_push_leaves_link_dead(fake_camera, fake_factory):
    svc = CameraService(factory=fake_factory)
    svc.connect()
    svc.poll_once()  # push_frames vacío
    assert svc.status()["link"]["alive"] is False
