# DJI Osmo Pocket 4 — DUML over BLE (reverse-engineering notes)

All of this was observed on a real Osmo Pocket 4 (device name `OsmoPocket4-xxxx`,
internal model **OP-041**, device info string begins `hg214`).

## 1. Transport

- BLE service `fff0` with three characteristics:
  - `fff5` — write-without-response → **send DUML here**
  - `fff4` — notify → **responses/telemetry arrive here**
  - `fff3` — accepts writes but ignores DUML; don't use.
- The camera is connectable **without bonding/pairing in the OS**.

## 2. Frame format

```
0x55 | len_lo | (ver<<2 | len_hi) | crc8 | sender | receiver | seq(BE,2) | flags | cmd_set | cmd_id | payload | crc16(LE,2)
```

- `len` = 13 + payload length (includes the 2 CRC16 bytes). 10-bit field across bytes 1–2; `ver`=1.
- `crc8`  over bytes [0..3): poly `0x31`, init `0xEE`, reflect in/out. (verified against lib-osmo-ble's example packet)
- `crc16` over bytes [0..len-2): poly `0x1021`, init `0x496C`, reflect in/out.
- `flags`: `0x40` request, `0xC0` response, `0x00` notify/telemetry.
- Addresses: APP `0x02`, CAMERA `0x01`, GIMBAL `0x04`, WIFI/control `0x07`.

## 3. Handshake that makes the camera talk

1. Connect, subscribe to `fff4` and `fff5`.
2. Write `[0x01, 0x00]` to `fff4` (trigger), wait ~400 ms.
3. Send `SetPairingPIN` on `fff5`: sender `0x02`, receiver `0x07`, `cmd_set=0x07 cmd_id=0x45`,
   payload = `PackString(identifier) + PackString(PIN)` where `PackString(s) = len(s) + s`.
   (identifier `001749319286102`, PIN `5160` from lib-osmo-ble work.)
4. Camera replies `PairingStatus` (`0x07/0x45`), payload `0x0002` = "pairing required" /
   not fully authorized, and begins streaming telemetry on `fff4`.

Telemetry seen: `0x02/0x81` camera shot params, `0x02/0x87` live metering, `0x04/*` gimbal,
`0x00/0x81` device info, `0x00/0x74` device version, `0x00/0xf1` general status, `0x0d/0x02` center board.

## 3b. Real DJI Mimo pairing (from an Android HCI snoop capture)

Captured from DJI Mimo pairing with the camera:

```
APP->WIFI  REQ  0x07/0x45  pl = 0f <ident:15B> 04 <pin:4B> 0101
WIFI->APP  RESP 0x07/0x45  pl = 0001            # 0x0001 = already paired / authorized
```

Differences vs our first attempt:
- Mimo's `SetPairingPIN` payload ends with a trailing **`01 01`** (we omitted it).
- Mimo got `PairingStatus = 0x0001` (authorized); our attempt got `0x0002` (pairing required) —
  likely because Mimo had completed a real first-time pairing and used its own registered
  identifier/PIN.

Follow-up commands Mimo sends after pairing (set `0x07`): `0xba` (setup; interestingly also
answered `0xe0` even for Mimo), `0x39`→`0000` ok, `0x07`, `0x0e`, `0x0c`→`00 <camera BLE MAC>`.

**Capture caveat:** the HCI snoop ring buffer is flooded by high-rate gimbal telemetry
(`0x04/0x27`), so a bugreport pulled minutes after the setting changes no longer contained the
`0x18` resolution commands. To catch `0x18`: change the setting and pull the bugreport within a
few seconds, and/or improve `tools/btsnoop_duml.py` to parse HCI→L2CAP→ATT and reassemble
fragmented (>MTU) frames before scanning.

## 4. Camera Shot Params (`0x02/0x81`, "push state")

91-byte payload. Offsets (from dji-firmware-tools `dji-dumlv1-camera.lua`), cross-checked here:

| off | field | notes |
|-----|-------|-------|
| 5 | iso | ISO enum |
| 9 | image_size | |
| 10 | image_ratio | 0x00=4:3, 0x01=16:9, **0x02=3:2** |
| 12 | image_format | |
| **13** | **video_format** | resolution+orientation code (see table) |
| **14** | **video_fps** | 0x03=30, 0x06=60 |
| 15 | video_fov | always 0 so far |

Resolution codes (confirmed): `0x0a`=1080 vertical, `0x10`=1080 horizontal,
`0x42`=3K vertical, `0x6c`=4K horizontal. Orientation is **physical** (rotate the gimbal), not a menu toggle.

## 5. Writing (the open question)

- Write command is `cmd_set=0x02 cmd_id=0x18` **"Video Format Set"** (`0x19` = Get). The public
  dissector names it but has no payload layout.
- It must be addressed to the **WIFI/control module `0x07`** (the CAMERA `0x01` ignores it).
- Every payload tried so far is rejected with response code **`0xe0`** — including recognized
  resolution values. A 14-variant sweep produced no `0x00` (success), so the blocker is a
  **precondition, not the payload format**. Leading hypotheses:
  1. The session is not fully paired/authorized (`PairingStatus 0x0002`); writes need completed auth.
  2. The camera locks the format while a controller is connected (it reverts to 4K on connect).
- Next: capture DJI Mimo (Android Bluetooth HCI snoop) to see the exact auth sequence and the
  working `0x18` payload. The `tools/btsnoop_duml.py` scanner extracts DUML frames from any
  bugreport/snoop file by CRC (no HCI/ATT parsing needed).

## Open questions

- Full fps code table (24/25/48/50 codes).
- Exact `0x18` payload + the auth step that clears `0xe0`.
- Whether an out-of-menu `video_format` (e.g. a 4K-vertical code) is accepted → the "cap" test.
