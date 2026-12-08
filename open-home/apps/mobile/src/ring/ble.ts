/**
 * The ring over Bluetooth, from the phone.
 *
 * WHY THE PHONE AND NOT THE PI — this changed on evidence, not preference.
 * The Pi can see the ring but only at -71 to -75 dBm, and at that signal the
 * GATT handshake does not survive: measured on the Pi, each ATT round trip took
 * 100-300 ms and the link supervision timeout fired before discovery finished.
 * A USB dongle made it worse (9 devices visible vs the built-in radio's 18, and
 * it could not hear the ring at all). The phone is inches from your hand rather
 * than metres, which removes the problem instead of working around it.
 *
 * EVERY CONSTANT HERE WAS VERIFIED AGAINST THE REAL RING (COLMI Ring 2,
 * firmware RT12CR2_1.00.00_260709) on 2026-11-25:
 *   - the UART service and both characteristics are present
 *   - the checksum is the LOW BYTE of the sum of the first 15 (modulo 256).
 *     Both reference implementations do this and both DOCUMENT it as
 *     "modulus 255", which is wrong — see services/ring-bridge/AUDIT.md
 *   - `a1 03` asks for ONE sensor snapshot without powering the PPG sensor, so
 *     the LEDs stay off. `a1 04` is the trap: it starts the "real" stream, turns
 *     the LEDs on and drains the battery in hours for a tenth of the rate
 *
 * NOT YET VERIFIED: anything in this file running on iOS. It needs a dev build
 * (react-native-ble-plx cannot run in Expo Go), and the sample rate this
 * achieves over a strong link is the one number the gesture feature depends on.
 */
import { Buffer } from "buffer";

// Explicit .ts so this module can be loaded by `node --experimental-strip-types`
// in ble.test.ts. Metro resolves it either way; Node's ESM loader does not
// resolve extensionless relative imports, and the discovery tests are worth
// more than the stylistic consistency.
import { Engine, type Gesture, type Sample } from "./gestures.ts";
import { Reading, startReading, stopReading, parseReading } from "./health.ts";

/**
 * The service UUID every openhome room node advertises.
 *
 * Not a feature flag and not cosmetic: on iOS this string is the ONLY thing
 * that lets a backgrounded app receive scan results at all. Keep it byte-
 * identical to OH_ROOM_SERVICE_UUID in hardware/room-node/room-node.ino --
 * a mismatch does not fail loudly, it just means the phone never hears a node
 * again once it is backgrounded, which is indistinguishable from being out of
 * range.
 */
export const OH_ROOM_SERVICE_UUID = "9ee692c8-13e4-41cf-baa0-a9a6828ff6e3";

/**
 * Pull a room node's id out of its manufacturer data.
 *
 * Wire format, set by room-node.ino:  ff ff | 02 | aa bb cc
 * react-native-ble-plx hands this over base64 WITH the two company-id octets
 * still on the front -- 0xFFFF, the "no registered company" id -- so byte 2 is
 * the payload version and bytes 3..5 are the last three octets of the node's
 * BLE address. Returns lowercase hex with no separators, e.g. "25511a".
 *
 * Deliberately strict: a wrong-length or wrong-version payload returns
 * undefined rather than a guess, because a guessed id would be reported to the
 * hub as a real sighting of a node that may be in another room.
 */
export function parseNodeSuffix(manufacturerData?: string | null): string | undefined {
  if (!manufacturerData) return undefined;
  let b: Buffer;
  try {
    b = Buffer.from(manufacturerData, "base64");
  } catch {
    return undefined;
  }
  if (b.length !== 6) return undefined;
  if (b[0] !== 0xff || b[1] !== 0xff) return undefined;
  if (b[2] !== 0x02) return undefined;
  return [b[3], b[4], b[5]].map((v) => v.toString(16).padStart(2, "0")).join("");
}

export const RING_SERVICE = "6e40fff0-b5a3-f393-e0a9-e50e24dcca9e";
/**
 * The 16-bit id the ring ADVERTISES, expanded to its 128-bit form. Distinct
 * from RING_SERVICE, which is the UART service it actually exposes over GATT
 * — the two differ, which is why scanning filtered on RING_SERVICE finds
 * nothing. Only used when asking the OS which peripherals are already
 * connected, where either may be the one indexed.
 */
export const RING_SERVICE_SHORT = "0000fee7-0000-1000-8000-00805f9b34fb";
export const RING_WRITE = "6e400002-b5a3-f393-e0a9-e50e24dcca9e";
export const RING_NOTIFY = "6e400003-b5a3-f393-e0a9-e50e24dcca9e";

const CMD_RAW_SENSOR = 0xa1;
const SUB_POLL_ONCE = 0x03;    // one snapshot, PPG untouched, LEDs stay OFF
const SUB_DISABLE_RAW = 0x02;  // stop the raw block on the way out
const CMD_BATTERY = 0x03;
const ACCEL_SUBTYPE = 0x03;

/** Names the Colmi family ships under. "COLMI Ring 2" is not "R02", which is
 *  how our first scanner missed it entirely. */
const NAME_HINTS = ["colmi", "r02", "r03", "r06", "r10", "ring"];

export function buildPacket(command: number, payload: number[] = []): Buffer {
  if (payload.length > 14) throw new Error("payload too long for a 16-byte packet");
  const p = Buffer.alloc(16);
  p[0] = command;
  for (let i = 0; i < payload.length; i++) p[i + 1] = payload[i];
  let sum = 0;
  for (let i = 0; i < 15; i++) sum += p[i];
  p[15] = sum & 0xff;
  return p;
}

function i16be(hi: number, lo: number): number {
  const v = (hi << 8) | lo;
  return v >= 0x8000 ? v - 0x10000 : v;
}

/** Big-endian signed 16-bit per axis, ~8192 counts per g. */
export function parseAccel(d: Buffer): [number, number, number] | null {
  if (d.length < 8 || d[0] !== CMD_RAW_SENSOR || d[1] !== ACCEL_SUBTYPE) return null;
  return [i16be(d[2], d[3]), i16be(d[4], d[5]), i16be(d[6], d[7])];
}

export function parseBattery(d: Buffer): { level: number; charging: boolean } | null {
  if (d.length < 3 || d[0] !== CMD_BATTERY) return null;
  return { level: d[1], charging: Boolean(d[2]) };
}

/**
 * The last ring we connected to.
 *
 * Remembered so a cold start can go straight to `manager.devices([id])`
 * instead of scanning — which matters because a connected ring does not
 * advertise and so cannot be scanned for at all. AsyncStorage rather than
 * memory because the point is to survive the app being killed, which is
 * exactly when the ritual of forgetting and re-pairing used to start.
 *
 * Failures are swallowed: not remembering the ring costs a scan, while
 * throwing here would break connecting entirely.
 */
const RING_ID_KEY = "openhome.ring.lastDeviceId";

async function loadRingId(): Promise<string | null> {
  try {
    // eslint-disable-next-line @typescript-eslint/no-require-imports
    const AS = require("@react-native-async-storage/async-storage").default;
    return await AS.getItem(RING_ID_KEY);
  } catch {
    return null;
  }
}

async function saveRingId(id: string): Promise<void> {
  try {
    // eslint-disable-next-line @typescript-eslint/no-require-imports
    const AS = require("@react-native-async-storage/async-storage").default;
    await AS.setItem(RING_ID_KEY, id);
  } catch {
    /* a forgotten id costs one scan, nothing more */
  }
}

export interface RingTelemetry {
  battery?: number;
  charging?: boolean;
  rssi?: number;
  /** samples per second actually achieved — the number that decides the feature */
  hz?: number;
  connected: boolean;
}

export interface RingCallbacks {
  onGesture: (g: Gesture) => void;
  onTelemetry: (t: RingTelemetry) => void;
  onLog?: (line: string) => void;
  /**
   * Every accelerometer sample, raw, BEFORE the engine sees it.
   *
   * This is the recorder's tap-off point and the reason tuning can work at
   * all. Recording the engine's OUTPUT would be recording the thing under
   * test; recording its input lets a clip be replayed through any candidate
   * threshold set offline.
   *
   * It must be the same `t` the engine is fed, not a fresh Date.now() taken
   * downstream. The ring reports x/y/z only — no device clock, no sequence
   * number — so this arrival timestamp IS the detector's notion of time, and a
   * recording that used any other clock would tune against a signal the engine
   * never sees.
   */
  onSample?: (s: Sample) => void;
}

/**
 * Drives one ring. Deliberately dependency-injected with the ble-plx manager
 * rather than importing it, so this module can be unit tested with a fake and
 * so the app does not pay for the native module until the ring screen is used.
 */
export class RingLink {
  private cfg: RingCallbacks;
  private manager: any;
  private device: any = null;
  private engine: Engine;
  private sub: any = null;
  private polling = false;
  private sampleTimes: number[] = [];
  private sampleCount = 0;
  private sampleWaiters = new Set<() => void>();
  private stopped = false;
  /** Fires when iOS drops the link. Without this nothing noticed a drop. */
  private disconnectSub: any = null;
  private retry: any = null;
  private retryDelay = 0;
  /* A PPG measurement and the accelerometer poll cannot overlap: the ring
     serves exactly ONE command at a time, and holding two in flight collapsed
     throughput from 6.5 Hz to 0.8 when it was measured. So the poll loop
     yields while a reading is in flight rather than racing it. */
  private measuring = false;
  private scanning = false;
  private readingWaiters = new Set<(v: { kind: number; value: number | null; error: number }) => void>();

  constructor(manager: any, cfg: RingCallbacks) {
    this.manager = manager;
    this.cfg = cfg;
    this.engine = new Engine((g) => this.cfg.onGesture(g));
  }

  private log(line: string): void {
    this.cfg.onLog?.(line);
  }

  /**
   * Find the ring — WITHOUT scanning first, if we possibly can.
   *
   * THE BUG THIS FIXES, which cost a "forget the device and re-pair it in iOS
   * Settings" ritual every single time:
   *
   * A BLE peripheral that is ALREADY CONNECTED does not advertise. Scanning is
   * how you hear advertisements. So the moment the ring was connected — to iOS
   * itself because it had been paired in Settings, to another app, or still
   * held by our own previous session — `startDeviceScan` could never see it,
   * `find()` ran its full 20 s and threw "ring not found", and the only way
   * out was to make it start advertising again by forgetting it. The app was
   * looking for a shout from something that was already in the room.
   *
   * CoreBluetooth has two retrieval calls for exactly this, and ble-plx
   * exposes both. They are not scans and return immediately:
   *   manager.devices([id])              -> retrievePeripherals(withIdentifiers:)
   *   manager.connectedDevices([svc])    -> retrieveConnectedPeripherals(withServices:)
   *
   * Order matters: remembered id, then system-connected, then scan. Scanning
   * is last because it is the only one that cannot find a connected ring, and
   * the slowest.
   */
  /**
   * Listen for the room nodes and report how loud each one is.
   *
   * iOS NEVER hands an app a BLE MAC. `device.id` is a CoreBluetooth UUID that
   * is private to this phone and this install, while the hub keys its beacons
   * by MAC, so the two can never be joined on id. The only stable join is the
   * ADVERTISED NAME, which is why this returns names and leaves resolution to
   * the caller, who holds the hub's beacon list.
   *
   * Strongest sample per name, not the last one seen: advertisements land every
   * ~300 ms and RSSI swings about 10 dBm at rest, so "the last packet" is close
   * to a coin flip. The hub smooths with an EMA afterwards, but handing it the
   * max of a short window costs nothing and removes the worst jitter before it
   * can ever reach the hysteresis.
   *
   * Scanning is skipped outright while a measurement is in flight. The ring
   * serves one command at a time, and the accelerometer stream has already been
   * measured collapsing from 6.5 Hz to 0.8 when two things talked at once.
   */
  /**
   * Range the room nodes.
   *
   * TWO MODES, AND THE DIFFERENCE IS NOT AN OPTIMISATION.
   *
   * `filtered` passes OH_ROOM_SERVICE_UUID to startDeviceScan. iOS only hands
   * a BACKGROUNDED app scan results for peripherals advertising a service it
   * named up front; scan with null, as this did, and the callback simply stops
   * firing the moment the app leaves the foreground. Nothing errors. Measured
   * 2026-12-08: ring state posted by this same loop was ONE SECOND old while
   * room presence had expired entirely with nothing reported for over fifteen
   * minutes. Notifications from an already-connected peripheral are exempt from
   * the restriction and scanning is not, so the ring looked perfectly healthy
   * while location went dark -- two mechanisms, one of them switched off.
   *
   * Unfiltered is still the better scan when we are allowed it, because third
   * party beacons (the X10) advertise no service of ours and are invisible to
   * the filtered one. So: foreground scans wide, background scans narrow.
   *
   * IDENTITY COMES OUT OF THE MANUFACTURER DATA, NOT THE NAME. iOS reduces the
   * advertisement dictionary it gives a backgrounded app and the Complete Local
   * Name is the first thing to go -- and the firmware moved the name into the
   * scan response anyway, because a 128-bit service UUID plus a name does not
   * fit in one 31-octet advertisement. The nodes put three octets of their BLE
   * address in manufacturer data instead, which does survive. The name is kept
   * as a fallback so an un-reflashed node still works from the foreground.
   */
  async scanBeacons(
    ms = 4000,
    opts: { prefix?: string; names?: string[]; filtered?: boolean } = {},
  ): Promise<Array<{ name: string; rssi: number; suffix?: string }>> {
    if (this.scanning || this.measuring) return [];
    const prefix = (opts.prefix ?? "oh-node-").toLowerCase();
    const want = new Set((opts.names ?? []).map((n) => n.toLowerCase()));
    const filtered = opts.filtered === true;
    this.scanning = true;
    const best = new Map<string, { name: string; rssi: number; suffix?: string }>();
    try {
      await new Promise<void>((resolve) => {
        let settled = false;
        const done = () => {
          if (settled) return;
          settled = true;
          try {
            this.manager.stopDeviceScan();
          } catch {}
          resolve();
        };
        const timer = setTimeout(done, ms);
        try {
          this.manager.startDeviceScan(
            filtered ? [OH_ROOM_SERVICE_UUID] : null,
            // Duplicates are the measurement. One advertisement per peripheral
            // per scan gives one RSSI sample, and a single RSSI sample is noise
            // (+/-10 dBm at rest) rather than a distance.
            { allowDuplicates: true },
            (err: any, dev: any) => {
              if (err) {
                clearTimeout(timer);
                done();
                return;
              }
              const rssi = Number(dev?.rssi);
              if (!Number.isFinite(rssi)) return;
              const name: string = String(dev?.name ?? dev?.localName ?? "");
              const suffix = parseNodeSuffix(dev?.manufacturerData);
              // A filtered scan has already proved this is one of ours, so a
              // nameless advertisement is expected there and must not be
              // dropped. An unfiltered scan sees the whole room and still has
              // to decide, so it keeps the old name test.
              if (!suffix) {
                if (!name) return;
                const lower = name.toLowerCase();
                if (!filtered && !(lower.startsWith(prefix) || want.has(lower))) return;
              }
              // Key on the stable thing. Keying on the name would merge two
              // nodes whose names iOS declined to send.
              const key = suffix ?? name;
              const cur = best.get(key);
              if (!cur || rssi > cur.rssi) best.set(key, { name, rssi, suffix });
            },
          );
        } catch {
          clearTimeout(timer);
          done();
        }
      });
    } finally {
      this.scanning = false;
    }
    return [...best.values()];
  }

  async find(timeoutMs = 20000): Promise<any> {
    const known = await this.retrieveKnown();
    if (known) return known;

    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        this.manager.stopDeviceScan();
        reject(
          new Error(
            "ring not found. It is not advertising and not already connected — " +
              "is it on the charger, or held by another device?",
          ),
        );
      }, timeoutMs);

      // Scanning WITHOUT a UUID filter on purpose: the ring advertises the
      // short 0xFEE7 id, not its 128-bit UART service, so filtering on the
      // service we actually want finds nothing. That cost us an hour.
      this.manager.startDeviceScan(null, null, (err: any, dev: any) => {
        if (err) {
          clearTimeout(timer);
          this.manager.stopDeviceScan();
          reject(err);
          return;
        }
        const name: string = (dev?.name ?? dev?.localName ?? "").toLowerCase();
        const hit =
          (dev?.serviceUUIDs ?? []).some((u: string) => u.toLowerCase() === RING_SERVICE) ||
          NAME_HINTS.some((h) => name.includes(h));
        if (hit) {
          clearTimeout(timer);
          this.manager.stopDeviceScan();
          this.log(`found ${dev.name ?? "(unnamed)"} at ${dev.rssi} dBm`);
          resolve(dev);
        }
      });
    });
  }

  /**
   * The ring without scanning: by remembered id, then by "already connected to
   * this phone". Returns null if neither finds it, so the caller can scan.
   *
   * Every call is wrapped: these are native bridges, and an older ble-plx or a
   * platform that does not implement one of them must degrade to scanning
   * rather than take the whole connect path down with it.
   */
  private async retrieveKnown(): Promise<any | null> {
    const id = await loadRingId();
    if (id) {
      try {
        const [d] = (await this.manager.devices([id])) ?? [];
        if (d) {
          this.log(`known ring ${id.slice(0, 8)}… — no scan needed`);
          return d;
        }
      } catch (e) {
        this.log(`devices() unavailable: ${(e as Error).message}`);
      }
    }
    // Both UUIDs: the 128-bit UART service is what the ring actually exposes,
    // but 0xFEE7 is what it advertises and some stacks index on that.
    for (const svc of [RING_SERVICE, RING_SERVICE_SHORT]) {
      try {
        const list = (await this.manager.connectedDevices([svc])) ?? [];
        if (list.length) {
          this.log(`ring already connected to this phone — no scan needed`);
          return list[0];
        }
      } catch (e) {
        this.log(`connectedDevices() unavailable: ${(e as Error).message}`);
      }
    }
    return null;
  }

  /**
   * Climb back onto the ring after a drop. Backs off 2s → 30s so a ring that
   * is genuinely off (charging, out of range) does not spin the radio flat,
   * and keeps trying forever so you never have to re-pair by hand.
   */
  private scheduleReconnect(): void {
    if (this.stopped || this.retry) return;
    this.retryDelay = this.retryDelay ? Math.min(this.retryDelay * 2, 30000) : 2000;
    const wait = this.retryDelay;
    this.retry = setTimeout(async () => {
      this.retry = null;
      if (this.stopped) return;
      try {
        await this.connect();
      } catch (e) {
        this.log(`reconnect failed: ${(e as Error).message} — retrying`);
        this.scheduleReconnect();
      }
    }, wait);
    this.log(`reconnecting in ${Math.round(wait / 1000)}s`);
  }

  async connect(dev?: any): Promise<void> {
    const target = dev ?? (await this.find());
    // A peripheral retrieved via devices()/connectedDevices() may already hold
    // a live session — connecting again throws on some stacks. Reuse it.
    let already = false;
    try {
      already = await target.isConnected();
    } catch {
      /* not all paths implement it; assume not and connect */
    }
    this.device = already ? target : await target.connect({ requestMTU: 185 });
    if (already) this.log("reusing the existing connection");
    // iOS will not bond unless asked, which is what we want: on the Pi, BlueZ
    // offering to bond is what the ring rejected with "invalid parameters",
    // killing every connection until we disabled it.
    this.device = await this.device.discoverAllServicesAndCharacteristics();
    this.log("connected");
    // Remember it only once the link is proven, so a half-failed attempt does
    // not leave an id that sends every future cold start down a dead path.
    if (this.device?.id) void saveRingId(this.device.id);
    this.retryDelay = 0;
    this.cfg.onTelemetry({ connected: true, rssi: target.rssi ?? undefined });

    // Nothing used to watch for a dropped link. iOS would disconnect on sleep
    // or range, this object kept believing it was connected, and the only way
    // back was forgetting the ring in Bluetooth settings and re-pairing.
    // Now we hear the drop and climb back on our own.
    this.disconnectSub?.remove?.();
    this.disconnectSub = this.device.onDisconnected?.((err: any) => {
      if (this.stopped) return;
      this.log(`link dropped${err ? `: ${err.message ?? err}` : ""} — reconnecting`);
      this.cfg.onTelemetry({ connected: false });
      this.sub?.remove?.();
      this.sub = null;
      this.device = null;
      this.scheduleReconnect();
    });

    this.sub = this.device.monitorCharacteristicForService(
      RING_SERVICE,
      RING_NOTIFY,
      (err: any, ch: any) => {
        if (err || !ch?.value) return;
        const d = Buffer.from(ch.value, "base64");

        // Real-time health reply (0x69). Checked before the accelerometer so
        // a reading is never mistaken for a sample.
        const rr = parseReading(new Uint8Array(d));
        if (rr) {
          for (const w of [...this.readingWaiters]) w(rr);
          return;
        }
        const bat = parseBattery(d);
        if (bat) {
          this.cfg.onTelemetry({ connected: true, battery: bat.level, charging: bat.charging });
          return;
        }
        const a = parseAccel(d);
        if (a) {
          const now = Date.now() / 1000;
          this.sampleTimes.push(now);
          this.sampleCount += 1;
          for (const w of [...this.sampleWaiters]) w();
          if (this.sampleTimes.length > 100) this.sampleTimes.shift();
          const s: Sample = { x: a[0], y: a[1], z: a[2], t: now };
          // Recorder first, so a clip holds exactly what the engine was given
          // even if the engine throws on this sample.
          this.cfg.onSample?.(s);
          this.engine.feed(s);
        }
      },
    );

    await this.write(buildPacket(CMD_BATTERY));
  }

  /**
   * Take one real-time reading and stop.
   *
   * THE PPG IS EXPENSIVE. Starting it powers the sensor LEDs and drains the
   * ring in hours rather than days -- the same trap as `a1 04` on the
   * accelerometer path. So this is strictly one-shot: start, wait for a
   * value, stop in a finally block so an exception or a timeout can never
   * leave the LEDs burning.
   */
  async measureHealth(kind: number, timeoutMs = 30000): Promise<number | null> {
    if (!this.device || this.measuring) return null;
    this.measuring = true;
    let waiter: ((v: any) => void) | null = null;
    /* Why a timeout needs a reason attached. This used to return a bare null,
       so "the ring refused", "the ring reported it could not read", "it was
       still sending zeros when the clock ran out" and "nothing arrived at all"
       were one indistinguishable outcome - and they have four different fixes.
       SpO2 went 116 minutes without a single reading while HR landed on every
       cycle, and no log anywhere said why. */
    let seen = 0;
    let lastErr: number | null = null;
    let lastVal: number | null = null;
    try {
      const got = new Promise<number | null>((resolve) => {
        const deadline = setTimeout(() => {
          if (waiter) this.readingWaiters.delete(waiter);
          this.log(
            `measure ${kind}: nothing usable in ${Math.round(timeoutMs / 1000)}s ` +
              (seen === 0
                ? "- the ring sent no reply of this kind at all"
                : `- ${seen} repl${seen === 1 ? "y" : "ies"}, last error=${lastErr} value=${lastVal}`),
          );
          resolve(null);
        }, timeoutMs);
        waiter = (v: { kind: number; value: number | null; error: number }) => {
          if (v.kind !== kind) return;          // a different reading type
          seen += 1;
          lastErr = v.error;
          lastVal = v.value;
          if (v.error !== 0) return;            // ring says it could not read
          if (v.value === null || v.value === 0) return;  // 0 is "not yet", not a value
          clearTimeout(deadline);
          this.readingWaiters.delete(waiter!);
          resolve(v.value);
        };
        this.readingWaiters.add(waiter);
      });
      await this.write(Buffer.from(startReading(kind as any)));
      return await got;
    } catch (e) {
      this.log(`measure ${kind} failed: ${(e as Error).message}`);
      return null;
    } finally {
      if (waiter) this.readingWaiters.delete(waiter);
      try { await this.write(Buffer.from(stopReading(kind as any))); }
      catch { /* stopping is best-effort; the next connect resets the ring */ }
      this.measuring = false;
    }
  }

  /** Heart rate, then SpO2 — sequentially, never together. */
  /* Separate budgets, because these are not the same measurement. Heart rate
     comes off a peak counter and lands in a few seconds. SpO2 is a ratio of
     two wavelengths and needs several clean pulse cycles, so the ring streams
     zeros - "asked, not finished" - until it has them. A single 30 s budget
     generous for HR is simply too short for SpO2, and the cost of being wrong
     is asymmetric: an over-long budget wastes battery on one cycle, while an
     over-short one yields nothing, forever, silently. */
  async measureVitals(): Promise<{ hr: number | null; spo2: number | null }> {
    const hr = await this.measureHealth(Reading.HEART_RATE, 30000);
    // The ring serves one command at a time; give it room to finish stopping
    // before the next start, or the start races the stop it was sent after.
    await new Promise((r) => setTimeout(r, 1500));
    const spo2 = await this.measureHealth(Reading.SPO2, 75000);
    return { hr, spo2 };
  }

  private async write(p: Buffer): Promise<void> {
    if (!this.device) throw new Error("not connected");
    await this.device.writeCharacteristicWithoutResponseForService(
      RING_SERVICE,
      RING_WRITE,
      p.toString("base64"),
    );
  }

  /**
   * Poll `a1 03` in a loop. This is the whole data path: one snapshot per
   * request, PPG untouched, LEDs off. The achieved rate is reported because it
   * is the number that decides whether a double tap is detectable — our own
   * harness measured 12 Hz catching one 10% of the time and 50 Hz every time.
   */
  async startPolling(intervalMs = 0): Promise<void> {
    if (this.polling) return;
    this.polling = true;
    this.stopped = false;
    let lastReport = 0;
    let lastRssi = 0;
    while (this.polling && !this.stopped) {
      if (this.measuring) {
        // Yield the radio. One command at a time, measured.
        await new Promise((r) => setTimeout(r, 120));
        continue;
      }
      const before = this.sampleCount;
      try {
        await this.write(buildPacket(CMD_RAW_SENSOR, [SUB_POLL_ONCE]));
      } catch (e) {
        this.log(`poll write failed: ${(e as Error).message}`);
        break;
      }
      // Wait for THIS request's reply rather than sleeping a guess.
      //
      // Measured against the real ring: it serves exactly one command at a
      // time, and holding even two requests in flight collapses throughput
      // from 6.5 Hz to 0.8. So pipelining is out and the rate is the round
      // trip -- which means a fixed sleep on top of it is pure loss. A 10 ms
      // guess either wastes time the link did not need or queues behind a
      // reply that has not arrived.
      //
      // Also measured: when the ring is MOVING, unique samples equal
      // delivered samples. The duplicates in every old recording were a
      // stationary ring reading the same quantised value, not a stale
      // register. So every bit of delivered rate recovered here is real data,
      // and the sensor was never the bottleneck.
      await this.waitForSample(before, 400);
      // Let the engine close a trailing burst even when samples stop.
      this.engine.tick(Date.now() / 1000);

      const now = Date.now();
      if (now - lastReport > 2000 && this.sampleTimes.length > 5) {
        lastReport = now;
        const span = this.sampleTimes[this.sampleTimes.length - 1] - this.sampleTimes[0];
        if (span > 0) {
          this.cfg.onTelemetry({
            connected: true,
            hz: Math.round(((this.sampleTimes.length - 1) / span) * 10) / 10,
          });
        }
      }

      /* Live RSSI. This field has been plumbed end to end - telemetry type,
         hub, archive, both dashboards - and null the entire time, because it
         was only ever set from the advertisement that found the ring. The
         moment find() started preferring retrieveKnown() to a scan, which is
         the fast path and the usual one, there was no advertisement left to
         read it from.

         Every 30 s, not every tick: readRSSI is a round trip on a link that
         serves one thing at a time, and the accelerometer stream is the thing
         that must not be starved. Skipped outright during a measurement. */
      if (now - lastRssi > 30000 && this.device && !this.measuring) {
        lastRssi = now;
        try {
          const d2 = await this.device.readRSSI();
          const v = Number(d2?.rssi);
          if (Number.isFinite(v)) this.cfg.onTelemetry({ connected: true, rssi: v });
        } catch {
          /* best effort: a failed read says nothing about the link, and the
             next tick will try again. */
        }
      }
      if (intervalMs > 0) await new Promise((r) => setTimeout(r, intervalMs));
    }
    this.polling = false;
  }

  /** Resolve when a new sample lands, or after `timeoutMs` so a dropped reply
   *  cannot wedge the loop forever. */
  private waitForSample(before: number, timeoutMs: number): Promise<void> {
    if (this.sampleCount > before) return Promise.resolve();
    return new Promise((resolve) => {
      let done = false;
      const finish = () => {
        if (done) return;
        done = true;
        this.sampleWaiters.delete(finish);
        clearTimeout(timer);
        resolve();
      };
      const timer = setTimeout(finish, timeoutMs);
      this.sampleWaiters.add(finish);
    });
  }

  async stop(): Promise<void> {
    this.stopped = true;
    this.polling = false;
    // Deliberate teardown: stop listening for the drop and cancel any pending
    // reconnect, or we would fight the user and climb straight back on.
    if (this.retry) {
      clearTimeout(this.retry);
      this.retry = null;
    }
    try {
      this.disconnectSub?.remove?.();
    } catch {
      /* no listener */
    }
    this.disconnectSub = null;
    try {
      // Turn the raw block off explicitly, or the LEDs can be left on.
      await this.write(buildPacket(CMD_RAW_SENSOR, [SUB_DISABLE_RAW]));
    } catch {
      /* already gone */
    }
    try {
      this.sub?.remove();
    } catch {
      /* no subscription */
    }
    try {
      await this.device?.cancelConnection();
    } catch {
      /* already disconnected */
    }
    this.device = null;
    this.cfg.onTelemetry({ connected: false });
    this.log("disconnected");
  }
}
