"""
osmo.ble_decode — Funciones PURAS que decodifican los payloads del push BLE
(0x02/0x81 shot params, 0x02/0xdc estado) a ajustes legibles.

Offsets de 0x02/0x81 CONFIRMADOS en hardware conduciendo cambios (ver
exploration/decode_state.py y docs/STATUS.md), 2026-11-28, Osmo Pocket 4:

  byte  2-3  shutter   u16 LE; bit 0x8000 => 1/n (n = code & 0x7fff)
  byte  5    iso       código (identidad con ISO): 0x00=auto 0x02=50 ... 0x0a=12800
  byte  6    ev        0x10 = 0.0 EV; paso de 1/3 EV (en manual es el EV medido)
  byte 13    resolution video_format (ver RESOLUTION)
  byte 14    fps       0x01=24 0x03=30 0x06=60
  byte 20    exp_mode  0x01=auto 0x03=? 0x04=manual
  byte 23    wb_mode   0x00=auto 0x06=custom(Kelvin)
  byte 24    wb_kelvin Kelvin/100 (cuando wb_mode=custom)

Sin dependencias de hardware: testeable con fixtures (tests/test_ble_decode.py).
"""

from .duml import RESOLUTION
from .control import ISO, SHUTTER, EXPOSURE_MODE, FPS

ISO_BY_CODE = {v: k for k, v in ISO.items()}
SHUT_BY_CODE = {v: k for k, v in SHUTTER.items()}
EXPMODE_BY_CODE = {v: k for k, v in EXPOSURE_MODE.items()}
FPS_BY_CODE = {v: k for k, v in FPS.items()}


def _shutter_label(code):
    if code in SHUT_BY_CODE:
        return SHUT_BY_CODE[code]
    if code & 0x8000:  # 1/n
        n = code & 0x7FFF
        return f"1/{n}" if n else None
    # formato "segundos*X" raro; devolvemos el crudo
    return f"code:0x{code:04x}"


def _iso_label(code):
    if code == 0x00:
        return "auto"
    return ISO_BY_CODE.get(code, f"code:0x{code:02x}")


def parse_shot_params(pl):
    """pl: bytes del payload 0x02/0x81. Devuelve dict de ajustes (o {} si corto)."""
    if pl is None or len(pl) < 25:
        return {}
    exp_code = pl[20]
    wb_mode = pl[23]
    shutter_code = pl[2] | (pl[3] << 8)
    out = {
        "iso": _iso_label(pl[5]),
        "shutter": _shutter_label(shutter_code),
        "ev": round((pl[6] - 0x10) / 3.0, 2),
        "exposure_mode": EXPMODE_BY_CODE.get(exp_code, f"code:0x{exp_code:02x}"),
        "resolution": RESOLUTION.get(pl[13], f"code:0x{pl[13]:02x}"),
        "fps": FPS_BY_CODE.get(pl[14], f"code:0x{pl[14]:02x}"),
        "white_balance": "auto" if wb_mode == 0x00 else pl[24] * 100,
    }
    return out


def parse_camera_state(pl):
    """pl: bytes del payload 0x02/0xdc. De momento solo lo que está claro.
    La grabación no se decodifica a ciegas (ver docs/STATUS.md); se añadirá
    cuando se capture OFF/REC con etiqueta fiable."""
    if pl is None or len(pl) < 4:
        return {}
    return {"_dc_raw": pl.hex()}
