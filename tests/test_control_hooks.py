"""Task 1: hooks de osmo.control para el servicio web (sin hardware)."""

import sys, os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from osmo import control


def _bare():
    """Instancia Pocket4 sin abrir USB (para test), con send() neutralizado."""
    cam = control.Pocket4.__new__(control.Pocket4)
    cam.last_set = {}
    cam.send = lambda *a, **k: b"\x00"
    return cam


def test_last_set_records_iso():
    cam = _bare()
    cam.set_iso(400)
    assert cam.last_set["iso"] == 400


def test_last_set_records_video_and_wb():
    cam = _bare()
    cam.set_video("4k", 30)
    cam.set_white_balance(5600)
    assert cam.last_set["resolution"] == "4k"
    assert cam.last_set["fps"] == 30
    assert cam.last_set["wb"] == 5600


def test_try_open_no_camera_returns_reason(monkeypatch):
    monkeypatch.setattr(control, "find_dev", lambda: None)
    inst, reason = control.Pocket4.try_open()
    assert inst is None
    assert reason == "no_camera"
