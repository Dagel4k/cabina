"""Cámara simulada para los tests del backend (sin hardware)."""

import sys, os, time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest


class FakeCamera:
    """Imita la interfaz de osmo.control.Pocket4: registra llamadas, devuelve 0x00,
    y vigila que no haya llamadas concurrentes (para probar la serialización)."""

    def __init__(self):
        self.calls = []
        self.last_set = {}
        self._in = 0
        self.push_frames = []  # frames que read_push devolverá

    def _rec(self, name, args):
        self._in += 1
        assert self._in == 1, "llamada concurrente a la cámara (no serializada)"
        time.sleep(0.005)
        self.calls.append((name, args))
        self._in -= 1
        return b"\x00"

    # --- setters (reflejan last_set como el Pocket4 real) ---
    def set_video(self, res, fps):
        self.last_set["resolution"], self.last_set["fps"] = res, fps
        return self._rec("set_video", (res, fps))

    def set_iso(self, iso):
        self.last_set["iso"] = iso
        return self._rec("set_iso", (iso,))

    def set_shutter(self, shutter):
        self.last_set["shutter"] = shutter
        return self._rec("set_shutter", (shutter,))

    def set_ev(self, ev):
        self.last_set["ev"] = ev
        return self._rec("set_ev", (ev,))

    def set_white_balance(self, wb):
        self.last_set["wb"] = wb
        return self._rec("set_white_balance", (wb,))

    def set_exposure_mode(self, mode):
        self.last_set["exposure_mode"] = mode
        return self._rec("set_exposure_mode", (mode,))

    def set_metering(self, code):
        return self._rec("set_metering", (code,))

    def set_mode_profile(self, mode):
        self.last_set["mode"] = mode
        return self._rec("set_mode_profile", (mode,))

    def take_photo(self):
        return self._rec("take_photo", ())

    def record(self, on):
        return self._rec("record", (on,))

    def heartbeat(self):
        return self._rec("heartbeat", ())

    def recenter(self):
        return self._rec("recenter", ())

    def gimbal_speed(self, yaw=0.0, roll=0.0, pitch=0.0):
        return self._rec("gimbal_speed", (yaw, roll, pitch))

    def gimbal_stop(self):
        return self._rec("gimbal_stop", ())

    def read_push(self, seconds):
        return list(self.push_frames)


@pytest.fixture
def fake_camera():
    return FakeCamera()


@pytest.fixture
def fake_factory(fake_camera):
    """factory() -> (cam, reason), como Pocket4.try_open."""
    return lambda: (fake_camera, "")
