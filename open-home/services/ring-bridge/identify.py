#!/usr/bin/env python3
"""Identify the ring. READ-ONLY: connects by address, enumerates GATT, reads the
device-information strings, and disconnects. It never writes a command, so it
cannot set the firmware's "raw mode on" byte and cannot strand the ring off-air.

Scanning does not find this ring because it is bonded to the phone and a bonded
ring does not advertise, so we connect by address (docs/PROTOCOL.md).
"""
import asyncio, os, sys
from bleak import BleakClient

ADDR = os.environ.get("RING_ADDR", "32:32:46:31:E4:02")
ADAPTER = os.environ.get("RING_ADAPTER", "hci1")
FW = "00002a26-0000-1000-8000-00805f9b34fb"
HW = "00002a27-0000-1000-8000-00805f9b34fb"
OTA_SVC = "de5bf728-d711-4e47-af26-65e3012a5dc7"
UART_SVC = "6e40fff0-b5a3-f393-e0a9-e50e24dcca9e"

async def main() -> int:
    print(f"connecting to {ADDR} on {ADAPTER} (read-only)...")
    try:
        async with BleakClient(ADDR, adapter=ADAPTER, timeout=25.0) as c:
            print("  connected:", c.is_connected)
            svcs = c.services
            uuids = [s.uuid.lower() for s in svcs]
            print("\n  GATT services:")
            for s in svcs:
                print(f"    {s.uuid}  {s.description}")
            for label, cu in (("firmware", FW), ("hardware", HW)):
                try:
                    v = await c.read_gatt_char(cu)
                    print(f"\n  {label:9s}: {v.decode(errors='replace').strip()}")
                except Exception as e:
                    print(f"\n  {label:9s}: unreadable ({e})")
            print()
            print("  UART command service present:", UART_SVC in uuids)
            print("  OTA update service present :", OTA_SVC in uuids)
            if OTA_SVC in uuids:
                for s in svcs:
                    if s.uuid.lower() == OTA_SVC:
                        for ch in s.characteristics:
                            print(f"      {ch.uuid}  {sorted(ch.properties)}")
            return 0
    except Exception as e:
        print("  FAILED:", type(e).__name__, e)
        return 1

sys.exit(asyncio.run(main()))
