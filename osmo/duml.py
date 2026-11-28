"""
osmo.duml — DUML (DUPC) protocol for the DJI Osmo Pocket 4 over BLE.

Pure protocol: CRC, frame build/parse, and the tables reverse-engineered so far.
No Bluetooth dependency here — transport lives in the tools/.

Frame layout (little-endian unless noted):
    0x55 | len_lo | (ver<<2 | len_hi) | crc8(hdr) |
    sender | receiver | seq(BE, 2) | flags | cmd_set | cmd_id | payload | crc16(LE, 2)

    len  = 13 + len(payload)   (includes the trailing CRC16)
    crc8  over bytes [0..3)     poly 0x31  init 0xEE  refin/refout
    crc16 over bytes [0..len-2) poly 0x1021 init 0x496C refin/refout
"""

# ---- GATT ----
SERVICE = "0000fff0-0000-1000-8000-00805f9b34fb"
CHAR_FFF3 = "0000fff3-0000-1000-8000-00805f9b34fb"  # extra channel (ignores DUML)
CHAR_FFF4 = "0000fff4-0000-1000-8000-00805f9b34fb"  # notify: responses arrive here
CHAR_FFF5 = "0000fff5-0000-1000-8000-00805f9b34fb"  # write-without-response: send here

# ---- module addresses ----
ADDR = {
    "INVALID": 0x00,
    "CAMERA": 0x01,
    "APP": 0x02,
    "FC": 0x03,
    "GIMBAL": 0x04,
    "CENTER": 0x05,
    "RC": 0x06,
    "WIFI": 0x07,
    "DM36X": 0x08,
}
ADDR_NAME = {v: k for k, v in ADDR.items()}

# ---- flags (type byte) ----
REQ, RESP, NOTIFY = 0x40, 0xC0, 0x00

# ---- resolution codes: camera "Camera Shot Params" (0x02/0x81), payload byte 13 ----
# Confirmed empirically on an Osmo Pocket 4.
# CONFIRMADO en pantalla por Daniel ciclando el menú de la cámara (2026-11-28).
# La orientación va en el código. Todas soportan 24/25/30/48/50/60 fps.
RESOLUTION = {
    0x10: "4K horizontal (3840x2160)",
    0x0A: "1080 horizontal (1920x1080)",
    0x6C: "3K vertical (1728x3072)",
    0x42: "1080 vertical (1080x1920)",
}
# fps code: payload byte 14. Confirmed: 0x03=30, 0x06=60. Others pending bugreport decode.
FPS = {0x03: 30, 0x06: 60}

# Offsets inside the 0x02/0x81 "Camera Shot Params" payload (from dji-firmware-tools):
SHOT_PARAMS = {
    "iso": 5,
    "image_size": 9,
    "image_ratio": 10,
    "image_format": 12,
    "video_format": 13,
    "video_fps": 14,
    "video_fov": 15,
    "exposure_mode": 20,
    "white_balance": 23,
}
IMAGE_RATIO = {0x00: "4:3", 0x01: "16:9", 0x02: "3:2", 0x06: "other"}


# ---- CRC (Rocksoft model, reflected in and out) ----
def _reflect(x, n):
    r = 0
    for i in range(n):
        if x & (1 << i):
            r |= 1 << (n - 1 - i)
    return r


def _crc(data, width, poly, init):
    top, mask, reg = 1 << (width - 1), (1 << width) - 1, init & ((1 << width) - 1)
    for b in data:
        b = _reflect(b, 8)
        reg ^= (b << (width - 8)) & mask
        for _ in range(8):
            reg = ((reg << 1) ^ poly) & mask if reg & top else (reg << 1) & mask
    return _reflect(reg, width) & mask


def crc8(data):
    return _crc(data, 8, 0x31, 0xEE)


def crc16(data):
    return _crc(data, 16, 0x1021, 0x496C)


_seq = 0x0100


def build(
    sender, receiver, cmd_set, cmd_id, payload=b"", flags=REQ, seq=None, version=1
):
    """Build a complete DUML frame (bytes)."""
    global _seq
    if seq is None:
        seq = _seq
        _seq = (_seq + 1) & 0xFFFF
    total = 13 + len(payload)
    hdr = bytes([0x55, total & 0xFF, ((total >> 8) & 0x03) | (version << 2)])
    buf = bytearray(hdr)
    buf.append(crc8(hdr))
    buf += bytes([sender & 0xFF, receiver & 0xFF])
    buf += seq.to_bytes(2, "big")
    buf += bytes([flags, cmd_set, cmd_id])
    buf += payload
    buf += crc16(bytes(buf)).to_bytes(2, "little")
    return bytes(buf)


def parse(frame):
    """Parse one DUML frame into a dict, or None if malformed."""
    if len(frame) < 13 or frame[0] != 0x55:
        return None
    total = frame[1] | ((frame[2] & 0x03) << 8)
    if len(frame) < total:
        return None
    frame = frame[:total]
    if crc16(frame[:-2]) != int.from_bytes(frame[-2:], "little"):
        return None
    return {
        "sender": frame[4],
        "receiver": frame[5],
        "seq": int.from_bytes(frame[6:8], "big"),
        "flags": frame[8],
        "cmd_set": frame[9],
        "cmd_id": frame[10],
        "payload": frame[11:-2],
        "raw": frame,
    }


def scan_stream(buf):
    """Yield complete DUML frames from a bytearray buffer, consuming them in place."""
    while True:
        i = buf.find(0x55)
        if i < 0:
            buf.clear()
            return
        if i:
            del buf[:i]
        if len(buf) < 4:
            return
        total = buf[1] | ((buf[2] & 0x03) << 8)
        if total < 13 or total > 1024:
            del buf[0]
            continue
        if len(buf) < total:
            return
        frame = bytes(buf[:total])
        del buf[:total]
        p = parse(frame)
        if p:
            yield p


def describe(p):
    k = {REQ: "REQ", RESP: "RESP", NOTIFY: "NTF"}.get(p["flags"], f"0x{p['flags']:02x}")
    extra = ""
    if p["cmd_set"] == 0x02 and p["cmd_id"] == 0x81 and len(p["payload"]) >= 15:
        pl = p["payload"]
        extra = f"  [res={RESOLUTION.get(pl[13], hex(pl[13]))} fps={FPS.get(pl[14], hex(pl[14]))}]"
    return (
        f"{ADDR_NAME.get(p['sender'], p['sender'])}->{ADDR_NAME.get(p['receiver'], p['receiver'])} "
        f"{k} set=0x{p['cmd_set']:02x} id=0x{p['cmd_id']:02x} pl={p['payload'].hex()}{extra}"
    )
