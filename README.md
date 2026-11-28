# osmo-control

Control your **DJI Osmo Pocket 4** from a PC — no DJI Mimo app, no phone, no account — by speaking
DJI's internal **DUML** protocol directly over USB-C (and BLE for telemetry).

Built for a **fixed studio setup**: plug the camera into the computer and drive everything
precisely and repeatably — resolution, frame rate, recording and the gimbal — the kind of control
the phone app doesn't give you.

> Status: **PC control of video modes, recording and gimbal confirmed on real hardware.** Exposure
> commands (ISO / shutter / EV / white balance) are wired from the SDK and ready to validate.
> Personal interoperability research on hardware I own. See [Disclaimer](#disclaimer).

## What works today

- **Controls the camera from the PC over USB-C** (DUML on the vendor BULK interface 4, host addr `0x2a`):
  - **Resolution + frame rate** — e.g. 4K/30, 3K-vertical/30 — confirmed changing on screen.
  - **Start/stop recording** (toggle).
  - **Gimbal** — yaw / roll / pitch speed control (physical movement confirmed).
  - Exposure (ISO, shutter, EV, white balance, exposure mode), photo and working-mode commands are
    implemented from the SDK and respond on the wire; value tables are being validated.
- **Reads live telemetry over BLE** without pairing in the app (gimbal attitude, camera state, device info).
- **Full DUML command table (320 commands)** extracted from the SDK — see [docs/DUML_COMMANDS.md](docs/DUML_COMMANDS.md).

## Quickstart (PC control over USB-C)

```bash
pip install -r requirements.txt            # pyusb + libusb, bleak, pyelftools
# One-time on Windows: bind WinUSB to the camera's "BULK Interface (Interface 4)" with Zadig.
python -m osmo.control video 4k 30         # set 4K 30fps (camera horizontal)
python -m osmo.control video 3k_vert 30    # 3K vertical 30fps (camera vertical)
python -m osmo.control gimbal yaw 30 1.0   # pan at 30 deg/s for 1 s, then stop
python -m osmo.control gimbal pitch -20 0.8
python -m osmo.control record              # toggle recording (verify on screen)
python -m osmo.control expmode manual
python -m osmo.control shutter 1/50
```

Python API:

```python
from osmo.control import Pocket4
with Pocket4() as cam:
    cam.set_video("4k", 30)
    cam.pan(30, 1.0)        # gimbal pan 30 deg/s for 1s
    cam.set_exposure_mode("manual")
    cam.set_shutter("1/50")
```

## How it works (the short version)

DJI settings are not exposed over the BLE control endpoint (it only acknowledges). They travel as
DUML over the camera's **USB-C vendor BULK interfaces**. The command to set a video mode is
`cmd_set 0x02 / cmd_id 0x18` with a 5-byte body `[res, fps, s2, s3, s4]`; the camera answers `0x00`
when a mode is accepted and applied, `0xee` when the combination isn't supported. The gimbal is
`cmd_set 0x04 / cmd_id 0x0c` (speed, three `int16` axes × 0.1 deg/s). Full write-up in
[docs/PROTOCOL.md](docs/PROTOCOL.md) and the control map in [docs/CONTROL.md](docs/CONTROL.md).

## Can the resolution cap be removed? (the "open-gate" question)

No — not from software. The Pocket 4 **enforces its mode limits in firmware**: the camera itself
rejects unsupported combinations (`0xee`) even when the command is sent directly over DUML, bypassing
the app. In vertical orientation it refuses 4K and tops out at 3K; there is no hidden app-side gate to
flip the way the Sony "open-gate" hack removed a software check. Forcing an out-of-menu mode would
require modifying signed camera firmware — out of scope here. Details in [docs/STATUS.md](docs/STATUS.md).

## Layout

- `osmo/control.py` — the PC control library + CLI (USB-C DUML).
- `osmo/duml.py` — the protocol: CRC, frame build/parse, address tables.
- `exploration/usb_duml.py` — low-level USB tool (enum / probe / setvideo / record / send).
- `tools/` — BLE telemetry tools (scan, listen, capture, log parser).
- `exploration/` — the step-by-step reverse-engineering scripts (BLE, Ghidra, USB, mapping).
- `docs/` — `PROTOCOL.md` (everything reverse-engineered), `CONTROL.md` (command map), `STATUS.md`
  (what works / ruled out / verdict), `DUML_COMMANDS.md` (the 320-command table).

## Roadmap

- [x] BLE connect + auth; read full camera state.
- [x] Find the real control transport (USB-C vendor BULK, iface 4, host `0x2a`).
- [x] **Control video resolution + fps from the PC** (confirmed on hardware).
- [x] **Start/stop recording** and **gimbal** control (confirmed).
- [x] Settle the resolution-cap question (firmware-enforced; see above).
- [ ] Validate exposure value tables (ISO / shutter / EV / WB) live.
- [ ] Read-back of current settings (decode the state pushes) for a full two-way UI.
- [ ] A small desktop UI on top of `osmo.control` for studio use.

## Credits

Built on documentation from
[yigitkonur/lib-osmo-ble](https://github.com/yigitkonur/lib-osmo-ble) (Pocket 3 BLE/DUML) and
[o-gs/dji-firmware-tools](https://github.com/o-gs/dji-firmware-tools) (DUML dissectors).
No code or firmware from DJI is included.

## Disclaimer

For interoperability and research on a device I own. Not affiliated with DJI. Changing how your
camera behaves may void its warranty and could, in principle, destabilize it — use at your own risk.
No DJI firmware, keys, or copyrighted material are distributed here.

## License

MIT — see [LICENSE](LICENSE).
