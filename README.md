# osmo-control

Control and reverse-engineering toolkit for the **DJI Osmo Pocket 4** over Bluetooth LE,
speaking DJI's internal **DUML** protocol directly — no DJI Mimo app, no account, no SDK.

> Status: **early / experimental.** Read access works end-to-end (live telemetry,
> full camera state). Write control (changing settings from the PC) is in progress.
> This is a personal research project on hardware I own. See [Disclaimer](#disclaimer).

## What works today

- **Connects over BLE without pairing in the DJI app** (service `fff0`, same scheme as the Pocket 3).
- **Decodes live telemetry**: gimbal attitude, camera state, device info, battery, etc.
- **Reads full camera state** (`Camera Shot Params`, cmd `0x02/0x81`) and decodes resolution, fps, ISO, aspect ratio and more.
- **Reverse-engineered the resolution map** of the Pocket 4 (below).
- **Joins the camera's own Wi-Fi from the PC** and finds its DUML-over-TCP control port (7001).
- **Extracted the full DUML command table (320 commands)** from the SDK — see [docs/DUML_COMMANDS.md](docs/DUML_COMMANDS.md).
- **Confirmed the resolution command**: `cmd_set 0x02, cmd_id 0x18` (`set_camera_video_format`).

## Resolution map (confirmed on real hardware)

The camera reports its mode in the `video_format` byte (offset 13) of the `0x02/0x81` frame:

| code | mode |
|------|------|
| `0x0a` | 1080p vertical (1080×1920) |
| `0x10` | 1080p horizontal (1920×1080) |
| `0x42` | 3K vertical (1728×3072) |
| `0x6c` | 4K horizontal (3840×2160) |

fps byte (offset 14): `0x03` = 30 fps, `0x06` = 60 fps (others being decoded).

Notice there is **no 4K-vertical and no 3:2 "open-gate" code** exposed — the vertical mode caps
at 3K while horizontal does 4K. One goal of this project is to test whether that cap is a
software gate (an unused enum value) rather than a hardware limit.

## Quickstart

```bash
pip install -r requirements.txt
python tools/scan.py        # find your Osmo Pocket 4 over BLE
python tools/listen.py      # connect, handshake, print decoded live telemetry
```

## Layout

- `osmo/duml.py` — the protocol: CRC, frame build/parse, address + resolution tables.
- `tools/` — runnable tools (scan, listen, capture, log parser).
- `exploration/` — the raw step-by-step scripts used during reverse engineering (kept for reference; some have a hard-coded device address).
- `docs/PROTOCOL.md` — everything reverse-engineered: frame format, CRC params, pairing handshake, Wi-Fi channel, command IDs, open questions.
- `docs/DUML_COMMANDS.md` — the 320-command DUML table extracted from the SDK.

## Roadmap

- [x] Connect + authenticate over BLE (replicate Mimo pairing → `PairingStatus 0x0001`).
- [x] Read full camera state and decode the resolution map.
- [x] Join the camera's Wi-Fi from the PC; find the DUML-over-TCP control port (7001).
- [x] Extract the DUML command table and confirm `set_camera_video_format` = `0x02/0x18`.
- [x] Prove the legacy `0x18` is **inert** (acks every value, applies none — 64-value sweep) and
      decompile the **real 8-byte wire format** `[u32 resolution][u32 frameRate]` from the SDK.
- [ ] Read the camera's **supported-modes vector** (`[u32 count][(res,fps)×count]`) to get the real
      enum integers and answer the open-gate/4K-vertical cap question.
- [ ] Reverse `DjiMsgCameraExtendCmdSetCtrl` (`0x02/0xde`) — the modern `DjiValue` setter — and apply a mode.
- [ ] Gimbal control over BLE.
- [ ] Test out-of-menu modes (the "open-gate" question).

## Credits

Built on documentation from
[yigitkonur/lib-osmo-ble](https://github.com/yigitkonur/lib-osmo-ble) (Pocket 3 BLE/DUML) and
[o-gs/dji-firmware-tools](https://github.com/o-gs/dji-firmware-tools) (DUML dissectors).
No code or firmware from DJI is included.

## Disclaimer

For interoperability and research on a device I own. Not affiliated with DJI. Modifying how
your camera behaves may void its warranty and could, in principle, destabilize it — use at your
own risk. No DJI firmware, keys, or copyrighted material are distributed here.

## License

MIT — see [LICENSE](LICENSE).
