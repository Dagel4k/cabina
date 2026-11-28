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
    def __init__(self, factory=None, ble_reader=None):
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
        # espejo en vivo por BLE (None = sin espejo; se arranca con start_ble())
        self._ble = ble_reader
        # keep-alive (latido para que la cámara no se auto-apague)
        self._hb = None
        self._hb_stop = None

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
            r = self.do("record", True)  # [0x01] = iniciar (explícito, no toggle)
            self._recording = "on" if r.get("ok") else "unknown"
            return self.status()

    def record_stop(self):
        with self._lock:
            r = self.do("record", False)  # [0x00] = parar; seguro de mandar siempre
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

    # ---- espejo en vivo por BLE ----
    def start_ble(self):
        """Arranca el lector BLE (espejo del estado real). Idempotente."""
        if self._ble is None:
            from osmo.ble_reader import BleReader

            self._ble = BleReader()
        self._ble.start()

    def stop_ble(self):
        if self._ble is not None:
            self._ble.stop()

    # ---- keep-alive del enlace USB (el auto-apagado se desactiva en el menú de la cámara) ----
    def _keepalive_tick(self):
        """Ping ligero (0x00/0x0e) solo para mantener caliente el enlace USB (evita que
        Windows lo suspenda). El AUTO-APAGADO de la cámara NO se resetea por software:
        se desactiva en el menú de la cámara (Auto apagado = Nunca), que es la solución real.
        (Reaplicar el modo de video NO funcionó: la cámara ignora un set sin cambio.)"""
        self.do("heartbeat")

    def start_heartbeat(self, interval=60):
        """Mantiene la cámara despierta con actividad real cada 'interval' s, para poder
        trabajar sin tocarla físicamente. Idempotente."""
        if self._hb is not None:
            return
        stop = threading.Event()

        def loop():
            while not stop.is_set():
                self._keepalive_tick()
                stop.wait(interval)

        t = threading.Thread(target=loop, name="keep-alive", daemon=True)
        t.start()
        self._hb, self._hb_stop = t, stop

    def stop_heartbeat(self):
        if self._hb_stop is not None:
            self._hb_stop.set()
            self._hb = self._hb_stop = None

    def _live_state(self):
        """(live_dict, ble_info) desde el push BLE, o ({}, desconectado)."""
        if self._ble is None:
            return {}, {"connected": False, "age_s": None, "name": None}
        snap = self._ble.snapshot()
        live = {}
        raw = snap.get("raw", {})
        if snap.get("connected") and raw.get("0281"):
            from osmo.ble_decode import parse_shot_params

            live = parse_shot_params(bytes.fromhex(raw["0281"]))
        return live, {
            "connected": bool(snap.get("connected")),
            "age_s": snap.get("age_s"),
            "name": snap.get("name"),
        }

    # ---- estado ----
    def status(self):
        with self._lock:
            last_set = {}
            if self._cam is not None:
                last_set = dict(getattr(self._cam, "last_set", {}))
            # canoniza: wb -> white_balance (para que el valor BLE lo pueda sobreescribir)
            if "wb" in last_set:
                last_set.setdefault("white_balance", last_set.pop("wb"))

            live, ble = self._live_state()
            merged = dict(last_set)
            origin = {k: "pc" for k in last_set}  # fijado desde PC (optimista)
            for k, v in live.items():
                merged[k] = v
                origin[k] = "ble"  # leído en vivo de la cámara

            # link-alive: el push BLE manda; si no hay espejo, cae al poll USB
            if ble["connected"] and ble["age_s"] is not None:
                age = ble["age_s"]
                alive = age < 3.0
            else:
                age = time.time() - self._last_push if self._last_push else None
                alive = age is not None and age < 3.0

            return {
                "connected": self.reachable,  # control USB alcanzable
                "reason": self.reason,
                "source": "ble" if ble["connected"] else "pc",
                "recording": {"state": self._recording, "inferred": True},
                "link": {"alive": alive, "age_s": age},
                "ble": ble,  # estado del espejo (conectado?, edad, nombre)
                "origin": origin,  # por campo: "ble" (en vivo) | "pc" (fijado)
                **merged,
            }
