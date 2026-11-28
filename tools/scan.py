"""Scan BLE and list DJI Osmo devices (and their fff0 DUML service)."""

import asyncio
from bleak import BleakScanner

KEY = ("osmo", "pocket", "dji")


async def main():
    print("Scanning BLE for 12 s...")
    found = await BleakScanner.discover(timeout=12.0, return_adv=True)
    hits = []
    for addr, (dev, adv) in found.items():
        name = (adv.local_name or dev.name or "") or ""
        if any(k in name.lower() for k in KEY):
            hits.append((adv.rssi or -999, addr, name, list(adv.service_uuids or [])))
    hits.sort(reverse=True)
    if not hits:
        print(
            "No Osmo/DJI device found. Is it on, with Bluetooth active and not in USB-only mode?"
        )
        return
    for rssi, addr, name, uuids in hits:
        print(f"[{rssi:>4} dBm] {addr}  {name}")
        for u in uuids:
            print(f"            service {u}")
    print("\nSet this address in your tool, or pass it on the command line.")


if __name__ == "__main__":
    asyncio.run(main())
