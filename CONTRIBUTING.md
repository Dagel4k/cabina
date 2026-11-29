# Contributing to Cabina

Cabina started on one camera: the **DJI Osmo Pocket 4**. The protocol underneath (DUML) is shared
across DJI devices, so the goal is for it to grow: more Pocket models, other Osmo cameras, and
better coverage of the Pocket 4 itself. Issues and pull requests in English or Spanish are welcome.

## Where help is most useful

- **Other cameras.** Pocket 3, Pocket 2, Osmo Action, Osmo 360… Even a report of what works and what
  returns `0xee` on your model is valuable. Open an issue with the model and firmware version.
- **Pocket 4 gaps.** Battery and SD card from the state push, a readable recording flag, gimbal
  attitude (needed for framing memories). See the Roadmap in the [README](README.md).
- **macOS and Linux.** Cabina is developed on Windows. USB on macOS/Linux should need no Zadig step,
  but nobody has confirmed it yet.
- **The console.** Translations and accessibility fixes in `cabina/static/`.

## Setup

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt     # Windows: .venv\Scripts\pip ...
.venv/bin/python -m pytest                    # FakeCamera, no hardware needed
.venv/bin/python -m cabina                    # the console, with a real camera plugged in
```

On Windows the camera's **"BULK Interface (Interface 4)"** needs the WinUSB driver (Zadig), once.

## Porting to another camera

What worked on the Pocket 4, in order:

1. **Find the transport.** `python tools/usb_duml.py enum` lists the USB interfaces; DJI's are vendor
   class `0xff`. `python tools/usb_duml.py probe` looks for the one that answers DUML. Settings on the
   Pocket 4 are applied over USB, not BLE; BLE only acknowledges, but it pushes the live state.
2. **Read the state.** `python tools/read_ble.py 10` connects over BLE and logs every frame it
   receives. Shot parameters arrive as `0x02/0x81`.
3. **Decode by changing one thing at a time.** Change a single setting on the camera, diff the
   payload, write down the offset. That is how every offset in `osmo/ble_decode.py` was confirmed.
4. **Sniff the official app if you need to.** An Android Bluetooth HCI log (`btsnoop_hci.log`) goes
   through `tools/btsnoop_duml.py` to list the DUML frames DJI Mimo sends.
5. **Add the model** to the tables in `osmo/duml.py` / `osmo/control.py`, with tests.

**Be gentle when probing.** Sending many invalid commands in a row makes the Pocket 4 refuse
everything (`0xee`) for a while. Restore a valid mode between attempts, and never brute-force ranges.

Background: [docs/PROTOCOL.md](docs/PROTOCOL.md), [docs/CONTROL.md](docs/CONTROL.md) and the
320-command table in [docs/DUML_COMMANDS.md](docs/DUML_COMMANDS.md).

## Rules for pull requests

- **Say what hardware confirmed it.** Every protocol claim (an offset, a code, a command) names the
  model and firmware it was tested on. Untested guesses go in an issue, not in the tables.
- **Tests for logic.** Parsing, encoding and server behaviour are tested against `FakeCamera`
  (`tests/conftest.py`). The suite must stay green.
- **Nothing from DJI.** No firmware, keys, decompiled sources or binaries from DJI apps.
- **Nothing personal.** No device MAC addresses, serial numbers, Wi-Fi passwords, local paths or raw
  captures (`*.pcap`, `btsnoop` logs are git-ignored for this reason). Write `XX:XX:XX:XX:XX:XX`.
- Small, focused PRs with a clear description beat big ones.

By contributing you agree that your work is released under the [MIT License](LICENSE).
