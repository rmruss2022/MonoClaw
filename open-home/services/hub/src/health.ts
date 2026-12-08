/**
 * Ring health telemetry: heart rate, SpO2, HRV, steps.
 *
 * Separate from ring.ts on purpose. That module owns a gesture state machine
 * with wake debouncing and suppression counters; health is a time series with
 * completely different retention rules, and tangling the two would mean every
 * heart-rate sample walked through logic that can fire a wake.
 *
 * Retention is a ring buffer in memory, not a database. A heart rate from
 * last Tuesday is a nice-to-have; the hub restarting and losing it must never
 * be an incident. If this needs to survive a restart later, it should become
 * a file the same way ring clips did — deliberately, not by accident.
 */

export type Metric = "hr" | "spo2" | "hrv" | "steps";

export interface Point {
  /** epoch ms */
  t: number;
  v: number;
}

export interface HealthState {
  seen: boolean;
  at: number;
  latest: Partial<Record<Metric, number>>;
  /** When each metric last actually changed, so the UI can age them out. */
  updated: Partial<Record<Metric, number>>;
  battery?: number;
  charging?: boolean;
  worn?: boolean;
}

const CAP = 720; // ~6 h at one sample per 30 s, bounded so memory cannot grow
const series: Record<Metric, Point[]> = { hr: [], spo2: [], hrv: [], steps: [] };

const state: HealthState = { seen: false, at: 0, latest: {}, updated: {} };

/** Plausibility bounds. A PPG sensor on a finger that has moved reports
 *  confident nonsense rather than an error, and a 0 bpm plotted on a chart
 *  looks exactly like a flatline. Reject rather than render. */
const BOUNDS: Record<Metric, [number, number]> = {
  hr: [25, 220],
  spo2: [70, 100],
  hrv: [5, 300],
  steps: [0, 100000],
};

export function record(metric: Metric, value: number, when = Date.now()): boolean {
  const [lo, hi] = BOUNDS[metric];
  if (!Number.isFinite(value) || value < lo || value > hi) return false;
  const buf = series[metric];
  buf.push({ t: when, v: value });
  while (buf.length > CAP) buf.shift();
  state.latest[metric] = value;
  state.updated[metric] = when;
  state.seen = true;
  state.at = when;
  return true;
}

export function patchDevice(p: { battery?: number; charging?: boolean; worn?: boolean }): void {
  if (typeof p.battery === "number") state.battery = p.battery;
  if (typeof p.charging === "boolean") state.charging = p.charging;
  if (typeof p.worn === "boolean") state.worn = p.worn;
  state.at = Date.now();
}

export function get(): HealthState & { series: Record<Metric, Point[]> } {
  return { ...state, series };
}

/** Summary stats the board wants but should not compute itself. */
export function summary(metric: Metric, windowMs = 60 * 60 * 1000) {
  const since = Date.now() - windowMs;
  const pts = series[metric].filter((p) => p.t >= since);
  if (!pts.length) return null;
  const vs = pts.map((p) => p.v).sort((a, b) => a - b);
  const mean = vs.reduce((a, b) => a + b, 0) / vs.length;
  return {
    n: vs.length,
    min: vs[0],
    max: vs[vs.length - 1],
    mean: Math.round(mean * 10) / 10,
    median: vs[Math.floor(vs.length / 2)],
  };
}
