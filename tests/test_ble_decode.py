"""Tests del decodificador BLE con payloads 0x02/0x81 REALES capturados de la
Osmo Pocket 4 (2026-11-28, exploration/decode_state.py)."""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from osmo.ble_decode import parse_shot_params, _shutter_label

# Capturas reales (hex del payload 0x02/0x81):
BASELINE = bytes.fromhex(
    "00003c800000100000000702016c06000000020101000006380000000000003f0000000000"
    "00c8003c8000800c0000100000000000000000000100030300000000000000001100000000"
    "0000000000000000000000000000000000000000020000000000000000"
)
ISO800_MANUAL = bytes.fromhex(
    "30023c800006160000000702016c06000000020104000006380000000000003f0000000000"
    "00c8003c8000200300000a0000000000000000000100030300000000000000001100000000"
    "0000000000000000000000000000000000000000020000000000000000"
)
WB6000 = bytes.fromhex(
    "0000f4810000130000000702016c060000000201010000063c0000000000003f0000000000"
    "00c8003c8000800c0000130000000000000000000100030300000000000000001100000000"
    "0000000000000000000000000000000000000000020000000000000000"
)


def test_baseline_auto():
    d = parse_shot_params(BASELINE)
    assert d["exposure_mode"] == "auto"
    assert d["iso"] == "auto"
    assert d["shutter"] == "1/60"
    assert d["ev"] == 0.0
    assert d["white_balance"] == 5600
    assert d["fps"] == 60
    assert "3K vertical" in d["resolution"]  # byte13=0x6c = 3K vertical (confirmado)


def test_iso_manual():
    d = parse_shot_params(ISO800_MANUAL)
    assert d["iso"] == 800
    assert d["exposure_mode"] == "manual"
    assert d["fps"] == 60


def test_wb_shutter_ev():
    d = parse_shot_params(WB6000)
    assert d["white_balance"] == 6000
    assert d["shutter"] == "1/500"
    assert d["ev"] == 1.0
    assert d["iso"] == "auto"


def test_short_payload_is_empty():
    assert parse_shot_params(b"\x00\x00") == {}
    assert parse_shot_params(None) == {}


def test_shutter_compute_fallback():
    # 0x8000|n => 1/n aunque no esté en la tabla
    assert _shutter_label(0x8000 | 333) == "1/333"
    assert _shutter_label(0x81F4) == "1/500"  # tabla
