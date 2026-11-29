"""
Control profesional de la DJI Osmo Pocket 4 desde la PC (USB-C, DUML).

Canal confirmado por RE + hardware (ver docs/PROTOCOL.md s9-s10, docs/CONTROL.md):
  - USB-C, interface 4 (necesita WinUSB/Zadig en esa interfaz).
  - host USB = 0x2a  ->  receptor cámara 0x01 / gimbal 0x04.
  - respuesta DUML: 0x00 = aceptado/aplicado; 0xee/0xe0/... = rechazado.

Pensado para estudio fijo: conectas la cámara por cable y controlas TODO desde la PC,
de forma repetible y precisa (lo que Mimo no da).

CONFIRMADO en hardware: resolución+fps, grabar (toggle), gimbal (yaw/roll/pitch).
DERIVADO del SDK (envía y reporta 00/ee; afinar valores con la cámara a la vista):
  foto, modo de trabajo, ISO, obturador, EV, balance de blancos, modo de exposición.
"""

import struct
import time

VID, PID = 0x2CA3, 0x0020
IFACE = 4
HOST = 0x2A  # dirección del host (PC) sobre USB
CAM = 0x01  # receptor cámara
GIMBAL = 0x04  # receptor gimbal

# ---- tablas de códigos (confirmadas en pantalla salvo nota) ----
# Resolución: depende de la ORIENTACIÓN FÍSICA (horizontal vs vertical).
# CONFIRMADO en pantalla por Daniel ciclando el menú de la cámara (2026-11-28).
# La orientación va EN el código; cada resolución soporta 24/25/30/48/50/60 fps.
# Enviar un código de la orientación contraria a la física de la cámara → rechazo (ee).
RES = {
    "4k": 0x10,  # 4K horizontal (3840x2160) — CONFIRMADO
    "1080": 0x0A,  # 1080 horizontal (1920x1080) — CONFIRMADO
    "3k_vert": 0x6C,  # 3K vertical (1728x3072) — CONFIRMADO
    "1080_vert": 0x42,  # 1080 vertical (1080x1920) — CONFIRMADO
}
# enum fps del SDK = byte14 del status (readback BLE confirmó 0x01..0x06 todos aceptados).
# 24/30/60 confirmados en pantalla; 25/48/50 por orden del enum (los únicos que faltan).
FPS = {24: 0x01, 25: 0x02, 30: 0x03, 48: 0x04, 50: 0x05, 60: 0x06}

# Gimbal: índices int16 del payload de velocidad (0x04/0x0c) — CONFIRMADO en hardware
GIMBAL_AXIS = {
    "yaw": 0,
    "roll": 1,
    "pitch": 2,
}  # yaw=pan, roll=inclinación, pitch=arriba/abajo

# Obturador: switch(enum)->código u16 del SDK. bit 0x8000 = 1/n (low = n).
# Mapa inverso útil (fracción -> código) para los valores comunes:
SHUTTER = {
    "1/8000": 0x9F40,
    "1/6400": 0x9900,
    "1/6000": 0x9770,
    "1/5000": 0x9388,
    "1/4000": 0x8FA0,
    "1/3200": 0x8C80,
    "1/3000": 0x8BB8,
    "1/2500": 0x89C4,
    "1/2000": 0x87D0,
    "1/1600": 0x8640,
    "1/1500": 0x85DC,
    "1/1250": 0x84E2,
    "1/1000": 0x83E8,
    "1/800": 0x8320,
    "1/725": 0x82D5,
    "1/640": 0x8280,
    "1/500": 0x81F4,
    "1/400": 0x8190,
    "1/350": 0x815E,
    "1/320": 0x8140,
    "1/250": 0x80FA,
    "1/240": 0x80F0,
    "1/200": 0x80C8,
    "1/180": 0x80B4,
    "1/160": 0x80A0,
    "1/125": 0x807D,
    "1/120": 0x8078,
    "1/100": 0x8064,
    "1/90": 0x805A,
    "1/80": 0x8050,
    "1/60": 0x803C,
    "1/50": 0x8032,
    "1/40": 0x8028,
    "1/30": 0x801E,
    "1/25": 0x8019,
    "1/20": 0x8014,
    "1/15": 0x800F,
    "1/10": 0x800A,
    "1/8": 0x8008,
}

# Modo de exposición (0x02/0x1e, payload [modo,0]). Válidos: 1, 3, 4.
# CONFIRMADO: modo 4 = MANUAL (habilita fijar ISO y obturador). 1 y 3 válidos (sin etiquetar aún).
EXPOSURE_MODE = {"manual": 0x04, "auto": 0x01, "mode3": 0x03}

# ISO (0x02/0x2a, 1 byte). CONFIRMADO: 0x02=50; la escala duplica por paso.
ISO = {
    50: 0x02,
    100: 0x03,
    200: 0x04,
    400: 0x05,
    800: 0x06,
    1600: 0x07,
    3200: 0x08,
    6400: 0x09,
    12800: 0x0A,
    "auto": 0x00,
}


# Perfil de modo de cámara (0x02/0xe1, 1 byte). CONFIRMADO en pantalla.
MODE_PROFILE = {"video": 0x01, "slowmo": 0x00, "timelapse": 0x02, "photo": 0x17}


# EV comp (0x02/0x2e, 1 byte). Válidos 0x07..0x19 (±3 EV en 1/3). 0x10 = 0.0 EV.
# Solo aplica fuera de Manual; en Manual el display de EV es el medidor.
def ev_code(ev):  # ev en EV (p.ej. -1.0, +2.0)
    return max(0x07, min(0x19, 0x10 + round(ev * 3)))


def _backend():
    try:
        import libusb_package

        return libusb_package.get_libusb1_backend()
    except Exception:
        return None


def find_dev():
    """Devuelve el pyusb device de la cámara, o None si no está. (Separado para test.)"""
    import usb.core

    return usb.core.find(idVendor=VID, idProduct=PID, backend=_backend())


class Pocket4:
    """Conexión de control. Úsala como context manager:
    with Pocket4() as cam:
        cam.set_video("4k", 30)
        cam.pan(30, 1.0)
    """

    def __init__(self):
        self._usb = __import__("usb.util", fromlist=["util"])
        self.last_set = {}  # estado optimista: lo último que fijamos desde la PC
        self.dev = find_dev()
        if self.dev is None:
            raise RuntimeError(
                "Osmo Pocket 4 no encontrada por USB (prendida y por USB-C?)."
            )
        try:
            self.dev.set_configuration()
        except Exception:
            pass
        intf = self.dev.get_active_configuration()[(IFACE, 0)]
        try:
            if self.dev.is_kernel_driver_active(IFACE):
                self.dev.detach_kernel_driver(IFACE)
        except Exception:
            pass
        self._usb.claim_interface(self.dev, IFACE)
        self.ep_out = self.ep_in = None
        for ep in intf:
            if (
                self._usb.endpoint_direction(ep.bEndpointAddress)
                == self._usb.ENDPOINT_OUT
            ):
                self.ep_out = ep
            else:
                self.ep_in = ep
        if not self.ep_out or not self.ep_in:
            raise RuntimeError("No encontré los endpoints BULK de la interface 4.")

    def __enter__(self):
        return self

    def __exit__(self, *a):
        try:
            self._usb.release_interface(self.dev, IFACE)
        except Exception:
            pass

    # ---- transporte ----
    def _drain(self, secs):
        import usb.core
        from osmo import duml

        t = time.time()
        buf = bytearray()
        while time.time() - t < secs:
            try:
                buf.extend(bytes(self.ep_in.read(4096, timeout=120)))
            except usb.core.USBError:
                break
        return list(duml.scan_stream(bytearray(buf)))

    def send(self, cmd_set, cmd_id, payload=b"", rcv=CAM, wait=0.6):
        """Manda un DUML y devuelve el payload de respuesta (bytes) o None."""
        import usb.core
        from osmo import duml

        self._drain(0.1)
        frame = duml.build(HOST, rcv, cmd_set, cmd_id, bytes(payload))
        try:
            self.ep_out.write(frame, timeout=1500)
        except usb.core.USBError as e:
            return ("werr", str(e))
        for p in self._drain(wait):
            if (
                p["cmd_set"] == cmd_set
                and p["cmd_id"] == cmd_id
                and (p["flags"] & 0x80)
            ):
                return p["payload"]
        return None  # sin respuesta (a veces = aplicado, p.ej. cambios de modo)

    def read_push(self, seconds):
        """Lee frames de telemetría push (NOTIFY, flags 0x00) durante 'seconds'.
        Devuelve lista de frames parseados (dict). No manda nada."""
        return [p for p in self._drain(seconds) if (p["flags"] & 0x80) == 0]

    @staticmethod
    def try_open():
        """Abre la cámara sin lanzar. Devuelve (Pocket4|None, reason) donde reason
        es "" si ok, o uno de {"no_camera","no_winusb","busy","error"}."""
        try:
            dev = find_dev()
        except Exception:
            return None, "error"
        if dev is None:
            return None, "no_camera"
        try:
            return Pocket4(), ""
        except Exception as e:
            m = str(e).lower()
            if "support" in m or "access" in m or "winusb" in m:
                return None, "no_winusb"
            if "busy" in m or "resource" in m or "claim" in m:
                return None, "busy"
            return None, "no_camera"

    @staticmethod
    def _ok(resp):
        return resp == b"\x00" or resp is None

    # ---- video ----
    def set_video(self, res, fps):
        """res: clave de RES o código int. fps: 24/30/60 o código int.
        OJO: el código de resolución válido depende de la orientación física."""
        rc = RES.get(res, res) if isinstance(res, str) else res
        fc = FPS.get(fps, fps)
        self.last_set["resolution"], self.last_set["fps"] = res, fps
        resp = self.send(0x02, 0x18, bytes([rc, fc, 0, 0, 0]))
        return self._ok(resp), resp

    # ---- keep-alive: latido para que la cámara no se auto-apague ----
    def heartbeat(self):
        """dji_general_heartbeat_req (0x00/0x0e) a la dirección general (rcv=0x00).
        La app de DJI lo manda en bucle para mantener viva/despierta la cámara.
        A rcv=0x01/0x08 lo rechaza (e0); a rcv=0x00 lo acepta (sin respuesta, broadcast).
        Enviar cada ~20s evita el auto-apagado."""
        return self.send(0x00, 0x0E, b"", rcv=0x00, wait=0.05)

    # ---- grabación: NO es toggle. [0x01]=iniciar, [0x00]=parar (CONFIRMADO). ----
    def record(self, on):
        """on=True inicia grabación (0x02/0x02 [0x01]); on=False la para ([0x00]).
        Parar es idempotente (si no graba responde 'df'); nunca inicia por accidente."""
        return self.send(0x02, 0x02, bytes([0x01 if on else 0x00]))

    # ---- modo de cámara (video/foto/slowmo/timelapse) ----
    def set_mode_profile(self, mode):
        """mode: 'video'/'photo'/'slowmo'/'timelapse' o código. CONFIRMADO (0x02/0xe1)."""
        m = MODE_PROFILE.get(mode, mode) if isinstance(mode, str) else mode
        self.last_set["mode"] = mode
        return self.send(0x02, 0xE1, bytes([m]), wait=0.3)

    # ---- foto ----
    def take_photo(self):
        """Toma una foto. Requiere estar en modo foto (set_mode_profile('photo')). CONFIRMADO."""
        return self.send(0x02, 0x01, b"\x01")

    def photo(self, return_to_video=True):
        """Cambia a modo foto, dispara, y (opcional) regresa a video."""
        self.set_mode_profile("photo")
        time.sleep(1.5)
        r = self.take_photo()
        if return_to_video:
            time.sleep(2.5)  # esperar a que la cámara termine de guardar la foto
            self.set_mode_profile("video")
            time.sleep(0.5)
            self.set_mode_profile("video")  # reintento por si estaba ocupada guardando
        return r

    # ---- exposición ----
    def set_exposure_mode(self, mode):
        # SDK: payload = [GetProtocolExposureModeFromSDKMode(mode), 0x00] (2 bytes)
        m = EXPOSURE_MODE.get(mode, mode) if isinstance(mode, str) else mode
        self.last_set["exposure_mode"] = mode
        return self.send(0x02, 0x1E, bytes([m, 0x00]))

    def set_iso(self, iso):
        """iso: valor (50/100/.../6400) o código byte. Requiere Manual (modo 4). CONFIRMADO."""
        code = ISO.get(iso, iso)
        self.last_set["iso"] = iso
        return self.send(0x02, 0x2A, bytes([code & 0xFF]))

    def set_shutter(self, shutter):
        """shutter: '1/50' o código u16 (bit 0x8000=1/n). Requiere Manual (modo 4). CONFIRMADO.
        Payload de 7 bytes: [0x01, lo, hi, b16, 0, 0, 0]."""
        code = SHUTTER.get(shutter, shutter) if isinstance(shutter, str) else shutter
        self.last_set["shutter"] = shutter
        return self.send(
            0x02,
            0x28,
            bytes(
                [0x01, code & 0xFF, (code >> 8) & 0xFF, (code >> 16) & 0xFF, 0, 0, 0]
            ),
        )

    def set_ev(self, ev):
        """ev: valor EV (p.ej. +2.0, float) o código byte. Solo aplica FUERA de Manual."""
        code = ev_code(ev) if isinstance(ev, float) else ev
        self.last_set["ev"] = ev
        return self.send(0x02, 0x2E, bytes([code & 0xFF]))

    def set_white_balance(self, wb):
        """wb: 'auto' o temperatura en Kelvin (2000..10000). CONFIRMADO.
        Payload 2 bytes: auto=[0,0]; custom=[6, K/100] (p.ej. 4000K -> [6,0x28])."""
        self.last_set["wb"] = wb
        if wb == "auto" or wb == 0:
            return self.send(0x02, 0x2C, bytes([0x00, 0x00]))
        return self.send(0x02, 0x2C, bytes([0x06, (int(wb) // 100) & 0xFF]))

    def set_metering(self, code):
        # EV (0x2e) y metering (0x22) = 1 byte identidad (enum) segun el SDK.
        return self.send(0x02, 0x22, bytes([code & 0xFF]))

    # ---- gimbal (velocidad continua; deg/s) ----
    def gimbal_speed(self, yaw=0.0, roll=0.0, pitch=0.0):
        """Fija velocidad instantánea del gimbal (grados/s). Hay que refrescarlo
        periódicamente y mandar 0 para frenar."""
        vals = [0, 0, 0]
        # yaw invertido: en el protocolo, positivo gira a la izquierda (confirmado en
        # hardware). Lo negamos para que yaw>0 = derecha en botones, flechas y CLI.
        vals[GIMBAL_AXIS["yaw"]] = int(-yaw * 10)
        vals[GIMBAL_AXIS["roll"]] = int(roll * 10)
        vals[GIMBAL_AXIS["pitch"]] = int(pitch * 10)
        pl = struct.pack("<hhh", *vals) + bytes([0x81, 0x80])
        # fire-and-forget: no esperamos respuesta (latencia baja para movimiento fluido)
        return self.send(0x04, 0x0C, pl, rcv=GIMBAL, wait=0.0)

    def recenter(self):
        """Regresa el gimbal al centro y lo deja parejo (horizontal).
        0x04/0x4c [0x01] = set_work_mode_and_return_center. CONFIRMADO en hardware
        (2026-11-28): queda parejo según la calibración de horizonte de la cámara."""
        return self.send(0x04, 0x4C, b"\x01", rcv=GIMBAL, wait=0.2)

    def gimbal_stop(self):
        return self.send(
            0x04, 0x0C, b"\x00\x00\x00\x00\x00\x00\x81\x00", rcv=GIMBAL, wait=0.02
        )

    def gimbal_move(self, axis, deg_s, duration):
        """Mueve un eje ('yaw'/'roll'/'pitch') a deg_s grados/s por 'duration' seg y frena."""
        kw = {axis: deg_s}
        t = time.time()
        while time.time() - t < duration:
            self.gimbal_speed(**kw)
            time.sleep(0.08)
        for _ in range(3):
            self.gimbal_stop()
            time.sleep(0.04)

    def pan(self, deg_s, duration):
        self.gimbal_move("yaw", deg_s, duration)

    def tilt(self, deg_s, duration):
        self.gimbal_move("pitch", deg_s, duration)


def _cli():
    import argparse

    ap = argparse.ArgumentParser(description="Control de la Osmo Pocket 4 desde la PC")
    sub = ap.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("video")
    v.add_argument("res")
    v.add_argument("fps", type=int)
    rc = sub.add_parser("record")
    rc.add_argument("state", choices=["on", "off"])
    sub.add_parser("photo")
    md = sub.add_parser("mode")
    md.add_argument("profile", choices=list(MODE_PROFILE))
    g = sub.add_parser("gimbal")
    g.add_argument("axis", choices=list(GIMBAL_AXIS))
    g.add_argument("deg_s", type=float)
    g.add_argument("secs", type=float)
    em = sub.add_parser("expmode")
    em.add_argument("mode")
    iso = sub.add_parser("iso")
    iso.add_argument("value", type=lambda x: int(x, 0))  # 50/100/.../6400 o código
    sh = sub.add_parser("shutter")
    sh.add_argument("value")  # '1/120' o código
    ev = sub.add_parser("ev")
    ev.add_argument("value")  # '+2.0' o código hex
    wb = sub.add_parser("wb")
    wb.add_argument("value")  # 'auto' o Kelvin (p.ej. 5600)
    a = ap.parse_args()
    with Pocket4() as cam:
        if a.cmd == "video":
            print(cam.set_video(a.res, a.fps))
        elif a.cmd == "record":
            print(cam.record(a.state == "on"))
        elif a.cmd == "photo":
            print(cam.photo())  # cambia a foto, dispara, vuelve a video
        elif a.cmd == "mode":
            print(cam.set_mode_profile(a.profile))
        elif a.cmd == "gimbal":
            cam.gimbal_move(a.axis, a.deg_s, a.secs)
            print("ok")
        elif a.cmd == "expmode":
            print(cam.set_exposure_mode(a.mode))
        elif a.cmd == "iso":
            print(cam.set_iso(a.value))
        elif a.cmd == "shutter":
            print(cam.set_shutter(a.value))
        elif a.cmd == "ev":
            v = float(a.value) if any(c in a.value for c in ".+-") else int(a.value, 0)
            print(cam.set_ev(v))
        elif a.cmd == "wb":
            print(cam.set_white_balance("auto" if a.value == "auto" else int(a.value)))


if __name__ == "__main__":
    _cli()
