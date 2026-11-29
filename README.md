# Cabina

**Control your DJI Osmo Pocket 4 from a PC** — no DJI Mimo app, no phone, no account. Cabina is a local
web console that speaks DJI's internal **DUML** protocol directly: **USB-C** to *control* the camera and
**BLE** to *read its real state live*. Under it sits `osmo`, a small Python library + CLI for the same
protocol.

Website and step-by-step install guide: **[cabina.daniel-pereda.dev](https://cabina.daniel-pereda.dev)**
(English and Spanish).

**Download (Windows):** [Cabina-Setup.exe](https://github.com/Dagel4k/cabina/releases/latest/download/Cabina-Setup.exe)
— no Python needed. Windows may warn the first time because the installer isn't code-signed
(*More info → Run anyway*). Or run it from source on any OS (below).

**Help it grow:** it works on the Pocket 4 today; other Pocket models and Osmo cameras speak the
same protocol. See [CONTRIBUTING.md](CONTRIBUTING.md).

Built for a **fixed studio setup**: plug the camera into the computer and drive it precisely and
repeatably — the kind of control, and the live read-back, the phone app doesn't give you.

![Cabina — local control console with a live mirror of the camera state](docs/img/cabina.jpg)

> **Status:** control + **live state mirror** confirmed on real hardware (video modes, frame rates,
> exposure, gimbal, recording). Personal interoperability research on hardware I own. See
> [Disclaimer](#disclaimer).

## Why

The phone app is the only way DJI gives you to change most settings, and it shows you nothing on a
computer. osmo-control turns the camera into something you drive from the PC — and **Cabina shows
the camera's *actual* state live**, so when you change something it's reflected, read from the camera,
not guessed.

## Cabina (the console)

From source:

```bash
pip install -r requirements.txt
python -m cabina            # opens http://127.0.0.1:8765 in your browser
```

What it gives you:

- **Live mirror of the real state** — resolution, fps, ISO, shutter, EV, white balance and exposure
  mode, read over BLE and shown with a per-field indicator: ● live (read from the camera) vs
  ○ set-from-PC. Change something and it shows up, because it's read back, not assumed.
- **Complete, validated controls** — all four resolutions (4K-h, 1080-h, 3K-v, 1080-v) with their
  orientation, every frame rate (24/25/30/48/50/60), exposure (ISO / shutter / EV / WB / mode),
  working modes (video / photo / slow-mo / timelapse), photo and **start/stop recording**.
- **Gimbal pad** — yaw / roll / pitch, hold-to-move, with a dead-man stop.
- **Presets** — save the current look and re-apply it in one click.
- **Shot-list** — an ordered list of planned shots; each stores its settings + a note, applies in one
  click, and checks off as you record it. (Things the device itself doesn't do.)
- **Keyboard shortcuts** — `R` record, `S`/`Space` stop, `P` photo, `1`–`4` modes, arrows for the gimbal.

> **Keep the camera awake:** set **Auto Power Off → Never** in the camera's own menu (one time). The
> camera's idle timer isn't reset by software pings, so this is the clean fix for unattended/studio use.

## Library + CLI (no UI)

```bash
# One-time on Windows: bind WinUSB to the camera's "BULK Interface (Interface 4)" with Zadig.
python -m osmo.control video 4k 60          # 4K horizontal 60fps
python -m osmo.control video 1080_vert 30   # 1080 vertical 30fps
python -m osmo.control gimbal yaw 30 1.0     # pan 30 deg/s for 1 s, then stop
python -m osmo.control record on             # start recording ([0x01]); 'off' stops ([0x00])
python -m osmo.control expmode manual
python -m osmo.control iso 400
python -m osmo.control shutter 1/120
```

```python
from osmo.control import Pocket4
with Pocket4() as cam:
    cam.set_video("4k", 60)
    cam.pan(30, 1.0)
    cam.set_exposure_mode("manual")
    cam.set_iso(400)
    cam.set_shutter("1/120")
```

## How it works

DJI settings are **not** applied over the BLE control endpoint (it only acknowledges). They travel as
DUML over the camera's **USB-C vendor BULK interface 4** (host address `0x2a`). BLE, meanwhile, *does*
push the camera's live state. Cabina uses both at once — **BLE reads, USB writes** — and they
coexist on the Pocket 4 (verified).

- **Video mode:** `cmd_set 0x02 / cmd_id 0x18`, body `[res, fps, s2, s3, s4]`; `0x00` = applied,
  `0xee` = unsupported. Resolution codes carry orientation and are gated by the camera's physical
  orientation: `0x10`=4K-h, `0x0a`=1080-h, `0x6c`=3K-v, `0x42`=1080-v. fps enum `0x01`–`0x06` = 24/25/30/48/50/60.
- **Recording:** `0x02 / 0x02`, **not a toggle** — `[0x01]` start, `[0x00]` stop (stop is idempotent).
- **Gimbal:** `0x04 / 0x0c`, speed as three `int16` axes × 0.1 deg/s.
- **Live state (BLE):** `0x02 / 0x81` shot params — ISO at byte 5, shutter at 2–3, EV at 6,
  resolution at 13, fps at 14, exposure mode at 20, white balance at 24 (confirmed by driving each and
  reading it back).

Full write-up in [docs/PROTOCOL.md](docs/PROTOCOL.md), the command map in
[docs/CONTROL.md](docs/CONTROL.md), and the live ledger in [docs/STATUS.md](docs/STATUS.md).

## Can the resolution cap be removed? (the "open-gate" question)

No — not from software. The Pocket 4 **enforces its mode limits in firmware**: the camera rejects
unsupported combinations (`0xee`) even over direct DUML, bypassing the app. There is no hidden app-side
gate to flip the way the Sony "open-gate" hack removed a software check; forcing an out-of-menu mode
would require modifying signed firmware — out of scope. Details in [docs/STATUS.md](docs/STATUS.md).

## Layout

- `osmo/control.py` — PC control library + CLI (USB-C DUML).
- `osmo/duml.py` — the protocol: CRC, frame build/parse, address + code tables.
- `osmo/ble_reader.py` — background BLE reader (live state push).
- `osmo/ble_decode.py` — pure decoders for the state payloads.
- `cabina/` — the local web console (FastAPI + vanilla HTML/CSS/JS): `camera_service.py`
  (owns USB + BLE), `server.py` (REST + WebSockets), `presets.py`, `shots.py`, `static/`.
- `tools/` — BLE and USB tools: scan, listen, live-state reader (`read_ble.py`), USB interface
  map + raw DUML (`usb_duml.py`), btsnoop log parsers.
- `docs/` — `PROTOCOL.md`, `CONTROL.md`, `STATUS.md`, `DUML_COMMANDS.md` (320-command table),
  `BUILD-windows.md` (installer).

Some notes mention `exploration/…` scripts: one-off reverse-engineering scratch that held
device-specific data, so it isn't published. The reusable ones live in `tools/`.

## Tests

```bash
pip install pytest httpx
python -m pytest            # runs against a FakeCamera — no hardware needed
```

## Roadmap

- [x] BLE connect + auth; read full camera state.
- [x] Find the real control transport (USB-C vendor BULK, iface 4, host `0x2a`).
- [x] Control video resolution + fps from the PC (confirmed, 4 resolutions mapped on screen).
- [x] Start/stop recording and gimbal control (confirmed).
- [x] Validate exposure (ISO / shutter / EV / WB / mode) and decode the live state offsets.
- [x] **Two-way UI** — Cabina mirrors the camera live (BLE read + USB write).
- [x] Presets, shot-list, keyboard shortcuts.
- [ ] Framing memories — save/return a gimbal position (absolute-angle command exists; needs gimbal
      attitude decode).
- [ ] Decode battery / SD indicators from the state push.
- [ ] Mobile build on top of `osmo.control`.

## Contributing

Ports to other DJI cameras, decoding the remaining Pocket 4 fields, and macOS/Linux testing are the
most useful help. Read [CONTRIBUTING.md](CONTRIBUTING.md) first.

## Credits

Built on documentation from
[yigitkonur/lib-osmo-ble](https://github.com/yigitkonur/lib-osmo-ble) (Pocket 3 BLE/DUML) and
[o-gs/dji-firmware-tools](https://github.com/o-gs/dji-firmware-tools) (DUML dissectors).
No code or firmware from DJI is included.

## Disclaimer

For interoperability and research on a device I own. Not affiliated with DJI; DJI, Osmo and Osmo Pocket are trademarks of SZ DJI Technology Co., Ltd. Changing how your camera
behaves may void its warranty and could, in principle, destabilize it — use at your own risk. No DJI
firmware, keys, or copyrighted material are distributed here.

## License

MIT — see [LICENSE](LICENSE).
