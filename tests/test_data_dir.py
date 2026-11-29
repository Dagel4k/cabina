"""Carpeta de datos: ~/.cabina, salvo que solo exista la de antes (~/.osmo-studio)."""

import sys, os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from cabina.presets import data_dir


def _home(monkeypatch, tmp_path):
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("HOME", str(tmp_path))


def test_nueva_instalacion_usa_cabina(monkeypatch, tmp_path):
    _home(monkeypatch, tmp_path)
    assert data_dir() == os.path.join(str(tmp_path), ".cabina")


def test_si_solo_existe_la_vieja_la_sigue_usando(monkeypatch, tmp_path):
    _home(monkeypatch, tmp_path)
    (tmp_path / ".osmo-studio").mkdir()
    assert data_dir() == os.path.join(str(tmp_path), ".osmo-studio")


def test_si_existen_las_dos_gana_cabina(monkeypatch, tmp_path):
    _home(monkeypatch, tmp_path)
    (tmp_path / ".osmo-studio").mkdir()
    (tmp_path / ".cabina").mkdir()
    assert data_dir() == os.path.join(str(tmp_path), ".cabina")
