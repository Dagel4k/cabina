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

## 5. Writing — auth solved; resolution lives on Wi-Fi

- Replicating DJI Mimo's exact `SetPairingPIN` (identifier + PIN + trailing `01 01`) makes the
  camera answer `PairingStatus = 0x0001` (**authorized**), vs `0x0002` with a wrong/partial pairing.
  See `exploration/pair_replicate.py`. The pairing PIN is a per-session token (seen `1987`, `4618`).
- **But `cmd_set=0x02 cmd_id=0x18` ("Video Format Set") still returns `0xe0` even when authorized**,
  for every payload tried (14-variant sweep). So `0xe0` was never an auth problem.
- Two tight HCI captures (change resolution in Mimo, then force-close it) show **no resolution
  command of any kind over BLE** — only pairing, setup (`0x02/0x8e → DM36X` payload `00011c00`,
  likely "start live view") and gimbal telemetry.
- **Conclusion: camera settings (resolution, recording, live view) travel over the camera's Wi-Fi
  control channel (`_oculusal_sp`, first seen during the USB/RNDIS recon), not BLE.** BLE carries
  pairing, gimbal and state only. This is why the BLE `0x18` always answered `0xe0`.
- Next: capture Mimo↔camera Wi-Fi with PCAPdroid (see `docs/CAPTURE_WIFI.md`) to read the real
  resolution command, then replicate it over the Wi-Fi channel.

Tooling: `tools/btsnoop_att.py` parses a bugreport/btsnoop properly (HCI→L2CAP→ATT reassembly) and
decodes all DUML; `tools/btsnoop_duml.py` is the simpler contiguous-CRC scanner (also works on a raw `.pcap`).

## Open questions

- Full fps code table (24/25/48/50 codes).
- Exact `0x18` payload + the auth step that clears `0xe0`.
- Whether an out-of-menu `video_format` (e.g. a 4K-vertical code) is accepted → the "cap" test.
