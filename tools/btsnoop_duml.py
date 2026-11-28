"""Extrae y decodifica tramas DUML de CUALQUIER archivo (btsnoop_hci.log, un .zip
de bugreport, o un volcado binario). No parsea btsnoop/HCI/ATT: rastrea todo el
binario buscando tramas DUML (0x55 + longitud + CRC16 válida), que van incrustadas
verbatim en los payloads ATT. Uso:  py btsnoop_duml.py <archivo>
"""

import sys
import zipfile

RES = {0x0A: "1080v", 0x10: "1080h", 0x42: "3Kv", 0x6C: "4Kh"}
NAME = {
    0: "INVALID",
    1: "CAMERA",
    2: "APP",
    3: "FC",
    4: "GIMBAL",
    5: "CENTER",
    6: "RC",
    7: "WIFI",
    8: "DM36X",
}


def _rfl(x, n):
    r = 0
    for i in range(n):
        if x & (1 << i):
            r |= 1 << (n - 1 - i)
    return r


def c16(d):
    poly, reg, mask = 0x1021, 0x496C, 0xFFFF
    for b in d:
        b = _rfl(b, 8)
        reg ^= (b << 8) & mask
        for _ in range(8):
            reg = ((reg << 1) ^ poly) & mask if reg & 0x8000 else (reg << 1) & mask
    return _rfl(reg, 16) & mask


def scan(data):
    frames, i, n = [], 0, len(data)
    while i < n:
        j = data.find(0x55, i)
        if j < 0 or j + 4 > n:
            break
        tot = data[j + 1] | ((data[j + 2] & 0x03) << 8)
        if 13 <= tot <= 1024 and j + tot <= n:
            fr = data[j : j + tot]
            if c16(fr[:-2]) == int.from_bytes(fr[-2:], "little"):
                frames.append(fr)
                i = j + tot
                continue
        i = j + 1
    return frames


def describe(fr):
    snd, rcv = fr[4], fr[5]
    mid = int.from_bytes(fr[6:8], "big")
    flags, cs, cid = fr[8], fr[9], fr[10]
    pl = fr[11:-2]
    txt = "".join(chr(b) if 32 <= b < 127 else "." for b in pl)
    kind = {0x40: "REQ", 0xC0: "RESP", 0x00: "NTF"}.get(flags, f"{flags:02x}")
    extra = ""
    if cs == 0x02 and cid == 0x81 and len(pl) >= 15:
        extra = f"  [video_format=0x{pl[13]:02x}({RES.get(pl[13], '?')}) fps=0x{pl[14]:02x}]"
    return (
        f"{NAME.get(snd, snd):>7}->{NAME.get(rcv, rcv):<7} {kind:3} "
        f"set=0x{cs:02x} id=0x{cid:02x} pl={pl.hex()}{extra}"
    )


def main():
    if len(sys.argv) < 2:
        print("uso: py btsnoop_duml.py <archivo o .zip>")
        return
    path = sys.argv[1]
    blobs = []
    if path.lower().endswith(".zip"):
        with zipfile.ZipFile(path) as z:
            for nm in z.namelist():
                try:
                    blobs.append((nm, z.read(nm)))
                except Exception:
                    pass
    else:
        with open(path, "rb") as f:
            blobs.append((path, f.read()))

    allframes = []
    for nm, data in blobs:
        fr = scan(data)
        if fr:
            print(f"# {nm}: {len(fr)} tramas DUML")
            allframes += fr
    print(f"\n=== Total: {len(allframes)} tramas DUML ===")

    # Lo más importante: el comando de resolución 0x02/0x18 y 0x19
    print("\n########## COMANDOS Video Format (0x02 id=0x18 SET / 0x19 GET) ##########")
    hits = [f for f in allframes if f[9] == 0x02 and f[10] in (0x18, 0x19)]
    for f in hits:
        print("  ", describe(f))
    if not hits:
        print("  (ninguno — ¿cambiaste la resolución en Mimo durante la captura?)")

    # Secuencia de emparejamiento/control (cmd set 0x07)
    print("\n########## Handshake / pairing (set 0x07) ##########")
    for f in [x for x in allframes if x[9] == 0x07][:30]:
        print("  ", describe(f))

    # Resumen de tipos
    print("\n########## Tipos vistos (set/id/kind) ##########")
    from collections import Counter

    c = Counter((f[9], f[10], f[8]) for f in allframes)
    for (cs, cid, fl), k in sorted(c.items(), key=lambda x: -x[1]):
        kind = {0x40: "REQ", 0xC0: "RESP", 0x00: "NTF"}.get(fl, f"{fl:02x}")
        print(f"  {k:4}x  set=0x{cs:02x} id=0x{cid:02x} {kind}")


if __name__ == "__main__":
    main()
