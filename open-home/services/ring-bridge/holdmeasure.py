#!/usr/bin/env python3
"""Connect while the ring still advertises (on charger), HOLD the link, wait for
it to leave the charger, then measure the real a1 03 rate from the Pi.

Why hold: an unpaired ring advertises only on its charger, so if we let the link
go after it is removed we can never reconnect. The stock app has the same rule.
"""
import asyncio, time, os, sys
from bleak import BleakClient, BleakScanner

ADDR = "32:32:46:31:E4:02"
UART = "6e40fff0-b5a3-f393-e0a9-e50e24dcca9e"
RX = "6e400002-b5a3-f393-e0a9-e50e24dcca9e"
TX = "6e400003-b5a3-f393-e0a9-e50e24dcca9e"
AD = os.environ.get("RING_ADAPTER", "hci1")

def pkt(cmd, payload=b""):
    p = bytearray(16); p[0] = cmd; p[1:1+len(payload)] = payload
    p[15] = sum(p[:15]) & 0xFF
    return p

def i16(hi, lo):
    v = (hi << 8) | lo
    return v - 0x10000 if v >= 0x8000 else v

async def go():
    for n in range(1, 9):
        dev = await BleakScanner.find_device_by_address(ADDR, timeout=12.0, adapter=AD)
        if dev is None:
            print(f"  {n}: not advertising", flush=True); await asyncio.sleep(1); continue
        try:
            async with BleakClient(dev, timeout=25.0, services=[UART], adapter=AD) as c:
                svcs = list(c.services)
                tx = c.services.get_characteristic(TX)
                rx = c.services.get_characteristic(RX)
                if tx is None or rx is None:
                    print(f"  {n}: chars unresolved ({len(svcs)} svc)", flush=True)
                    await asyncio.sleep(1); continue
                print(f"CONNECTED and HOLDING ({len(svcs)} svc) — take the ring OUT of the case now",
                      flush=True)
                state = {"charging": None, "acc": [], "refusals": 0, "polls": 0}
                def on(_s, d):
                    if not d: return
                    if d[0] == 0x03 and len(d) >= 3:
                        state["charging"] = bool(d[2])
                    elif d[0] == 0xA1:
                        if len(d) >= 2 and d[1] == 0xFF: state["refusals"] += 1
                        elif len(d) >= 8 and d[1] == 0x03:
                            state["acc"].append((time.monotonic(), i16(d[2],d[3]), i16(d[4],d[5]), i16(d[6],d[7])))
                await c.start_notify(tx, on)
                # wait for it to leave the charger, up to 6 minutes
                t0 = time.monotonic()
                while time.monotonic() - t0 < 360:
                    await c.write_gatt_char(rx, pkt(0x03), response=False)
                    await asyncio.sleep(2.0)
                    if state["charging"] is False:
                        print(f"  off charger after {time.monotonic()-t0:.0f}s — measuring 25s",
                              flush=True)
                        break
                else:
                    print("  never left the charger within 6 min", flush=True); return 2
                state["acc"].clear(); state["refusals"] = 0
                t1 = time.monotonic()
                while time.monotonic() - t1 < 25.0:
                    await c.write_gatt_char(rx, pkt(0xA1, bytes([0x03])), response=False)
                    state["polls"] += 1
                    await asyncio.sleep(0.01)
                el = time.monotonic() - t1
                acc = state["acc"]
                uniq = len({(x[1],x[2],x[3]) for x in acc})
                print("\n==== RESULT ====", flush=True)
                print(f"  polls sent      : {state['polls']} ({state['polls']/el:.1f}/s)", flush=True)
                print(f"  accel packets   : {len(acc)}  -> {len(acc)/el:.1f} Hz", flush=True)
                print(f"  DISTINCT samples: {uniq}  -> {uniq/el:.1f} Hz  <-- the number that matters", flush=True)
                print(f"  refusals (a1ff) : {state['refusals']}", flush=True)
                try:
                    await c.write_gatt_char(rx, pkt(0xA1, bytes([0x02])), response=False)
                    await c.write_gatt_char(rx, pkt(0xA1, bytes([0x05])), response=False)
                except Exception: pass
                return 0
        except Exception as e:
            print(f"  {n}: {type(e).__name__}: {str(e)[:70]}", flush=True)
            await asyncio.sleep(1.5)
    return 1

sys.exit(asyncio.run(go()))
