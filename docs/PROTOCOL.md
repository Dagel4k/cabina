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
| **13** | **preview_format** | **live-view** resolution code — NOT the recording resolution (see note) |
| **14** | **video_fps** | `0x01`=24, `0x03`=30, `0x06`=60 |
| 15 | video_fov | always 0 so far |

Preview codes (byte 13): `0x0a`=1080 vertical, `0x10`=1080 horizontal, `0x42`=3K vertical,
`0x6c`=4K horizontal. Orientation is **physical** (rotate the gimbal), not a menu toggle.

**Correction (verified 2026-11-28 by diffing real menu changes):** byte 13 is the **live-view/preview**
resolution and does **not** change when you switch the recording resolution on the camera (stayed
`0x10` through a 1080↔4K change). **fps (byte 14) is reliable** and *does* track the menu (`0x03`→`0x01`
when switching 30→24 fps). The **recording resolution is not reliably exposed** in this `0x02/0x81`
push over BLE — the one byte that seemed to track it (offset 24) turned out to oscillate `0x21/0x22/0x23`
on its own (an AE/metering field), uncorrelated with commands. Use **fps (byte 14)** as the only
trustworthy video-mode indicator over BLE.

## 5. Writing — auth solved; resolution lives on Wi-Fi

- Replicating DJI Mimo's exact `SetPairingPIN` (identifier + PIN + trailing `01 01`) makes the
  camera answer `PairingStatus = 0x0001` (**authorized**), vs `0x0002` with a wrong/partial pairing.
  See `exploration/pair_replicate.py`. The pairing identifier/PIN are per-device/per-session values;
  the scripts ship with placeholders (`ADDR`, `IDENT`, `PIN`) — fill in your own camera's.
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

## 6. Wi-Fi control channel (confirmed)

- The PC can join the camera's own Wi-Fi AP directly (SSID `OsmoPocket4-xxxx`, **WPA2-Personal**,
  camera at **192.168.2.1**). The AP is **ephemeral** — it powers down unless a controller is present;
  keeping an **open BLE session alive holds it up** (same as Mimo does). See `exploration/wifi_join.py`.
- Open ports on the camera: **21** (FTP, needs credentials), **80** (not plain HTTP — closes on GET),
  **7001** (**DUML over TCP**). Port 7001 pushes `cmd_set 0x21` (the topic transport) and ignored our
  `0x02/0x18` frames.

## 7. DUML command table (320 commands)

- Extracted straight from `libdjisdk_jni.so` symbols: the template
  `dji::core::dji_cmd_base_req<attr, cmd_set, cmd_id, ReqType, RspType>` encodes the ids in its name.
  Full list in **`docs/DUML_COMMANDS.md`**; extractor `exploration/elf_cmds.py`.
- **`set_camera_video_format = cmd_set 0x02, cmd_id 0x18`** (`dji_cmd_base_req<1,2,24,...>`), confirmed.
  The `0x18` we tried from day one was always the right command.

## 8. `0x18` is inert *over BLE* — but it IS the right command (see §9)

> Update: §9 (decompiled from the SDK) supersedes the "dead command" framing below. `0x18` is the
> correct setter; it just doesn't **apply** over the BLE endpoint we reached. Keep reading.

Two things are now settled, one empirically on the device and one from the SDK binary.

**`0x02/0x18` is inert on this firmware.** With the camera in 1080p (so a change *would* be
visible), we swept `cmd_id 0x18 → DM36X(0x08)` across resolution values `0x00..0x3f` using the
correct 8-byte body. **Every single value answered `00` (accepted) and nothing ever changed** —
no `0xe0` boundary, no movement of `video_format` (byte 13 of `0x02/0x81`). A command that acks
every value identically and applies none is a transport-level ack, not a setter. The legacy
`set_camera_video_format` (`0x18`) is acknowledged but **not routed to the video pipeline** on the
Pocket 4. See `exploration/sweep.py`, `exploration/test8.py`, `exploration/probe_read.py`.
(`0x18` is also not a getter: a GET returns a 1-byte status, never the struct.)

**Re-confirmed with the reliable fps detector (`exploration/retest.py`).** The first sweep watched
byte 13, which we now know is the *preview* code (doesn't move). Re-run watching **byte 14 (fps)** —
which demonstrably changes when you switch fps in the menu — across ~80 `0x18` variants (res and fps
as `u32`): **byte 14 never moved**. So `0x18` really is inert, not merely watched on the wrong byte.
This also means **video control is not on the BLE DUMLv1 path at all** — it lives in the modern
`DjiValue` path (`0x02/0xde`), most likely over the Wi-Fi TCP channel (`7001`).

**The real wire format, decompiled from `libdjibase.so`:**

- `dji::sdk::VideoResolutionFrameRate` serializes to **exactly 8 bytes** — `Serialization()` writes
  `*(u32*)buf = this+0x8` (resolution) and `*(u32*)(buf+4) = this+0xc` (frameRate), returns 8. So a
  single mode on the wire is **`[u32 resolution LE][u32 frameRate LE]`**.
- The resolution and frameRate are **plain integers, with no string/name table**. `to_json` emits
  them via rapidjson `::Int` as `{"resolution": <int>, "frameRate": <int>}` — the enum value *is* the
  number. (So the 1-byte status codes in §4 — `0x0a/0x10/0x42/0x6c` — are a **different, compact
  status encoding**, not these enum integers. The enum integers are still unknown and must be read
  from the device, see below.)
- The camera advertises its supported modes as a vector:
  `VideoResolutionFrameRateRangeMsg::Deserialization` → `VectorFromByte<VideoResolutionFrameRate>`
  reads **`[u32 count][ (u32 resolution, u32 frameRate) × count ]`**. Reading this from the camera
  (key `KeyVideoResolutionFrameRateRangeTopicPush`) gives the **real enum integers** for every
  exposed mode — ground truth, and the direct answer to "is a 4K-vertical / open-gate value capped
  out of the list?". Decompiles in `exploration/ghidra_json.java` / `ghidra_enum.java`.

**The modern setter is `DjiMsgCameraExtendCmdSetCtrl` (`cmd_set 0x02, cmd_id 0xde`)** — a
`DjiValue`-serialized struct, not Google protobuf (the `DjiMsg*` symbols are C++ structs; no
`.proto` descriptors are embedded). Capabilities come from `DjiMsgCameraCapabilityInfoGet`
(`0x02/0xe0`), which rejects an empty body (`0xe0`) and needs a proper request struct.

## 9. The real set command, decompiled from the SDK (the correct picture)

Decompiling `dji::sdk::CameraVideoModule::SetVideoResolutionFrameRate` and the key handler
`VideoResolutionFrameRateSet` in `libdjisdk_jni.so` settles exactly how the official SDK sets a
video mode. Scripts: `exploration/ghidra_setres.java`, `exploration/ghidra_maps.java`.

- **The command is `0x02/0x18`** — the SDK builds a
  `dji_cmd_base_req<attr=1, cmd_set=2, cmd_id=24, set_camera_video_format_req, ...>`. So `0x18` was
  the right command all along; our earlier payloads and (crucially) transport were wrong.
- **Payload layout (not `[u32][u32]`!):** a compact byte struct. The key-API path writes
  `[0] = ResolutionSDKTypeToProtocolType(res)`, `[1] = FrameRateSDKTypeToProtocolType(fps)` (a log
  line in the binary literally prints `set resolution = <byte0>, rate = <byte1>`). The
  `CameraVideoModule` path appends **3 more bytes copied from the module's current state**
  (`this+0xb0`): a byte and two bit-packed bytes — coupled fields (fov / ratio / encode). So the
  request body is **`[res_code, fps_code, s2, s3, s4]`** where `s2..s4` are the *current* values.
- **framerate code = identity.** `FrameRateSDKTypeToProtocolType` returns the value unchanged
  (except `0xFFFF`→0). So the wire fps = the SDK fps enum = the status `byte 14` code:
  **`0x01`=24, `0x03`=30, `0x06`=60.**
- **resolution code = `DJI_CAMERA_VIDEO_RESOLUTION`** (the public DUML enum). It passes through a
  small SDK→protocol remap (`resolution_sdk_protocol_map`, "return input if not found"); the protocol
  codes are the ones the camera already reports — **`0x10`=1080h, `0x6c`=4Kh, `0x42`=3Kv, `0x0a`=1080v.**
- **Why BLE didn't apply it:** the SDK sends via `BaseAbstraction::SendSetPack`, i.e. over the main
  abstraction link (USB BULK or the Wi-Fi session), **not** the BLE `fff5`/DM36X endpoint we used —
  that endpoint only acks (`00`). So the remaining unknown is the **transport that routes `0x18` to
  the pipeline**, not the command or the payload.

**Concrete next experiment:** send `0x02/0x18` with body `[res_code, fps_code, s2, s3, s4]` (take
`s2..s4` from the current state push, override `res_code`/`fps_code`) over **(a) the USB-C BULK DUML
interface** (class ff / subclass 43 — the transport the desktop SDK/Assistant uses) and/or **(b) the
Wi-Fi `7001` session** once its register/subscribe handshake is understood. Success indicator = `fps`
(`byte 14`) or a real on-screen change — not `byte 13` (preview) or `byte 24` (noise).

## 10. PC control CONFIRMED over USB — recipe, code map, and the cap verdict

Working end-to-end on real hardware (2026-11-28). Tool: `exploration/usb_duml.py`.

**Transport / recipe:**
- USB-C, **interface 4** (the 5 vendor BULK interfaces 3–7 need WinUSB via Zadig; iface 4 is the live
  DUML channel; iface 3 is inert).
- **Host address over USB = `0x2a`** (the camera pushes to `0x2a`; sending from `0x02` gets no reply).
- Command **`0x02/0x18`**, payload **5 bytes `[res_code, fps_code, s2, s3, s4]`** (here `s2=s3=s4=0`).
- Response: **`0x00`** = combo supported → **applied** (verified on-screen); **`0xee`** = combo not
  supported in the current context; a 2-byte payload gets `0xee` (wrong length).

**Code map (confirmed on-screen):**

| field | code | meaning |
|-------|------|---------|
| fps | `0x01` / `0x03` / `0x06` | 24 / 30 / 60 fps (identity with the SDK enum) |
| res (horizontal) | `0x10` | **4K** (3840×2160) — confirmed |
| res (horizontal) | `0x0a` | 1080p (to confirm; the only other accepted horizontal code) |
| res (vertical) | `0x6c` | **3K vertical** (1728×3072) — confirmed |
| res (vertical) | `0x42` | other vertical mode (to confirm) |

The set `res_code`s are **not** the `0x02/0x81` byte-13 preview codes — they are the
`DJI_CAMERA_VIDEO_RESOLUTION` protocol enum, and they differ per orientation.

**Resolution cap verdict (answers the project's primary question):** the camera **firmware itself
enforces the limits**, not just the app menu. The accepted (res,fps,state) set is validated by the
camera: unsupported combos return `0xee`, even sent directly over DUML bypassing the DJI app.
Concretely, in **vertical** orientation the 4K code (`0x10`) is rejected and the max that validates is
3K (`0x6c`); varying the state byte `s2` away from its expected value (0) is rejected for every value.
So **there is no "software gate" to flip** the way the Sony hack removed an app-side check: forcing
4K-vertical or a 3:2 "open-gate" mode would require modifying signed camera firmware (out of scope /
bricking risk). What *is* fully unlocked is **PC control of every supported mode** (and, next, other
settings), which is the shippable result.

## Open questions

- **Read the supported-modes vector from the camera** (via the range topic push or a crafted
  `0x02/0xe0` capability request) → the real `resolution`/`frameRate` enum integers, and whether a
  4K-vertical/open-gate combo exists but is withheld.
- Field layout of `DjiMsgCameraExtendCmdSetCtrl_req` (`0x02/0xde`) — how a video-format set is wrapped.
- How the app subscribes to a key/topic push over the `7001` TCP channel (or BLE).
- Full fps enum integers; FTP credentials.
