"""Presets = perfiles de cámara que el usuario define, con aplicación ordenada.

Un perfil es un dict con cualquiera de: mode, resolution, fps, exposure_mode,
iso, shutter, wb. Al aplicar se respeta el orden de dependencias:
  mode -> exposición Manual -> video(res/fps) -> iso -> shutter -> wb
(Manual debe fijarse antes que ISO/obturador; ver docs/CONTROL.md.)
"""

import json
import os


def data_dir():
    """Carpeta de datos (~/.cabina). Si solo existe la de antes del cambio de nombre
    (~/.osmo-studio), se sigue usando esa para no perder presets ni planos."""
    home = os.path.expanduser("~")
    nueva = os.path.join(home, ".cabina")
    vieja = os.path.join(home, ".osmo-studio")
    if os.path.isdir(vieja) and not os.path.isdir(nueva):
        return vieja
    return nueva


DEFAULT_PATH = os.path.join(data_dir(), "presets.json")


class PresetStore:
    def __init__(self, path=DEFAULT_PATH):
        self.path = path

    def _load(self):
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                return json.load(f)
        except (FileNotFoundError, ValueError):
            return {}

    def _save_all(self, data):
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

    def save(self, name, profile):
        data = self._load()
        data[name] = dict(profile)
        self._save_all(data)

    def list(self):
        return sorted(self._load().keys())

    def get(self, name):
        return self._load().get(name)

    def delete(self, name):
        data = self._load()
        data.pop(name, None)
        self._save_all(data)


def apply_preset(service, profile):
    """Aplica un perfil llamando a service.do(...) en el orden correcto.
    Omite las claves ausentes. Devuelve el status final del servicio."""
    if "mode" in profile:
        service.do("set_mode_profile", profile["mode"])
    # Manual antes de ISO/obturador
    if "exposure_mode" in profile:
        service.do("set_exposure_mode", profile["exposure_mode"])
    elif "iso" in profile or "shutter" in profile:
        service.do("set_exposure_mode", "manual")
    if "resolution" in profile and "fps" in profile:
        service.do("set_video", profile["resolution"], profile["fps"])
    if "iso" in profile:
        service.do("set_iso", profile["iso"])
    if "shutter" in profile:
        service.do("set_shutter", profile["shutter"])
    if "wb" in profile:
        service.do("set_white_balance", profile["wb"])
    return service.status()
