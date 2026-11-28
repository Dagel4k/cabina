"""Shot-list: lista ordenada de planos (nombre + nota + perfil + hecho)."""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest
from fastapi.testclient import TestClient
from osmo_studio.shots import ShotStore
from osmo_studio.server import create_app
from osmo_studio.camera_service import CameraService
from osmo_studio.presets import PresetStore


def test_add_and_list(tmp_path):
    st = ShotStore(str(tmp_path / "shots.json"))
    s = st.add("Plano 1", {"iso": 400}, note="general abierto")
    assert s["id"]
    lst = st.list()
    assert len(lst) == 1
    assert lst[0]["name"] == "Plano 1"
    assert lst[0]["note"] == "general abierto"
    assert lst[0]["profile"] == {"iso": 400}
    assert lst[0]["done"] is False


def test_order_preserved(tmp_path):
    st = ShotStore(str(tmp_path / "s.json"))
    st.add("A")
    st.add("B")
    st.add("C")
    assert [s["name"] for s in st.list()] == ["A", "B", "C"]


def test_done_and_delete(tmp_path):
    st = ShotStore(str(tmp_path / "s.json"))
    a = st.add("A")
    st.add("B")
    st.set_done(a["id"], True)
    assert st.get(a["id"])["done"] is True
    st.delete(a["id"])
    assert [s["name"] for s in st.list()] == ["B"]


def test_missing_file_is_empty(tmp_path):
    st = ShotStore(str(tmp_path / "nope.json"))
    assert st.list() == []
    assert st.get("x") is None


# ---- endpoints ----
@pytest.fixture
def client(fake_camera, fake_factory, tmp_path):
    svc = CameraService(factory=fake_factory)
    app = create_app(
        svc, PresetStore(str(tmp_path / "p.json")), ShotStore(str(tmp_path / "s.json"))
    )
    return TestClient(app), fake_camera


def test_shots_crud_and_apply(client):
    c, fake = client
    r = c.post(
        "/api/shots", json={"name": "Plano A", "note": "wide", "profile": {"iso": 800}}
    )
    assert r.status_code == 200
    shots = r.json()["shots"]
    assert shots[0]["name"] == "Plano A"
    sid = shots[0]["id"]
    # aplicar => llama al servicio
    c.post(f"/api/shots/{sid}/apply")
    assert ("set_iso", (800,)) in fake.calls
    # marcar hecho
    c.post(f"/api/shots/{sid}/done", json={"done": True})
    assert c.get("/api/shots").json()["shots"][0]["done"] is True
    # borrar
    c.request("DELETE", f"/api/shots/{sid}")
    assert c.get("/api/shots").json()["shots"] == []
