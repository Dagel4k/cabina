r"""Diagnostico SOLO-LECTURA del push BLE (sin tocar USB ni ajustes).

Conecta, suscribe fff4/fff5, auth simple (como dumpstate.py), y escucha N s
registrando TODOS los frames (cs/cid/flag) + PairingStatus + fps real.
Sirve para medir si el push BLE es fiable por si solo.

Uso:  .venv\Scripts\python tools\read_ble.py [segundos]
"""

import asyncio
import sys
import os
import time
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from bleak import BleakClient, BleakScanner

FFF4 = "0000fff4-0000-1000-8000-00805f9b34fb"
FFF5 = "0000fff5-0000-1000-8000-00805f9b34fb"
NAME_KEYS = ("osmopocket", "osmo", "pocket", "dji")
SECS = float(sys.argv[1]) if len(sys.argv) > 1 else 6.0


def _rfl(x, n):
    r = 0
    for i in range(n):
        if x & (1 << i):
            r |= 1 << (n - 1 - i)
    return r


def crc(d, w, poly, init):
    top, mask, reg = 1 << (w - 1), (1 << w) - 1, init
    for b in d:
        b = _rfl(b, 8)
        reg ^= (b << (w - 8)) & mask
        for _ in range(8):
            reg = ((reg << 1) ^ poly) & mask if reg & top else (reg << 1) & mask
    return _rfl(reg, w) & mask


_seq = 0x0100


def build(snd, rcv, cs, cid, pl=b"", flags=0x40):
    global _seq
    seq = _seq
    _seq += 1
    tot = 13 + len(pl)
    h = bytes([0x55, tot & 0xFF, ((tot >> 8) & 3) | (1 << 2)])
    b = bytearray(h)
    b.append(crc(h, 8, 0x31, 0xEE))
    b += bytes([snd, rcv]) + seq.to_bytes(2, "big") + bytes([flags, cs, cid]) + pl
    b += crc(bytes(b), 16, 0x1021, 0x496C).to_bytes(2, "little")
    return bytes(b)


def ps(s):
    return bytes([len(s)]) + s.encode()


rx = bytearray()
seen = Counter()  # (cs,cid,flag) -> n
latest = {0x81: None, 0x87: None, 0xDC: None}
pairing = []
fps_b14 = {"v": None}
FPS = {0x01: "24", 0x03: "30", 0x06: "60"}


def onframe(fr):
    cs, cid, fl, pl = fr[9], fr[10], fr[8], fr[11:-2]
    seen[(cs, cid, fl)] += 1
    if cs == 0x02 and cid in latest:
        latest[cid] = pl.hex()
        if cid == 0x81 and len(pl) >= 15:
            fps_b14["v"] = pl[14]
    if cs == 0x07 and cid == 0x45:
        pairing.append(pl.hex())


def feed(data):
    rx.extend(data)
    while True:
        i = rx.find(0x55)
        if i < 0:
            rx.clear()
            return
        if i:
            del rx[:i]
        if len(rx) < 4:
            return
        tot = rx[1] | ((rx[2] & 3) << 8)
        if tot < 13 or tot > 1024:
            del rx[0]
            continue
        if len(rx) < tot:
            return
        fr = bytes(rx[:tot])
        del rx[:tot]
        if crc(fr[:-2], 16, 0x1021, 0x496C) == int.from_bytes(fr[-2:], "little"):
            onframe(fr)


def handler(_c, data):
    feed(bytes(data))


async def main():
    print(f"[read_ble] escaneo 12s ...  (escucha {SECS}s, SIN USB)")
    found = await BleakScanner.discover(timeout=12.0, return_adv=True)
    addr = None
    for a, (dev, adv) in found.items():
        name = ((adv.local_name or dev.name) or "").lower()
        if any(k in name for k in NAME_KEYS):
            addr = a
            print(f"  camara: {adv.local_name or dev.name} {a} rssi={adv.rssi}")
            break
    if not addr:
        print("  NO aparecio la camara por BLE.")
        return
    async with BleakClient(addr, timeout=20.0) as cli:
        print(f"  conectado={cli.is_connected}")
        await cli.start_notify(FFF4, handler)
        await cli.start_notify(FFF5, handler)
        await cli.write_gatt_char(FFF4, bytes([0x01, 0x00]), response=False)
        await asyncio.sleep(0.4)
        await cli.write_gatt_char(
            FFF5,
            build(0x02, 0x07, 0x07, 0x45, ps("000000000000000") + ps("0000")),
            response=False,
        )
        t0 = time.time()
        await asyncio.sleep(SECS)
        total = sum(seen.values())
        print(
            f"  PairingStatus 0x07/0x45: {pairing or '(ninguno)'}  (0001=autorizado 0002=falta)"
        )
        print(f"  frames totales en {SECS}s: {total}")
        for (cs, cid, fl), n in seen.most_common():
            print(f"    {cs:#04x}/{cid:#04x} flag=0x{fl:02x} x{n}")
        fps = FPS.get(
            fps_b14["v"], f"0x{fps_b14['v']:02x}" if fps_b14["v"] is not None else "?"
        )
        print(f"  fps real (0x81 byte14): {fps}")
        print(f"  0x02/0x81: {latest[0x81]}")
        print(f"  0x02/0xdc: {latest[0xDC]}")
        print(
            f"  VEREDICTO push-solo: {'FIABLE' if latest[0x81] else 'SIN ESTADO (solo pairing)'}"
        )


if __name__ == "__main__":
    asyncio.run(main())
