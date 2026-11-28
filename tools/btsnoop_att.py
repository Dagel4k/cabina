"""btsnoop parser con reensamblaje ATT: parsea el log HCI, concatena los valores de
notificaciones (cámara->host) y de escrituras (host->cámara) en dos streams, y rastrea
DUML en cada uno. Así recupera tramas fragmentadas por MTU chico. Uso: py btsnoop_att.py <zip|log>
"""

import struct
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


def parse_btsnoop(data):
    """Devuelve (notif_stream, write_stream) concatenando valores ATT por dirección."""
    if data[:8] != b"btsnoop\x00":
        return None
    notif, write = bytearray(), bytearray()
    off = 16  # 8 magic + 4 version + 4 datalink
    n = len(data)
    while off + 24 <= n:
        orig, incl, flags, drops = struct.unpack_from(">IIII", data, off)
        off += 16  # four 32-bit fields
        off += 8  # 64-bit timestamp
        pkt = data[off : off + incl]
        off += incl
        if incl < 1:
            continue
        htype = pkt[0]
        if htype != 0x02:  # solo ACL
            continue
        if len(pkt) < 9:
            continue
        acl_len = struct.unpack_from("<H", pkt, 3)[0]
        l2 = pkt[5 : 5 + acl_len]
        if len(l2) < 4:
            continue
        l2len, cid = struct.unpack_from("<HH", l2, 0)
        if cid != 0x0004:  # ATT
            continue
        att = l2[4 : 4 + l2len]
        if not att:
            continue
        op = att[0]
        # 0x1b notif, 0x1d indication (cámara->host) ; 0x52 write cmd, 0x12 write req (host->cámara)
        if op in (0x1B, 0x1D) and len(att) >= 3:
            notif += att[3:]
        elif op in (0x52, 0x12) and len(att) >= 3:
            write += att[3:]
    return notif, write


def scan(stream):
    out, i, n = [], 0, len(stream)
    while i < n:
        j = stream.find(0x55, i)
        if j < 0 or j + 4 > n:
            break
        tot = stream[j + 1] | ((stream[j + 2] & 0x03) << 8)
        if 13 <= tot <= 1024 and j + tot <= n:
            fr = bytes(stream[j : j + tot])
            if c16(fr[:-2]) == int.from_bytes(fr[-2:], "little"):
                out.append(fr)
                i = j + tot
                continue
        i = j + 1
    return out


def desc(fr):
    snd, rcv, fl, cs, cid = fr[4], fr[5], fr[8], fr[9], fr[10]
    pl = fr[11:-2]
    kind = {0x40: "REQ", 0xC0: "RSP", 0x00: "NTF"}.get(fl, f"{fl:02x}")
    ex = ""
    if cs == 0x02 and cid == 0x81 and len(pl) >= 15:
        ex = f"  [res={RES.get(pl[13], hex(pl[13]))} fps=0x{pl[14]:02x}]"
    return f"{NAME.get(snd, snd):>7}->{NAME.get(rcv, rcv):<7} {kind} set=0x{cs:02x} id=0x{cid:02x} pl={pl.hex()}{ex}"


def main():
    path = sys.argv[1]
    blobs = []
    if path.lower().endswith(".zip"):
        with zipfile.ZipFile(path) as z:
            for nm in z.namelist():
                if "btsnoop" in nm.lower():
                    blobs.append((nm, z.read(nm)))
    else:
        blobs.append((path, open(path, "rb").read()))

    for nm, data in blobs:
        r = parse_btsnoop(data)
        if not r:
            print(f"# {nm}: no es btsnoop")
            continue
        notif, write = r
        print(f"# {nm}: notif_stream={len(notif)}B  write_stream={len(write)}B")
        for label, st in (
            ("HOST->CÁMARA (escrituras)", write),
            ("CÁMARA->HOST (notif)", notif),
        ):
            frames = scan(st)
            print(f"\n===== {label}: {len(frames)} tramas DUML =====")
            for f in frames:
                mark = (
                    "   <<<=== VIDEO FORMAT"
                    if (f[9] == 0x02 and f[10] in (0x18, 0x19))
                    else ""
                )
                print("  ", desc(f), mark)


if __name__ == "__main__":
    main()
