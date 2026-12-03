#!/usr/bin/env python3
"""READ-ONLY: read the Device Information strings, with retries. Sends no commands."""
import asyncio, os, sys
from bleak import BleakClient
ADDR=os.environ.get("RING_ADDR","32:32:46:31:E4:02")
CHARS={"manufacturer":"00002a29","model":"00002a24","serial":"00002a25",
       "firmware":"00002a26","hardware":"00002a27","software":"00002a28"}
async def main():
    for attempt in (1,2,3):
        try:
            async with BleakClient(ADDR, bluez={"adapter":"hci1"}, timeout=25.0) as c:
                print(f"attempt {attempt}: connected={c.is_connected}")
                await asyncio.sleep(1.5)
                for label,short in CHARS.items():
                    full=f"{short}-0000-1000-8000-00805f9b34fb"
                    try:
                        v=await c.read_gatt_char(full)
                        print(f"  {label:13s}: {v.decode(errors=chr(114)+chr(101)+chr(112)+chr(108)+chr(97)+chr(99)+chr(101)).strip()}")
                    except Exception as e:
                        print(f"  {label:13s}: -- ({str(e)[:60]})")
                    await asyncio.sleep(0.4)
                return 0
        except Exception as e:
            print(f"attempt {attempt} failed: {str(e)[:80]}")
            await asyncio.sleep(2)
    return 1
sys.exit(asyncio.run(main()))
