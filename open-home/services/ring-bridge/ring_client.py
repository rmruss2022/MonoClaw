#!/usr/bin/env python3
"""
The Pi-side ring client: accelerometer in, gestures out, hub told.

    ring  --BLE a1 03 poll-->  gestures.Engine  --POST /ring/gesture-->  hub
                                                                          |
                                                            UDP --> voice client

`--simulate` runs synthetic samples through the REAL engine and the REAL hub
endpoints, so the entire chain can be proved before the ring exists. That is
deliberate: everything between the accelerometer and the speaker is testable
today, and the only unverified link should be the one that needs hardware.

    ./.venv/bin/python ring_client.py --simulate double_tap
    ./.venv/bin/python ring_client.py --simulate triple_tap
    ./.venv/bin/python ring_client.py --calibrate      # needs the ring
    ./.venv/bin/python ring_client.py                  # needs the ring
"""
from __future__ import annotations

import argparse
import asyncio
import math
import os
import sys
import time

import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gestures import COUNTS_PER_G, Config, Engine, Gesture, Sample  # noqa: E402

HUB = os.environ.get("OPEN_HOME_URL", "http://127.0.0.1:4700").rstrip("/")
PASSWORD = os.environ.get("OPEN_HOME_PASSWORD", "")
RING_ADDRESS = os.environ.get("RING_ADDRESS", "")
# "COLMI Ring 2" is not "R02": the Ring 2 (hardware RT12CR2_V1.0) advertises the
# name "COLMI Ring 2", which contains no "R0" at all, so the old default hint
# silently matched nothing. Verified 2026-12-03: the ring advertised as
# 'COLMI Ring 2' at -46 dBm and this scan reported "no ring found".
RING_NAME = os.environ.get("RING_NAME", "ring")
# Which radio. hci0 is the Pi's built-in, which is busy streaming A2DP to the
# speaker; one radio cannot do that and BLE GATT without starving one of them.
# hci1 is the USB dongle, dedicated to the ring -- same choice measure.py makes.
# This module previously ignored the adapter entirely and always used hci0.
RING_ADAPTER = os.environ.get("RING_ADAPTER", "hci1")
# How long to hold a single outstanding connection request before giving up and
# issuing another. Long, deliberately -- see the comment in _stream().
RECONNECT_WINDOW_S = float(os.environ.get("RING_RECONNECT_WINDOW_S", "300"))
_BLUEZ = {"adapter": RING_ADAPTER}

# Protocol, from the audit (see AUDIT.md). These are the constants that matter
# and the reason the LEDs stay off.
SERVICE_UUID = "6e40fff0-b5a3-f393-e0a9-e50e24dcca9e"
# What it actually ADVERTISES is the short 16-bit id, not the 128-bit UART
# service, so matching only on SERVICE_UUID never fires during a scan.
ADV_SERVICE_UUID = "0000fee7-0000-1000-8000-00805f9b34fb"
RX_CHAR = "6e400002-b5a3-f393-e0a9-e50e24dcca9e"   # we write here
TX_CHAR = "6e400003-b5a3-f393-e0a9-e50e24dcca9e"   # we subscribe here
CMD_RAW_SENSOR = 0xA1
# Reply is `03 <percent> <charging 0/1>`. Used to hold the link open while the
# ring is charging, because it refuses the raw stream in that state.
CMD_BATTERY = 0x03
SUB_POLL_ONCE = 0x03      # one snapshot, PPG untouched, LEDs stay OFF
SUB_DISABLE_RAW = 0x02    # stop the raw block (and the LEDs) on the way out
# Full stop. 0x02 halts the stream but leaves the firmware's "raw mode on" byte
# SET, and in that state an abrupt link loss leaves the ring neither advertising
# nor accepting connections until it touches its charger -- the "ring vanished
# and a scan finds nothing" failure seen for 21 minutes on 2026-12-03. Only
# 0x05 (or the charger) clears the byte, so teardown sends 02 then 05.
SUB_FULL_STOP = 0x05
ACCEL_SUBTYPE = 0x03      # notifications whose data[1] is this carry accel


def log(*a: object) -> None:
    print(f"[ring {time.strftime('%H:%M:%S')}]", *a, flush=True)


def build_packet(command: int, payload: bytes = b"") -> bytearray:
    """16 bytes, last one a checksum.

    The checksum is the LOW BYTE OF THE SUM of the first 15 — i.e. modulo 256.
    Both reference implementations do this (`& 255`, `& 0xFF`) and both
    DOCUMENT it as "modulus 255", which is wrong and would produce a packet the
    ring rejects. See AUDIT.md.
    """
    if len(payload) > 14:
        raise ValueError("payload too long for a 16-byte packet")
    pkt = bytearray(16)
    pkt[0] = command
    pkt[1:1 + len(payload)] = payload
    pkt[15] = sum(pkt[:15]) & 0xFF
    return pkt


def i16_be(hi: int, lo: int) -> int:
    v = (hi << 8) | lo
    return v - 0x10000 if v >= 0x8000 else v


def parse_accel(data: bytearray) -> tuple[float, float, float] | None:
    """Big-endian signed 16-bit per axis, ~8192 counts per g."""
    if len(data) < 8 or data[1] != ACCEL_SUBTYPE:
        return None
    return (float(i16_be(data[2], data[3])),
            float(i16_be(data[4], data[5])),
            float(i16_be(data[6], data[7])))


class Hub:
    def __init__(self) -> None:
        self.s = requests.Session()
        self.ok = True

    def login(self) -> None:
        if not PASSWORD:
            return
        try:
            r = self.s.post(f"{HUB}/login", data={"password": PASSWORD},
                            headers={"Accept": "application/json"}, timeout=8)
            tok = (r.json() or {}).get("token", "")
            if tok:
                self.s.cookies.set("oh_auth", tok)
        except Exception as e:
            log("hub login failed:", e)

    def post(self, path: str, body: dict) -> dict | None:
        for attempt in (1, 2):
            try:
                r = self.s.post(f"{HUB}{path}", json=body, timeout=8)
                if r.status_code == 401 and attempt == 1:
                    self.login()
                    continue
                self.ok = True
                return r.json() if r.content else {}
            except Exception as e:
                if self.ok:
                    log(f"POST {path} failed:", e)
                self.ok = False
                return None
        return None


def send_gesture(hub: Hub, g: Gesture) -> None:
    # `value` carried the roll angle for music mode, which was removed in
    # e3ef2e8. The field was never on Gesture (kind, at, orientation), so this
    # raised AttributeError on the FIRST gesture and the bridge could not
    # deliver a single one. Caught 2026-12-03 by `--simulate double_tap`.
    r = hub.post("/ring/gesture", {"kind": g.kind})
    did = (r or {}).get("did", "no response from the hub")
    log(f"{g.kind} -> {did}")


# ------------------------------------------------------------- simulate ----
def synth(kind: str, hz: float = 50.0) -> list[Sample]:
    """Synthetic traces, same generator shape as the tests.

    50 Hz because that is what we measured as sufficient (12 Hz detects a
    double tap 10% of the time; see AUDIT.md). Using the real rate here means
    the simulation exercises the same regime the firmware will.
    """
    G = COUNTS_PER_G
    taps = {"tap": [1.0], "double_tap": [1.0, 1.18],
            "triple_tap": [1.0, 1.18, 1.36]}.get(kind, [1.0, 1.18])
    roll_to = 35.0 if kind == "music" else 0.0
    if kind == "music":
        taps = [1.0, 1.18]
    out = []
    for i in range(int(3.5 * hz)):
        t = i / hz
        ang = 0.0
        if roll_to and 1.8 < t < 2.8:
            ang = roll_to * (t - 1.8) / 1.0
        elif roll_to and t >= 2.8:
            ang = roll_to
        rad = math.radians(ang)
        z = G * math.cos(rad)
        y = G * math.sin(rad)
        for tp in taps:
            if abs(t - tp) <= 0.015:
                z += 4000.0
        out.append(Sample(0.0, y, z, t))
    return out


def simulate(kind: str) -> int:
    log(f"simulating {kind!r} through the real engine and the real hub")
    hub = Hub()
    hub.login()
    engine = Engine(lambda g: send_gesture(hub, g), Config())
    samples = synth(kind)
    for s in samples:
        engine.feed(s)
    engine.tick(samples[-1].t + 1.0)
    if not hub.ok:
        log("the hub was unreachable — the engine still ran; see above")
        return 1
    return 0


# ------------------------------------------------------------------ live ----
async def _stream(addr: str, engine: Engine, peak: dict,
                  calibrate_only: bool) -> bool:
    """One connect, then stream until the link dies.

    Returns False when the UART never resolved, so the caller can retry instead
    of treating it as fatal. Everything else propagates to the retry loop.
    """
    from bleak import BleakClient

    got: list[tuple[float, float, float]] = []
    # None until the ring first tells us. Treated as "charging" so we never
    # blast a1 03 at a ring that is going to refuse it.
    charging: list[bool | None] = [None]

    def on_notify(_sender, data: bytearray) -> None:
        if data and data[0] == CMD_BATTERY and len(data) >= 3:
            charging[0] = bool(data[2])
            return
        a = parse_accel(data)
        if a:
            got.append(a)

    # A LONG timeout is the whole trick. This is not a retry delay: BlueZ keeps
    # the connection request OUTSTANDING, so the controller completes it the
    # instant the ring becomes available -- even for an advertisement far too
    # brief for a scan to catch. That is exactly what iOS does for a bonded
    # accessory, and it is why the phone always won the race: on 2026-12-03 the
    # Pi's link dropped at 18:42:15 and the phone had the ring back by 18:42:30,
    # while our scanner had logged ZERO advertisements in the preceding ten
    # minutes. The ring was never silent; we were just never already asking.
    async with BleakClient(addr, timeout=RECONNECT_WINDOW_S, bluez=_BLUEZ,
                           services=[SERVICE_UUID]) as c:
        # Touch the service table before using it, then resolve the actual
        # characteristic OBJECTS. start_notify with a UUID string straight
        # after connect races bleak's resolution and raises
        # BleakCharacteristicNotFoundError -- measure.py already learned this.
        svcs = list(c.services)
        tx_char = c.services.get_characteristic(TX_CHAR)
        rx_char = c.services.get_characteristic(RX_CHAR)
        if tx_char is None or rx_char is None:
            return False
        log(f"connected and streaming ({len(svcs)} service(s))")
        await c.start_notify(tx_char, on_notify)
        request = build_packet(CMD_RAW_SENSOR, bytes([SUB_POLL_ONCE]))
        battery_req = build_packet(CMD_BATTERY)
        t0 = time.monotonic()
        last_log = t0
        last_batt = 0.0
        last_clear = 0.0
        n = 0
        polls = 0
        held_logged = False
        streaming_logged = False
        try:
            while True:
                now0 = time.monotonic()
                # The ring REFUSES the raw stream while charging -- it answers
                # a1 ff to every request. Hammering it with 45 refused writes a
                # second for minutes on end is what preceded both link drops on
                # 2026-12-03, and it is not what the stock app does: that one
                # withholds the start command while charging and just asks for
                # the battery every 2s to hold the link open. Do the same, and
                # start streaming the moment charging goes false.
                if charging[0] is not False:
                    if now0 - last_batt >= 2.0:
                        last_batt = now0
                        await c.write_gatt_char(rx_char, battery_req,
                                                response=False)
                        # Keep "raw mode on" explicitly CLEARED while idle.
                        # Lifting the ring off its charger kills the link every
                        # time, and the teardown that would send these cannot
                        # run once the link is already gone ("BleakError: Not
                        # connected"). If the byte is still set at that moment
                        # the ring then refuses to advertise or accept ANY
                        # connection -- phone included, verified 2026-12-03 --
                        # until it next touches a charger. Clearing it up front
                        # costs two writes every 10s and makes the drop
                        # survivable instead of terminal.
                        if now0 - last_clear >= 10.0:
                            last_clear = now0
                            await c.write_gatt_char(
                                rx_char,
                                build_packet(CMD_RAW_SENSOR,
                                             bytes([SUB_DISABLE_RAW])),
                                response=False)
                            await c.write_gatt_char(
                                rx_char,
                                build_packet(CMD_RAW_SENSOR,
                                             bytes([SUB_FULL_STOP])),
                                response=False)
                        if not held_logged:
                            held_logged = True
                            log("holding the link (raw mode kept clear), "
                                "waiting for the ring to leave its charger")
                    await asyncio.sleep(0.25)
                    continue
                if not streaming_logged:
                    streaming_logged = True
                    log("off the charger -- starting the raw stream")
                await c.write_gatt_char(rx_char, request, response=False)
                polls += 1
                await asyncio.sleep(0.02)
                while got:
                    x, y, z = got.pop(0)
                    n += 1
                    s = Sample(x, y, z, time.monotonic())
                    if calibrate_only:
                        mag = s.mag
                        dev = abs(mag - (engine.rest or mag))
                        peak["mag"] = max(peak["mag"], mag)
                        peak["dev"] = max(peak["dev"], dev)
                        rate = n / max(0.001, time.monotonic() - t0)
                        print(f"\r  mag {mag:8.0f}  dev {dev:7.0f}   "
                              f"peak dev {peak['dev']:7.0f}   {rate:5.1f} Hz  "
                              f"rest {engine.rest or 0:8.0f}", end="", flush=True)
                    engine.feed(s)
                engine.tick(time.monotonic())
                # The achieved rate is the number the whole gesture feature
                # hangs on, so report it as we go rather than only on exit.
                now = time.monotonic()
                if not calibrate_only and now - last_log >= 30.0:
                    el = now - t0
                    log(f"{n} samples in {el:.0f}s -> {n / max(0.001, el):.1f} Hz "
                        f"({polls / max(0.001, el):.0f} polls/s)")
                    last_log = now
        finally:
            el = max(0.001, time.monotonic() - t0)
            log(f"stopping the raw block so the LEDs go off ({n} samples, "
                f"{n / el:.1f} Hz over {el:.0f}s)")
            if calibrate_only:
                log(f"PEAK DEVIATION WAS {peak['dev']:.0f} - set Config.jolt "
                    f"to about {peak['dev'] * 0.4:.0f} and release to "
                    f"{peak['dev'] * 0.2:.0f}")
            try:
                await c.write_gatt_char(
                    rx_char, build_packet(CMD_RAW_SENSOR, bytes([SUB_DISABLE_RAW])),
                    response=False)
                await c.write_gatt_char(
                    rx_char, build_packet(CMD_RAW_SENSOR, bytes([SUB_FULL_STOP])),
                    response=False)
                await c.stop_notify(tx_char)
            except Exception:
                pass
    return True


def _bonded_device(addr: str):
    """A BLEDevice pointing straight at BlueZ's object for a BONDED ring.

    BleakClient(<address string>) looks the device up by SCANNING, and a bonded
    ring is kept connected by BlueZ, so it never advertises and the lookup fails
    with BleakDeviceNotFoundError forever. Handing bleak the D-Bus object path
    instead skips discovery entirely. This only works once the ring is paired --
    run pair_ring.sh with it on its charger first.
    """
    from bleak.backends.device import BLEDevice
    path = "/org/bluez/" + RING_ADAPTER + "/dev_" + addr.replace(":", "_").upper()
    return BLEDevice(addr, "COLMI Ring 2", {"path": path, "props": {}}, -60)


async def live(calibrate_only: bool = False) -> int:
    from bleak import BleakScanner

    addr = RING_ADDRESS
    if addr:
        log(f"connecting to bonded ring {addr} on {RING_ADAPTER} (no scan)")
        addr = _bonded_device(addr)
    if not addr:
        log(f"looking for the ring (name contains {RING_NAME!r})...")
        found = await BleakScanner.discover(timeout=20.0, return_adv=True,
                                            bluez=_BLUEZ)
        best = None
        for dev, adv in found.values():
            name = (adv.local_name or dev.name or "")
            uuids = [u.lower() for u in (adv.service_uuids or [])]
            if SERVICE_UUID in uuids or ADV_SERVICE_UUID in uuids \
               or (RING_NAME and RING_NAME.lower() in name.lower()):
                if best is None or (adv.rssi or -999) > best[1]:
                    best = (dev.address, adv.rssi)
        if best is None:
            log("no ring found. An unpaired ring advertises only while it is on "
                "its charger, and a ring held by a phone does not advertise at "
                "all -- turn the phone's Bluetooth off, iOS grabs this ring as a "
                "HID accessory the moment it appears.")
            return 2
        addr, rssi = best
        log(f"found {addr} at {rssi} dBm")

    hub = Hub()
    hub.login()
    engine = Engine(lambda g: send_gesture(hub, g), Config())
    peak = {"mag": 0.0, "dev": 0.0}

    # Connects to this ring are flaky: roughly one in three succeeds and the
    # rest die as "failed to discover services, device disconnected", while
    # disconnecting routinely raises a dbus EOFError that is pure teardown
    # noise. measure.py survives by retrying IN PROCESS, so do the same. The
    # alternative -- letting systemd restart us -- pays another 20s scan per
    # attempt and churns BlueZ, which measurably makes things worse.
    for attempt in range(1, 10):
        try:
            if await _stream(addr, engine, peak, calibrate_only):
                return 0
            log(f"attempt {attempt}: UART characteristics not resolved")
        except (KeyboardInterrupt, asyncio.CancelledError):
            return 0
        except Exception as e:
            log(f"attempt {attempt}: {type(e).__name__}: {str(e)[:80]}")
        await asyncio.sleep(2.0)
    log("could not hold a link after 9 attempts")
    return 3


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--simulate", metavar="KIND", nargs="?", const="double_tap",
                    help="tap | double_tap | triple_tap | music")
    ap.add_argument("--calibrate", action="store_true",
                    help="print live magnitudes so you can set the thresholds")
    args = ap.parse_args()

    if args.simulate:
        return simulate(args.simulate)
    try:
        return asyncio.run(live(calibrate_only=args.calibrate))
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
