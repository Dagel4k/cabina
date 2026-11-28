"""Shot-list = lista ORDENADA de planos para un rodaje planificado.

Cada plano: {id, name, note, profile, done}. El profile es un perfil de cámara
como el de los presets (resolution/fps/iso/shutter/ev/wb/mode/exposure_mode) y se
aplica con osmo_studio.presets.apply_preset. A diferencia de los presets (dict sin
orden), aquí el orden importa (es la secuencia de rodaje) y cada plano se marca hecho.
"""

import json
import os
import uuid

DEFAULT_PATH = os.path.join(os.path.expanduser("~"), ".osmo-studio", "shots.json")


class ShotStore:
    def __init__(self, path=DEFAULT_PATH):
        self.path = path

    def _load(self):
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                data = json.load(f)
                return data if isinstance(data, list) else []
        except (FileNotFoundError, ValueError):
            return []

    def _save_all(self, data):
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

    def add(self, name, profile=None, note=""):
        data = self._load()
        shot = {
            "id": uuid.uuid4().hex[:8],
            "name": name,
            "note": note or "",
            "profile": dict(profile or {}),
            "done": False,
        }
        data.append(shot)
        self._save_all(data)
        return shot

    def list(self):
        return self._load()

    def get(self, sid):
        return next((s for s in self._load() if s["id"] == sid), None)

    def set_done(self, sid, done):
        data = self._load()
        for s in data:
            if s["id"] == sid:
                s["done"] = bool(done)
        self._save_all(data)

    def delete(self, sid):
        self._save_all([s for s in self._load() if s["id"] != sid])
