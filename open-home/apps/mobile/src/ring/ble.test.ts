/**
 * Finding the ring WITHOUT scanning.
 *
 * The regression under test is the "forget the ring in Bluetooth settings and
 * pair it again" ritual. A BLE peripheral that is already connected does not
 * advertise, and scanning only hears advertisements — so once the ring was
 * connected to iOS, to another app, or still held by our own previous
 * session, `startDeviceScan` could not see it, find() ran its full 20 s and
 * threw, and the only escape was to make it advertise again by forgetting it.
 *
 * These tests run against a fake manager, which is the whole reason RingLink
 * takes one by injection rather than importing ble-plx. No radio, no phone.
 *
 *   node --experimental-strip-types src/ring/ble.test.ts
 */
import {
  RingLink,
  RING_SERVICE,
  RING_SERVICE_SHORT,
  OH_ROOM_SERVICE_UUID,
  parseNodeSuffix,
} from "./ble.ts";
import { Buffer } from "buffer";

/** Build the manufacturer-data blob room-node.ino actually emits. */
function mfg(version: number, a: number, b: number, c: number) {
  return Buffer.from([0xff, 0xff, version, a, b, c]).toString("base64");
}

function assert(cond: unknown, msg: string) {
  if (!cond) throw new Error(msg);
}

function fakeDevice(id: string) {
  return {
    id,
    name: "R02_ABCD",
    rssi: -55,
    connect: async () => fakeDevice(id),
    isConnected: async () => false,
    discoverAllServicesAndCharacteristics: async () => fakeDevice(id),
    onDisconnected: () => ({ remove() {} }),
    monitorCharacteristicForService: () => ({ remove() {} }),
    writeCharacteristicWithoutResponseForService: async () => {},
  };
}

/** Records whether anyone scanned, which is the thing we are asserting about. */
function fakeManager(opts: {
  connected?: Record<string, any[]>;
  byId?: Record<string, any>;
}) {
  const calls = { scanned: false, devices: 0, connectedDevices: 0 };
  return {
    calls,
    devices: async (ids: string[]) => {
      calls.devices += 1;
      const d = opts.byId?.[ids[0]];
      return d ? [d] : [];
    },
    connectedDevices: async (svcs: string[]) => {
      calls.connectedDevices += 1;
      return opts.connected?.[svcs[0]] ?? [];
    },
    startDeviceScan: (_a: any, _b: any, cb: any) => {
      calls.scanned = true;
      // Deliberately never calls back: a connected ring is not advertising,
      // so a scan genuinely finds nothing. If find() depends on the scan it
      // hangs here, which is the bug.
      void cb;
    },
    stopDeviceScan: () => {},
  };
}

const tests: Array<[string, () => Promise<string>]> = [
  ["node suffix parses the real wire format", async () => {
    // 7c:d5:44:25:51:1a -- the node that actually sits in the living room.
    assert(parseNodeSuffix(mfg(0x02, 0x25, 0x51, 0x1a)) === "25511a",
      "did not decode the advertised suffix");
    return "ff ff 02 25 51 1a -> 25511a";
  }],

  ["suffix pads single-digit octets", async () => {
    // 0x0e formatted without padding gives "e", which silently produces a
    // 5-character key that matches nothing in the hub's index -- a node that
    // is heard perfectly and then dropped for being unknown.
    assert(parseNodeSuffix(mfg(0x02, 0x67, 0x1b, 0x0e)) === "671b0e",
      "lost the leading zero");
    return "0x0e -> '0e', not 'e'";
  }],

  ["a guess is never returned", async () => {
    // Each of these is some OTHER device's advertisement. Returning a
    // best-effort id for any of them would report a sighting of a node that
    // may be in a different room, which is worse than reporting nothing.
    assert(parseNodeSuffix(undefined) === undefined, "undefined input");
    assert(parseNodeSuffix(null) === undefined, "null input");
    assert(parseNodeSuffix("") === undefined, "empty input");
    assert(parseNodeSuffix(Buffer.from([0x4c, 0x00, 0x02, 0x15]).toString("base64")) === undefined,
      "accepted an Apple (0x004c) advertisement");
    assert(parseNodeSuffix(mfg(0x02, 1, 2, 3).slice(0, 4)) === undefined,
      "accepted a truncated payload");
    assert(parseNodeSuffix(Buffer.from([0xff, 0xff, 0x02, 1, 2, 3, 4]).toString("base64")) === undefined,
      "accepted an over-long payload");
    return "wrong company, wrong length and junk all return undefined";
  }],

  ["an unknown payload version is refused, not guessed", async () => {
    // If the firmware ever moves the bytes around, the phone must stop
    // reporting rather than keep reporting the old offsets confidently.
    assert(parseNodeSuffix(mfg(0x03, 0x25, 0x51, 0x1a)) === undefined,
      "accepted a future payload version");
    return "version 0x03 -> undefined until the parser is taught it";
  }],

  ["the room service UUID is the exact string the firmware advertises", async () => {
    // A mismatch here does not throw. It means a backgrounded phone never
    // hears a node again, which looks identical to being out of range -- so
    // the constant is pinned by a test rather than by hoping.
    assert(OH_ROOM_SERVICE_UUID === "9ee692c8-13e4-41cf-baa0-a9a6828ff6e3",
      "OH_ROOM_SERVICE_UUID drifted from hardware/room-node/room-node.ino");
    assert(OH_ROOM_SERVICE_UUID !== RING_SERVICE, "room service collided with the ring service");
    return "pinned to room-node.ino";
  }],

  ["already connected to the phone -> found without scanning", async () => {
    const dev = fakeDevice("RING-1");
    const mgr = fakeManager({ connected: { [RING_SERVICE]: [dev] } });
    const link = new RingLink(mgr, { onGesture: () => {}, onTelemetry: () => {} });
    const found = await link.find(300);
    if (found.id !== "RING-1") throw new Error(`got ${found.id}`);
    if (mgr.calls.scanned) throw new Error("it scanned — the whole point is that it must not");
    return "connected ring found via connectedDevices(), no scan";
  }],

  ["the advertised 0xFEE7 id is checked too", async () => {
    const dev = fakeDevice("RING-2");
    const mgr = fakeManager({ connected: { [RING_SERVICE_SHORT]: [dev] } });
    const link = new RingLink(mgr, { onGesture: () => {}, onTelemetry: () => {} });
    const found = await link.find(300);
    if (found.id !== "RING-2") throw new Error(`got ${found.id}`);
    if (mgr.calls.scanned) throw new Error("it scanned");
    return "found under the short service id as well";
  }],

  ["neither retrieval finds it -> falls back to scanning", async () => {
    const mgr = fakeManager({});
    const link = new RingLink(mgr, { onGesture: () => {}, onTelemetry: () => {} });
    let threw = false;
    try {
      await link.find(300);
    } catch {
      threw = true;
    }
    if (!threw) throw new Error("a ring that is neither known nor connected must fail");
    if (!mgr.calls.scanned) throw new Error("it should still scan as the last resort");
    return "unknown ring -> scan attempted, then an honest failure";
  }],

  ["a broken native bridge degrades to scanning, it does not take connect down", async () => {
    const mgr: any = fakeManager({});
    mgr.connectedDevices = async () => { throw new Error("not implemented"); };
    mgr.devices = async () => { throw new Error("not implemented"); };
    const link = new RingLink(mgr, { onGesture: () => {}, onTelemetry: () => {} });
    let msg = "";
    try {
      await link.find(300);
    } catch (e) {
      msg = (e as Error).message;
    }
    if (!mgr.calls.scanned) throw new Error("must still fall through to a scan");
    if (!msg.includes("ring not found")) throw new Error(`unexpected error: ${msg}`);
    return "retrieval throwing -> still scans, still reports honestly";
  }],
];

async function main() {
  console.log("ring discovery tests (no radio)\n");
  let pass = 0;
  for (const [name, fn] of tests) {
    try {
      console.log(`   ok   ${await fn()}`);
      pass += 1;
    } catch (e) {
      console.log(`   FAIL ${name}: ${(e as Error).message}`);
    }
  }
  console.log(`\n  ${pass}/${tests.length} tests passed`);
  if (pass !== tests.length) process.exit(1);
}

void main();
