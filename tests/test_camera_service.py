"""Task 2: CameraService — enrutado, estado optimista, serialización, desconexión."""

import sys, os, threading

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from osmo_studio.camera_service import CameraService


def test_do_routes_to_camera(fake_camera, fake_factory):
    svc = CameraService(factory=fake_factory)
    svc.do("set_iso", 400)
    assert fake_camera.calls[-1] == ("set_iso", (400,))


def test_status_reports_optimistic_state(fake_camera, fake_factory):
    svc = CameraService(factory=fake_factory)
    svc.do("set_iso", 400)
    st = svc.status()
    assert st["iso"] == 400
    assert st["source"] == "pc"
    assert st["connected"] is True


def test_concurrent_commands_serialized(fake_camera, fake_factory):
    svc = CameraService(factory=fake_factory)

    def worker():
        for _ in range(10):
            svc.do("set_iso", 400)

    threads = [threading.Thread(target=worker) for _ in range(4)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    # FakeCamera._rec aborta si detecta reentrancia; llegar aquí = serializado OK
    assert len(fake_camera.calls) == 40


def test_command_after_disconnect_reports_not_reachable():
    svc = CameraService(factory=lambda: (None, "no_camera"))
    r = svc.do("set_iso", 400)
    assert r["ok"] is False
    assert r["reason"] == "no_camera"


def test_do_interprets_rejection_json_safe(fake_camera, fake_factory):
    fake_camera.set_iso = lambda iso: b"\xee"  # la cámara rechaza (0xee, no UTF-8)
    svc = CameraService(factory=fake_factory)
    r = svc.do("set_iso", 400)
    assert r["accepted"] is False
    assert r["resp"] == "ee"  # string, nunca bytes crudos (evita el 500)


def test_heartbeat_sends_periodically(fake_camera, fake_factory):
    import time

    svc = CameraService(factory=fake_factory)
    svc.start_heartbeat(interval=0.05)
    time.sleep(0.25)
    svc.stop_heartbeat()
    assert any(c[0] == "heartbeat" for c in fake_camera.calls)


def test_record_unknown_on_toggle_failure(fake_camera, fake_factory):
    def boom(*a):
        raise RuntimeError("usb desconectado")

    fake_camera.record = boom
    svc = CameraService(factory=fake_factory)
    svc._recording = "on"
    st = svc.record_stop()
    assert st["recording"]["state"] == "unknown"
