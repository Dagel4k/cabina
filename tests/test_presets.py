"""Task 4: PresetStore (persistencia) y apply_preset (orden correcto)."""

import sys, os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from osmo_studio.presets import PresetStore, apply_preset
from osmo_studio.camera_service import CameraService


def test_save_list_get_roundtrip(tmp_path):
    p = tmp_path / "presets.json"
    store = PresetStore(str(p))
    prof = {"mode": "video", "resolution": "4k", "fps": 30, "iso": 400}
    store.save("talking head", prof)
    assert store.list() == ["talking head"]
    assert store.get("talking head") == prof
    # persiste: un store nuevo lo lee
    assert PresetStore(str(p)).get("talking head") == prof


def test_delete(tmp_path):
    store = PresetStore(str(tmp_path / "p.json"))
    store.save("a", {"iso": 100})
    store.delete("a")
    assert store.list() == []


def test_apply_sets_manual_before_iso_shutter(fake_camera, fake_factory):
    svc = CameraService(factory=fake_factory)
    apply_preset(svc, {"iso": 800, "shutter": "1/120"})
    names = [c[0] for c in fake_camera.calls]
    assert (
        "set_exposure_mode" in names and "set_iso" in names and "set_shutter" in names
    )
    assert names.index("set_exposure_mode") < names.index("set_iso")
    assert names.index("set_exposure_mode") < names.index("set_shutter")
    # y fue a Manual
    assert ("set_exposure_mode", ("manual",)) in fake_camera.calls


def test_apply_skips_missing_keys(fake_camera, fake_factory):
    svc = CameraService(factory=fake_factory)
    apply_preset(svc, {"wb": 5600})
    assert fake_camera.calls == [("set_white_balance", (5600,))]
