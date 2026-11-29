"""
DUML sobre el canal USB-C BULK de la Osmo Pocket 4.

Hipotesis (RE del SDK, ver docs/PROTOCOL.md s9): el setter real de video es
0x02/0x18 con payload [res_code, fps_code, s2, s3, s4], y el SDK lo manda por el
enlace principal (USB BULK / Wi-Fi), NO por BLE. Este script prueba el transporte
USB: las interfaces BULK propias de DJI (clase 0xff / subclase 0x43).

Requisitos Windows: la interfaz BULK a usar debe tener driver WinUSB (Zadig) para
que libusb pueda reclamarla. Si falla con "Entity not found"/"Access denied",
asignar WinUSB a esa interfaz y reintentar.

Uso:
  python tools/usb_duml.py enum                 # mapa de interfaces/endpoints
  python tools/usb_duml.py probe                # busca el canal que habla DUML
  python tools/usb_duml.py setvideo 10 03       # 4K horizontal @30 (res_code fps_code)
  python tools/usb_duml.py setvideo 10 03 --rcv 0x01 --iface 3

Codigos (de docs/PROTOCOL.md): res 0x10=4K-h 0x0a=1080-h 0x6c=3K-v 0x42=1080-v ;
fps 0x01=24 0x03=30 0x06=60.
"""

import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from osmo import duml  # noqa: E402

VID, PID = 0x2CA3, 0x0020  # DJI Osmo Pocket 4 (OP-041)


def _backend():
    try:
        import libusb_package

        return libusb_package.get_libusb1_backend()
    except Exception:
        return None


def find_dev():
    import usb.core

    dev = usb.core.find(idVendor=VID, idProduct=PID, backend=_backend())
    return dev


def enumerate_dev():
    import usb.util

    dev = find_dev()
    if dev is None:
        print(
            f"Dispositivo {VID:04x}:{PID:04x} NO encontrado. (camara prendida y por USB-C?)"
        )
        return
    print(f"Encontrado {VID:04x}:{PID:04x}")
    for cfg in dev:
        print(f"Config {cfg.bConfigurationValue}  (#ifaces={cfg.bNumInterfaces})")
        for intf in cfg:
            cls, sub, proto = (
                intf.bInterfaceClass,
                intf.bInterfaceSubClass,
                intf.bInterfaceProtocol,
            )
            eps = []
            for ep in intf:
                d = (
                    "IN"
                    if usb.util.endpoint_direction(ep.bEndpointAddress)
                    == usb.util.ENDPOINT_IN
                    else "OUT"
                )
                t = usb.util.endpoint_type(ep.bmAttributes)
                tn = {0: "ctrl", 1: "iso", 2: "BULK", 3: "intr"}.get(t, str(t))
                eps.append(
                    f"0x{ep.bEndpointAddress:02x}/{d}/{tn}/mps{ep.wMaxPacketSize}"
                )
            star = "  <-- vendor/DUML?" if cls == 0xFF else ""
            print(
                f"  iface {intf.bInterfaceNumber} alt {intf.bAlternateSetting}: "
                f"class 0x{cls:02x} sub 0x{sub:02x} proto 0x{proto:02x}  eps=[{', '.join(eps)}]{star}"
            )


def open_iface(dev, iface_num=None):
    """Reclama una interfaz vendor-bulk; devuelve (intf, ep_out, ep_in)."""
    import usb.util

    cfg = dev.get_active_configuration()
    candidates = []
    for intf in cfg:
        if iface_num is not None and intf.bInterfaceNumber != iface_num:
            continue
        if intf.bInterfaceClass != 0xFF and iface_num is None:
            continue
        ep_out = ep_in = None
        for ep in intf:
            if usb.util.endpoint_type(ep.bmAttributes) != usb.util.ENDPOINT_TYPE_BULK:
                continue
            if (
                usb.util.endpoint_direction(ep.bEndpointAddress)
                == usb.util.ENDPOINT_OUT
            ):
                ep_out = ep
            else:
                ep_in = ep
        if ep_out is not None and ep_in is not None:
            candidates.append((intf, ep_out, ep_in))
    return candidates


def _claim(dev, intf):
    import usb.util

    n = intf.bInterfaceNumber
    try:
        if dev.is_kernel_driver_active(n):
            dev.detach_kernel_driver(n)
    except Exception:
        pass
    usb.util.claim_interface(dev, n)


def xfer(dev, ep_out, ep_in, frame, timeout=800, read_len=4096):
    ep_out.write(frame, timeout=timeout)
    buf = bytearray()
    deadline = time.time() + timeout / 1000.0 + 0.5
    while time.time() < deadline:
        try:
            data = ep_in.read(read_len, timeout=timeout)
            buf.extend(bytes(data))
        except Exception:
            break
    return bytes(buf)


def probe():
    import usb.util

    dev = find_dev()
    if dev is None:
        print("Dispositivo no encontrado (camara prendida y por USB-C?).")
        return
    try:
        dev.set_configuration()
    except Exception:
        pass
    cands = open_iface(dev)
    if not cands:
        print(
            "No hay interfaces vendor-bulk (clase 0xff con BULK IN+OUT). Corre 'enum'."
        )
        return
    # consulta benigna: device version 0x00/0x74 (APP->CAMERA) y get shot params 0x02/0x81
    probes = [
        ("devver 0x00/0x74 ->CAM", duml.build(0x02, 0x01, 0x00, 0x74, b"")),
        ("shot   0x02/0x81 ->CAM", duml.build(0x02, 0x01, 0x02, 0x81, b"")),
        ("devver 0x00/0x74 ->SoC", duml.build(0x02, 0x08, 0x00, 0x74, b"")),
    ]
    for intf, ep_out, ep_in in cands:
        print(
            f"\n== iface {intf.bInterfaceNumber} (out 0x{ep_out.bEndpointAddress:02x}, in 0x{ep_in.bEndpointAddress:02x}) =="
        )
        try:
            _claim(dev, intf)
        except Exception as e:
            print(
                f"   no se pudo reclamar: {e}  (asignar WinUSB con Zadig a esta iface)"
            )
            continue
        for label, fr in probes:
            try:
                resp = xfer(dev, ep_out, ep_in, fr)
            except Exception as e:
                print(f"   {label}: error {e}")
                continue
            frames = []
            b = bytearray(resp)
            for p in duml.scan_stream(b):
                frames.append(duml.describe(p))
            print(
                f"   {label}: {len(resp)}B raw={resp[:24].hex()}"
                + (
                    "  DUML=[" + " | ".join(frames) + "]"
                    if frames
                    else "  (sin DUML parseable)"
                )
            )
        try:
            usb.util.release_interface(dev, intf.bInterfaceNumber)
        except Exception:
            pass


def setvideo(res_code, fps_code, rcv, iface_num, state):
    import usb.util

    dev = find_dev()
    if dev is None:
        print("Dispositivo no encontrado (camara prendida y por USB-C?).")
        return
    try:
        dev.set_configuration()
    except Exception:
        pass
    cands = open_iface(dev, iface_num)
    if not cands:
        print("No encontre la interfaz pedida con BULK IN+OUT. Corre 'enum'/'probe'.")
        return
    intf, ep_out, ep_in = cands[0]
    _claim(dev, intf)
    payload = bytes([res_code, fps_code]) + state  # [res, fps, s2, s3, s4]
    # CONFIRMADO: canal = iface 4; host USB = 0x2a; payload de 5 bytes; cmd 0x02/0x18.
    # resp 0x00 = combo (res,fps) soportado y aplicado; 0xee = combo no soportado.
    frame = duml.build(0x2A, rcv, 0x02, 0x18, payload)
    print(
        f"-> iface {intf.bInterfaceNumber} rcv 0x{rcv:02x}  0x02/0x18 payload={payload.hex()}"
    )
    print(f"   frame={frame.hex()}")
    resp = xfer(dev, ep_out, ep_in, frame)
    b = bytearray(resp)
    outs = [duml.describe(p) for p in duml.scan_stream(b)]
    print(f"   resp {len(resp)}B raw={resp[:32].hex()}")
    for o in outs:
        print("   DUML:", o)
    usb.util.release_interface(dev, intf.bInterfaceNumber)


def send_cmd(cs, cid, payload, rcv=0x01, iface_num=4):
    """Envia un DUML arbitrario por el canal confirmado (iface 4, host 0x2a) y
    devuelve el payload de respuesta (hex) o None."""
    import usb.util

    dev = find_dev()
    if dev is None:
        print("Dispositivo no encontrado (camara prendida y por USB-C?).")
        return None
    try:
        dev.set_configuration()
    except Exception:
        pass
    cands = open_iface(dev, iface_num)
    if not cands:
        print("No encontre la interfaz. Corre 'enum'/'probe'.")
        return None
    intf, ep_out, ep_in = cands[0]
    _claim(dev, intf)
    frame = duml.build(0x2A, rcv, cs, cid, payload)
    resp = xfer(dev, ep_out, ep_in, frame)
    out = None
    for p in duml.scan_stream(bytearray(resp)):
        if p["cmd_set"] == cs and p["cmd_id"] == cid and (p["flags"] & 0x80):
            out = p["payload"].hex()
    usb.util.release_interface(dev, intf.bInterfaceNumber)
    print(
        f"-> {cs:#04x}/{cid:#04x} pl={payload.hex() or '()'} -> resp={out or '(sin resp / aplicado)'}"
    )
    return out


def record(on):
    # CONFIRMADO: 0x02/0x02 NO es toggle. [0x01]=iniciar, [0x00]=parar.
    send_cmd(0x02, 0x02, bytes([0x01 if on else 0x00]))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("enum")
    sub.add_parser("probe")
    sv = sub.add_parser("setvideo")
    sv.add_argument("res", help="res_code hex, p.ej. 6c")
    sv.add_argument("fps", help="fps_code hex, p.ej. 03")
    sv.add_argument("--rcv", default="0x01", help="receiver DUML (0x01 cam, 0x08 SoC)")
    sv.add_argument(
        "--iface", type=int, default=4, help="interfaz USB (4 = canal DUML confirmado)"
    )
    sv.add_argument(
        "--state", default="000000", help="bytes s2 s3 s4 (hex), del estado actual"
    )
    rc = sub.add_parser("record")  # [0x01]=iniciar, [0x00]=parar (NO toggle)
    rc.add_argument("state", choices=["on", "off"])
    sd = sub.add_parser("send")  # DUML arbitrario: send 02 2a 00
    sd.add_argument("cs")
    sd.add_argument("cid")
    sd.add_argument("payload", nargs="?", default="")
    sd.add_argument("--rcv", default="0x01")
    a = ap.parse_args()
    if a.cmd == "enum":
        enumerate_dev()
    elif a.cmd == "probe":
        probe()
    elif a.cmd == "setvideo":
        setvideo(
            int(a.res, 16),
            int(a.fps, 16),
            int(a.rcv, 16),
            a.iface,
            bytes.fromhex(a.state),
        )
    elif a.cmd == "record":
        record(a.state == "on")
    elif a.cmd == "send":
        send_cmd(
            int(a.cs, 16), int(a.cid, 16), bytes.fromhex(a.payload), int(a.rcv, 16)
        )


if __name__ == "__main__":
    main()
