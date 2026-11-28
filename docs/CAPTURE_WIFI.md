# Capturing the Wi-Fi control channel (DJI Mimo → Osmo Pocket 4)

We confirmed that resolution / camera settings do **not** travel over Bluetooth — they go over
the camera's Wi-Fi control channel (`_oculusal_sp`). To read the real command, capture the traffic
DJI Mimo sends to the camera over Wi-Fi. On Android this is easy and needs **no root**, using
**PCAPdroid** (a local-VPN packet capture app).

## Steps (Android, no root)

1. Install **PCAPdroid** from the Play Store.
2. Open PCAPdroid → **Target apps**: select **DJI Mimo** only (so the capture is just Mimo's traffic).
3. Set **Dump mode → PCAP file** (so it saves a `.pcap` we can parse).
4. Press **Start** and allow the "local VPN" / connection request.
5. Open **DJI Mimo**, connect to the Osmo Pocket 4, and go to the **live-view / recording** screen
   (this is when Mimo opens the Wi-Fi control link).
6. **Change the resolution a few times** (e.g. 4K → 1080 → 4K), with a short pause each. Optionally
   also toggle fps and start/stop a recording.
7. Back in PCAPdroid, press **Stop**, then **export / share the `.pcap`** file.
8. Copy the `.pcap` to the PC (USB/MTP, or share to yourself) and hand it over for decoding.

## Decoding

- The control channel is very likely **DUML over TCP** (same frame format as BLE). Run:
  ```bash
  python tools/btsnoop_duml.py capture.pcap
  ```
  The CRC scanner finds DUML frames inside the TCP payloads. Look for a camera command
  (`cmd_set=0x02`) whose payload changes with the resolution — that's the one to replicate.
- If frames look fragmented across TCP segments, we'll add proper pcap + TCP-stream reassembly
  (same idea as `tools/btsnoop_att.py` does for ATT).

## If the traffic is encrypted (TLS)

DJI's **local** DUML/control link is usually plain (not TLS), so a normal capture should be
readable. If it turns out encrypted, PCAPdroid can do TLS decryption with its mitm add-on, but
only if the app doesn't pin certificates — we'll assess that from the capture.

## Notes

- Keep the camera's firmware un-updated while reverse-engineering, in case DJI changes the channel.
- The pairing PIN over BLE is a per-session token; the Wi-Fi channel may have its own handshake,
  which this capture will also reveal.
