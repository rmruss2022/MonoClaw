/**
 * Colmi R02 health readings: heart rate, SpO2, HRV.
 *
 * Pure protocol — packet builders and parsers, no BLE and no React, so it can
 * be unit-tested without hardware the way ble.test.ts tests the framing.
 *
 * Command set verified against the published reverse-engineering of this ring
 * family (tahnok/colmi_r02_client, colmi.puxtril.com). The framing is the same
 * 16-byte UART packet the accelerometer path already uses, with the checksum
 * as the LOW BYTE of the sum of the first 15 — see the note in ble.ts about
 * both reference implementations documenting that incorrectly as "modulus 255".
 *
 * THE COST THAT MATTERS: a real-time reading powers the PPG sensor, which
 * means the LEDs come on and the battery drains in hours rather than days.
 * This is the same trap as `a1 04` on the accelerometer path. Take a reading
 * on a schedule measured in minutes, stop it as soon as a value arrives, and
 * never leave it running.
 */

export const CMD_START_REAL_TIME = 0x69; // 105
export const CMD_STOP_REAL_TIME = 0x6a; // 106
export const CMD_BATTERY = 0x03;

/**
 * Reading types the ring accepts for a real-time measurement.
 *
 * A const object rather than a TypeScript `enum`, because the hub and the
 * test files run under `node --experimental-strip-types`, which refuses an
 * enum outright (ERR_UNSUPPORTED_TYPESCRIPT_SYNTAX) -- it erases types, it
 * does not compile constructs that emit runtime code.
 */
export const Reading = {
  HEART_RATE: 1,
  BLOOD_PRESSURE: 2,
  SPO2: 3,
  FATIGUE: 4,
  HEALTH_CHECK: 5,
  ECG: 7,
  PRESSURE: 8,
  BLOOD_SUGAR: 9,
  HRV: 10,
} as const;
export type Reading = (typeof Reading)[keyof typeof Reading];

const Action = { START: 1, PAUSE: 2, CONTINUE: 3, STOP: 4 } as const;

/** 16 bytes, checksum = low byte of the sum of the first 15. */
export function buildPacket(command: number, payload: number[] = []): Uint8Array {
  const p = new Uint8Array(16);
  p[0] = command & 0xff;
  for (let i = 0; i < payload.length && i < 14; i++) p[i + 1] = payload[i] & 0xff;
  let sum = 0;
  for (let i = 0; i < 15; i++) sum += p[i];
  p[15] = sum & 0xff;
  return p;
}

export const startReading = (r: Reading) => buildPacket(CMD_START_REAL_TIME, [r, Action.START]);
export const continueReading = (r: Reading) => buildPacket(CMD_START_REAL_TIME, [r, Action.CONTINUE]);
export const stopReading = (r: Reading) => buildPacket(CMD_STOP_REAL_TIME, [r, 0, 0]);

export interface ReadingResult {
  kind: Reading;
  value: number | null;
  /** Non-zero means the ring refused or could not measure. */
  error: number;
}

/**
 * Parse a real-time notification. Returns null when the packet is not one.
 *
 * The ring reports an error CODE in byte 2 rather than simply not answering —
 * most often because the finger moved or the ring is loose. Surfacing that as
 * `value: null` with the code intact is the point: a failed measurement must
 * not reach the chart as a number, and "no reading" is a different state from
 * "a reading of zero".
 */
export function parseReading(d: Uint8Array): ReadingResult | null {
  if (d.length < 4 || d[0] !== CMD_START_REAL_TIME) return null;
  const kind = d[1] as Reading;
  const error = d[2];
  if (error !== 0) return { kind, value: null, error };
  return { kind, value: d[3], error: 0 };
}

/** Battery percentage, or null if this is not a battery packet. */
export function parseBattery(d: Uint8Array): number | null {
  if (d.length < 3 || d[0] !== CMD_BATTERY) return null;
  return d[1];
}

/**
 * The shape posted to the hub's POST /ring/health.
 *
 * Every field optional and only sent when actually measured. The hub
 * range-checks and replies with which metrics it ACCEPTED, so a caller can
 * tell a rejected reading from a stored one instead of assuming success.
 */
export interface HealthPost {
  hr?: number;
  spo2?: number;
  hrv?: number;
  steps?: number;
  battery?: number;
  charging?: boolean;
  worn?: boolean;
}

/** Minutes between scheduled measurements. Deliberately not seconds. */
export const MEASURE_INTERVAL_MIN = 15;
/** Give up on a reading after this; the PPG must not be left powered. */
export const MEASURE_TIMEOUT_MS = 30_000;
