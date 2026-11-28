"""
osmo.ble_reader — Lector de estado en vivo de la Osmo Pocket 4 por BLE.

Corre bleak en un hilo propio con su event loop. La cámara, tras conectar+auth,
empuja ~32 frames/s por la característica fff4 (NOTIFY, flag 0x00). Guardamos el
ÚLTIMO payload crudo de cada (cmd_set, cmd_id) de interés; el mapeo byte->ajuste
vive en osmo.ble_decode (funciones puras, testeables con fixtures).

Receta validada en hardware (ver docs/STATUS.md):
  - escanear por nombre (OsmoPocket4-XXXX),
  - start_notify(fff4) + start_notify(fff5),
  - write fff4 [0x01, 0x00],
  - auth SIMPLE 0x07/0x45 = PackString(ident)+PackString(pin)  (SIN 0x07/0x39: ese calla el push),
  - escuchar el push.

Transporte independiente del USB: control por USB + lectura por BLE coexisten.
"""

import asyncio
import threading
import time

from . import duml

NAME_KEYS = ("osmopocket", "osmo", "pocket", "dji")
IDENT, PIN = "000000000000000", "0000"

# Payloads de estado que nos interesan (cmd_set, cmd_id):
WATCH = {
    (0x02, 0x81),  # shot params (iso, res, fps, wb, exp mode...)
    (0x02, 0x87),  # metering
    (0x02, 0xDC),  # estado cámara (grabación?, batería?, SD?)
    (0x00, 0xF1),  # device/common push
}


def _ps(s: str) -> bytes:
    return bytes([len(s)]) + s.encode()


def _auth_frame() -> bytes:
    # APP(0x02) -> WIFI(0x07), cmd 0x07/0x45, payload = PackString(ident)+PackString(pin)
    return duml.build(
        duml.ADDR["APP"], duml.ADDR["WIFI"], 0x07, 0x45, _ps(IDENT) + _ps(PIN)
    )


class BleReader:
    """Lee el push BLE en segundo plano. Thread-safe. Reconexión automática."""

    def __init__(self, name_keys=NAME_KEYS, watch=WATCH, scan_timeout=10.0):
        self.name_keys = tuple(name_keys)
        self.watch = set(watch)
        self.scan_timeout = scan_timeout
        self._lock = threading.Lock()
        self._raw = {}  # (cs,cid) -> (payload: bytes, ts: float)
        self._connected = False
        self._addr = None
        self._name = None
        self._last_push = 0.0
        self._rx = bytearray()
        self._stop = threading.Event()
        self._thread = None

    # ---- ciclo de vida ----
    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._run, name="ble-reader", daemon=True
        )
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=6.0)
            self._thread = None

    # ---- lectura thread-safe ----
    def snapshot(self):
        with self._lock:
            age = (time.time() - self._last_push) if self._last_push else None
            return {
                "connected": self._connected,
                "name": self._name,
                "addr": self._addr,
                "age_s": age,
                "raw": {
                    f"{cs:02x}{cid:02x}": pl.hex()
                    for (cs, cid), (pl, _ts) in self._raw.items()
                },
            }

    def latest(self, cs, cid):
        """(payload bytes, age_s) del último frame de ese comando, o (None, None)."""
        with self._lock:
            v = self._raw.get((cs, cid))
            if not v:
                return None, None
            return v[0], time.time() - v[1]

    @property
    def connected(self):
        with self._lock:
            return self._connected

    # ---- interno ----
    def _run(self):
        try:
            asyncio.run(self._loop())
        except Exception:
            pass

    async def _loop(self):
        while not self._stop.is_set():
            try:
                await self._session()
            except Exception:
                pass
            with self._lock:
                self._connected = False
            # backoff ~2 s, pero reactivo al stop
            for _ in range(4):
                if self._stop.is_set():
                    return
                await asyncio.sleep(0.5)

    async def _session(self):
        from bleak import BleakClient, BleakScanner

        found = await BleakScanner.discover(timeout=self.scan_timeout, return_adv=True)
        addr = name = None
        for a, (dev, adv) in found.items():
            nm = (adv.local_name or dev.name) or ""
            if any(k in nm.lower() for k in self.name_keys):
                addr, name = a, nm
                break
        if not addr:
            return
        async with BleakClient(addr, timeout=20.0) as cli:
            with self._lock:
                self._connected = cli.is_connected
                self._addr, self._name = addr, name
            await cli.start_notify(duml.CHAR_FFF4, self._on_notify)
            await cli.start_notify(duml.CHAR_FFF5, self._on_notify)
            await cli.write_gatt_char(
                duml.CHAR_FFF4, bytes([0x01, 0x00]), response=False
            )
            await asyncio.sleep(0.3)
            await cli.write_gatt_char(duml.CHAR_FFF5, _auth_frame(), response=False)
            while not self._stop.is_set() and cli.is_connected:
                await asyncio.sleep(0.3)

    def _on_notify(self, _char, data):
        self._rx.extend(bytes(data))
        for p in duml.scan_stream(self._rx):
            if p["flags"] != duml.NOTIFY:
                continue  # solo push espontáneo
            key = (p["cmd_set"], p["cmd_id"])
            if self.watch and key not in self.watch:
                continue
            now = time.time()
            with self._lock:
                self._raw[key] = (p["payload"], now)
                self._last_push = now
