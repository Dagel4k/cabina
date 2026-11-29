"""Núcleo del protocolo DUML: construcción, parseo, CRC y escaneo de stream."""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from osmo import duml


def test_build_parse_roundtrip():
    f = duml.build(0x2A, 0x01, 0x02, 0x18, bytes([0x6C, 0x06, 0, 0, 0]))
    assert f[0] == 0x55
    p = duml.parse(f)
    assert p is not None
    assert p["sender"] == 0x2A and p["receiver"] == 0x01
    assert p["cmd_set"] == 0x02 and p["cmd_id"] == 0x18
    assert p["payload"] == bytes([0x6C, 0x06, 0, 0, 0])


def test_header_crc8_is_byte3():
    f = duml.build(0x2A, 0x01, 0x02, 0x18, b"")
    assert duml.crc8(f[:3]) == f[3]


def test_frame_crc16_tail():
    f = duml.build(0x2A, 0x01, 0x00, 0x0E, b"")
    assert duml.crc16(f[:-2]) == int.from_bytes(f[-2:], "little")


def test_parse_rejects_corrupt_crc():
    f = bytearray(duml.build(0x2A, 0x01, 0x02, 0x18, b"\x01"))
    f[-1] ^= 0xFF  # corrompe el CRC16
    assert duml.parse(bytes(f)) is None


def test_parse_rejects_non_frame():
    assert duml.parse(b"\x00\x01\x02") is None
    assert duml.parse(b"") is None


def test_scan_stream_extracts_frames_amid_garbage():
    a = duml.build(0x02, 0x07, 0x02, 0x81, b"\x01\x02")
    b = duml.build(0x04, 0x02, 0x02, 0xDC, b"\x03")
    buf = bytearray(b"\x00\xff" + a + b"\x99" + b + b"\x11")
    frames = list(duml.scan_stream(buf))
    pairs = [(f["cmd_set"], f["cmd_id"]) for f in frames]
    assert (0x02, 0x81) in pairs
    assert (0x02, 0xDC) in pairs


def test_scan_stream_waits_for_incomplete_frame():
    a = duml.build(0x02, 0x07, 0x02, 0x81, b"\x01\x02\x03")
    partial = bytearray(a[:-3])  # frame cortado (falta cola)
    assert list(duml.scan_stream(partial)) == []  # no entrega frames a medias


def test_flags_default_is_request():
    p = duml.parse(duml.build(0x2A, 0x01, 0x02, 0x18, b""))
    assert p is not None
    assert p["flags"] == duml.REQ
