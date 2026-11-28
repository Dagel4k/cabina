"""Connect to the Osmo Pocket 4, do the wake handshake, and print decoded live telemetry.

Usage:  python tools/listen.py [BLE_ADDRESS]
If no address is given, it scans for a device named like "Osmo".
"""

import asyncio
import os
import sys

from bleak import BleakClient, BleakScanner

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from osmo import duml  # noqa: E402

IDENT, PIN = "001749319286102", "5160"


def packstr(s):
    return bytes([len(s)]) + s.encode()


async def find(addr):
    if addr:
        return await BleakScanner.find_device_by_address(addr, timeout=15.0)
    print("Scanning for an Osmo device...")
    return (
        await BleakScanner.find_device_by_name("Osmo", timeout=15.0)
        if hasattr(BleakScanner, "find_device_by_name")
        else None
    )


async def main():
    addr = sys.argv[1] if len(sys.argv) > 1 else None
    dev = await find(addr)
    if not dev:
        print(
            "Device not found. Run tools/scan.py to get its address, then pass it as an argument."
        )
        return

    rx = bytearray()

    def handler(_c, data):
        rx.extend(bytes(data))
        for p in duml.scan_stream(rx):
            print("  <<", duml.describe(p))

    async with BleakClient(dev, timeout=20.0) as cli:
        print("Connected:", cli.is_connected)
        for ch in (duml.CHAR_FFF4, duml.CHAR_FFF5):
            await cli.start_notify(ch, handler)
        # wake handshake
        await cli.write_gatt_char(duml.CHAR_FFF4, bytes([0x01, 0x00]), response=False)
        await asyncio.sleep(0.4)
        pin = duml.build(
            duml.ADDR["APP"],
            duml.ADDR["WIFI"],
            0x07,
            0x45,
            packstr(IDENT) + packstr(PIN),
        )
        await cli.write_gatt_char(duml.CHAR_FFF5, pin, response=False)
        print("Handshake sent. Listening 15 s (Ctrl+C to stop)...\n")
        await asyncio.sleep(15.0)


if __name__ == "__main__":
    asyncio.run(main())
