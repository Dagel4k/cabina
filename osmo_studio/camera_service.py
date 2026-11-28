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
            self._recording = "unknown"  # tras (re)conectar no sabemos el estado real
            self._ensure()
            return self.status()

    @staticmethod
    def _interpret(resp):
        """Normaliza la respuesta de la cámara a (accepted, resp_hex) JSON-safe.
        b'\\x00' o None = aceptado/aplicado; b'\\xee'/otros = rechazado."""
        raw = resp[-1] if isinstance(resp, tuple) else resp
        if raw is None:
            return True, None  # sin respuesta suele ser "aplicado" (cambios de modo)
        if isinstance(raw, (bytes, bytearray)):
            return bytes(raw) == b"\x00", bytes(raw).hex()
        return True, str(raw)

    def do(self, action, *args, **kw):
        """Ejecuta un método de la cámara bajo el lock. Devuelve {ok, accepted, resp}."""
        with self._lock:
            cam = self._ensure()
            if cam is None:
                return {
                    "ok": False,
                    "accepted": False,
                    "reason": self.reason or "no_camera",
                }
            try:
                resp = getattr(cam, action)(*args, **kw)
                accepted, rhex = self._interpret(resp)
                return {"ok": True, "accepted": accepted, "resp": rhex}
            except Exception as e:  # desconexión a mitad de sesión
                self._cam = None
                self.reachable = False
                self.reason = "no_camera"
                self._recording = "unknown"
                return {
                    "ok": False,
                    "accepted": False,
                    "reason": "no_camera",
                    "error": str(e),
                }

    # ---- grabación (estado inferido; el comando real es un toggle) ----
    def record_start(self):
        with self._lock:
            if self._recording != "on":
                r = self.do("record_toggle")
                self._recording = "on" if r.get("ok") else "unknown"
            return self.status()

    def record_stop(self):
        with self._lock:
            # Toggle ciego: manda stop si creemos que graba o si no estamos seguros.
            if self._recording in ("on", "unknown"):
                r = self.do("record_toggle")
                self._recording = "off" if r.get("ok") else "unknown"
            return self.status()

    # ---- lector de telemetría en segundo plano (link-alive) ----
    def poll_once(self):
        """Lee push una vez bajo el lock; si llega algo, marca link vivo."""
        with self._lock:
            cam = self._cam
            if cam is None:
                return
            try:
                frames = cam.read_push(0.05)
            except Exception:
                return
            if frames:
                self._last_push = time.time()

    def start_reader(self, interval=0.3):
        if self._reader is not None:
            return
        stop = threading.Event()

        def loop():
            while not stop.is_set():
                self.poll_once()
                stop.wait(interval)

        t = threading.Thread(target=loop, daemon=True)
        t.start()
        self._reader, self._reader_stop = t, stop

    def stop_reader(self):
        if self._reader_stop is not None:
            self._reader_stop.set()
            self._reader = self._reader_stop = None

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
