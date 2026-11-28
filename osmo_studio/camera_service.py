"""CameraService: dueño único de la conexión USB a la Pocket 4.

- Serializa TODO acceso al USB con un lock (un solo cliente).
- Mantiene estado optimista (lo último fijado desde la PC).
- Conecta de forma perezosa y se recupera de desconexiones.
- Estado de grabación inferido (Task 3) y link-alive por telemetría (Task 5).
"""

import threading
import time


def _default_factory():
    from osmo.control import Pocket4

    return Pocket4.try_open()


class CameraService:
    def __init__(self, factory=None):
        self._factory = factory or _default_factory
        self._lock = threading.RLock()
        self._cam = None
        self.reachable = False
        self.reason = ""
        # grabación inferida (Task 3)
        self._recording = "off"  # "on" | "off" | "unknown"
        # link-alive (Task 5)
        self._last_push = 0.0
        self._reader = None
        self._reader_stop = None

    # ---- conexión ----
    def _ensure(self):
        if self._cam is None:
            cam, reason = self._factory()
            self._cam = cam
            self.reachable = cam is not None
            self.reason = reason if cam is None else ""
        return self._cam

    def connect(self):
        with self._lock:
            self._cam = None
            self._ensure()
            return self.status()

    def do(self, action, *args, **kw):
        """Ejecuta un método de la cámara bajo el lock. Devuelve {ok, resp|reason}."""
        with self._lock:
            cam = self._ensure()
            if cam is None:
                return {"ok": False, "reason": self.reason or "no_camera"}
            try:
                resp = getattr(cam, action)(*args, **kw)
                return {"ok": True, "resp": resp}
            except Exception as e:  # desconexión a mitad de sesión
                self._cam = None
                self.reachable = False
                self.reason = "no_camera"
                return {"ok": False, "reason": "no_camera", "error": str(e)}

    # ---- grabación (estado inferido; el comando real es un toggle) ----
    def record_start(self):
        with self._lock:
            if self._recording in ("off", "unknown"):
                self.do("record_toggle")
            self._recording = "on"
            return self.status()

    def record_stop(self):
        with self._lock:
            if self._recording in ("on", "unknown"):
                self.do("record_toggle")
            self._recording = "off"
            return self.status()

    # ---- estado ----
    def status(self):
        with self._lock:
            settings = {}
            if self._cam is not None:
                settings = dict(getattr(self._cam, "last_set", {}))
            link_age = time.time() - self._last_push if self._last_push else None
            return {
                "connected": self.reachable,
                "reason": self.reason,
                "source": "pc",  # los valores son optimistas (fijados desde PC)
                "recording": {"state": self._recording, "inferred": True},
                "link": {
                    "alive": link_age is not None and link_age < 3.0,
                    "age_s": link_age,
                },
                **settings,
            }
