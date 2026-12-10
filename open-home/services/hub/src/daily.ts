/**
 * Daily health from the phone's HealthKit store.
 *
 * WHY THIS IS A SEPARATE MODULE FROM health.ts. That one is a ring buffer of
 * instantaneous ring samples - heart rate now, SpO2 now - with a retention
 * rule that says losing last Tuesday is fine. This is the opposite shape: a
 * handful of numbers per CALENDAR DAY, where the day is the key and a late
 * correction replaces an earlier value rather than appending to it. Food gets
 * logged hours after it is eaten and sleep is only scored once you wake, so
 * "today" keeps being rewritten all day. Putting that in a time series would
 * draw every correction as a new event that never happened.
 *
 * WHAT IS AND IS NOT MEASURED HERE. Every number in this file comes from
 * HealthKit, which means it comes from whatever app wrote it - steps from the
 * phone or watch, macros from a food logger, sleep from a watch or a ring.
 * The hub does not compute any of it and must never invent a missing one. A
 * day with no food logged has to render as "nothing logged", not as zero
 * grams of protein, because those are completely different facts and only one
 * of them is a reason to eat something.
 */

/** Calendar day, local to the phone, as YYYY-MM-DD. The phone sends it rather
 *  than the hub deriving it: the hub is on the same LAN but not necessarily
 *  the same timezone reasoning, and "which day is this" is the phone's
 *  question to answer since it is the device the data is about. */
export type DayKey = string;

export interface Macros {
  /** grams */
  protein?: number;
  carbs?: number;
  fat?: number;
  /** kcal consumed, as logged - NOT derived from the macros above. */
  calories?: number;
}

export interface ActivityRings {
  /** kcal */
  move?: number;
  moveGoal?: number;
  /** minutes */
  exercise?: number;
  exerciseGoal?: number;
  /** hours */
  stand?: number;
  standGoal?: number;
}

export interface Sleep {
  /** minutes actually asleep (core + deep + REM), not time in bed */
  asleepMin?: number;
  /** minutes in bed, which is a different and usually larger number */
  inBedMin?: number;
  deepMin?: number;
  remMin?: number;
  coreMin?: number;
  awakeMin?: number;
  /** epoch ms */
  start?: number;
  end?: number;
}

export interface DailyEntry {
  day: DayKey;
  /** when the phone last sent this day */
  at: number;
  steps?: number;
  /** kcal burned, active only - the number the Move ring tracks */
  activeEnergy?: number;
  /** kcal burned at rest; large, and misleading if added to active without saying so */
  basalEnergy?: number;
  distanceKm?: number;
  flights?: number;
  exerciseMin?: number;
  standHours?: number;
  macros?: Macros;
  rings?: ActivityRings;
  sleep?: Sleep;
  /** which HealthKit types the phone could NOT read, so the UI can say why a
   *  field is blank instead of implying the value is zero */
  denied?: string[];
  /** "foreground" | "background" - which kind of app run produced this write.
   *  Stored because the two have very different implications for how stale the
   *  NEXT one will be, and on the hub they are otherwise indistinguishable. */
  source?: string;
}

/* PERSISTED, unlike the vitals SERIES.
   The distinction is what the data is for. A heart-rate chart is a live view
   and losing six hours of it on a restart is survivable. A DAY is an account:
   what you ate, how you slept, whether you closed your rings. Losing that
   because a hub restarted means the day is simply gone - the phone only sends
   deltas it currently knows, and HealthKit is not going to re-tell us about
   breakfast. On 2026-12-09 a one-line deploy wiped exactly this kind of state
   and the dashboard went blank, which is how this rule got written down. */
import { readFileSync, writeFileSync, mkdirSync } from "node:fs";

const DAILY_FILE = new URL("../.data/daily-health.json", import.meta.url);
const DAILY_DIR = new URL("../.data/", import.meta.url);

/** Keep a fortnight. Enough for a weekly view and a week of context either
 *  side; past that it is a question for a real store, not for RAM. */
const CAP_DAYS = 14;
const days = new Map<DayKey, DailyEntry>();

try {
  const saved = JSON.parse(readFileSync(DAILY_FILE, "utf8"));
  if (Array.isArray(saved)) {
    for (const e of saved) if (e && typeof e.day === "string") days.set(e.day, e);
  }
} catch { /* first boot */ }

function persist(): void {
  try {
    mkdirSync(DAILY_DIR, { recursive: true });
    writeFileSync(DAILY_FILE, JSON.stringify([...days.values()]));
  } catch { /* never let an archive write break the live path */ }
}

const DAY_RE = /^\d{4}-\d{2}-\d{2}$/;

/** Bounds that reject nonsense without rejecting unusual. A person really can
 *  walk 40,000 steps; nobody logs 9,000 g of protein, and a value like that
 *  is a unit bug upstream (grams vs milligrams) rather than a big lunch. */
const BOUNDS: Record<string, [number, number]> = {
  steps: [0, 200000],
  activeEnergy: [0, 20000],
  basalEnergy: [0, 20000],
  distanceKm: [0, 500],
  flights: [0, 2000],
  exerciseMin: [0, 1440],
  standHours: [0, 24],
  protein: [0, 1500],
  carbs: [0, 3000],
  fat: [0, 1500],
  calories: [0, 30000],
  asleepMin: [0, 1440],
  inBedMin: [0, 1440],
  deepMin: [0, 1440],
  remMin: [0, 1440],
  coreMin: [0, 1440],
  awakeMin: [0, 1440],
  move: [0, 20000],
  moveGoal: [1, 20000],
  exercise: [0, 1440],
  exerciseGoal: [1, 1440],
  stand: [0, 24],
  standGoal: [1, 24],
};

function clean(key: string, v: unknown): number | undefined {
  if (typeof v !== "number" || !Number.isFinite(v)) return undefined;
  const b = BOUNDS[key];
  if (b && (v < b[0] || v > b[1])) return undefined;
  // One decimal is more precision than any of these deserve, and it stops a
  // float like 7.000000000000001 reaching the dashboard.
  return Math.round(v * 10) / 10;
}

function cleanTs(v: unknown): number | undefined {
  if (typeof v !== "number" || !Number.isFinite(v)) return undefined;
  if (v < Date.UTC(2015, 0, 1) || v > Date.now() + 36 * 3600 * 1000) return undefined;
  return v;
}

function pick<T extends object>(src: any, keys: string[]): T | undefined {
  if (!src || typeof src !== "object") return undefined;
  const out: any = {};
  let any = false;
  for (const k of keys) {
    const v = clean(k, src[k]);
    if (v !== undefined) { out[k] = v; any = true; }
  }
  return any ? (out as T) : undefined;
}

/**
 * Record (or replace) one day.
 *
 * MERGE, DO NOT REPLACE WHOLESALE. The phone may send a partial update - a
 * step count refresh every few minutes, macros only when the food app has
 * written something. A naive assignment would wipe this morning's breakfast
 * every time the step counter ticked. Only keys actually present survive into
 * the merge.
 */
export function record(p: any): DailyEntry | null {
  const day = typeof p?.day === "string" && DAY_RE.test(p.day) ? p.day : null;
  if (!day) return null;

  const prev = days.get(day);
  const next: DailyEntry = { ...(prev ?? { day, at: 0 }), day, at: Date.now() };

  for (const k of ["steps", "activeEnergy", "basalEnergy", "distanceKm",
                   "flights", "exerciseMin", "standHours"] as const) {
    const v = clean(k, p[k]);
    if (v !== undefined) (next as any)[k] = v;
  }

  const macros = pick<Macros>(p.macros, ["protein", "carbs", "fat", "calories"]);
  if (macros) next.macros = { ...(prev?.macros ?? {}), ...macros };

  const rings = pick<ActivityRings>(p.rings,
    ["move", "moveGoal", "exercise", "exerciseGoal", "stand", "standGoal"]);
  if (rings) next.rings = { ...(prev?.rings ?? {}), ...rings };

  const sleep = pick<Sleep>(p.sleep,
    ["asleepMin", "inBedMin", "deepMin", "remMin", "coreMin", "awakeMin"]);
  if (sleep || cleanTs(p?.sleep?.start) !== undefined) {
    next.sleep = { ...(prev?.sleep ?? {}), ...(sleep ?? {}) };
    const start = cleanTs(p.sleep?.start);
    const end = cleanTs(p.sleep?.end);
    if (start !== undefined) next.sleep.start = start;
    if (end !== undefined) next.sleep.end = end;
  }

  if (typeof p.source === "string") next.source = p.source.slice(0, 24);

  if (Array.isArray(p.denied)) {
    next.denied = p.denied.filter((x: unknown) => typeof x === "string").slice(0, 40);
  }

  days.set(day, next);

  // Trim by DAY KEY, sorted, not by insertion order: a late backfill of an
  // older day would otherwise evict a newer one.
  if (days.size > CAP_DAYS) {
    const sorted = [...days.keys()].sort();
    for (const k of sorted.slice(0, days.size - CAP_DAYS)) days.delete(k);
  }
  persist();
  return next;
}

export function get(day?: DayKey): DailyEntry | undefined {
  if (day) return days.get(day);
  const sorted = [...days.keys()].sort();
  return sorted.length ? days.get(sorted[sorted.length - 1]) : undefined;
}

export function recent(n = 7): DailyEntry[] {
  return [...days.keys()].sort().slice(-n).map((k) => days.get(k)!);
}

/** True when a ring has been closed. Returns undefined rather than false when
 *  either side is missing, because "not reached" and "not known" are
 *  different answers and only one of them should colour a ring red. */
export function ringClosed(value?: number, goal?: number): boolean | undefined {
  if (typeof value !== "number" || typeof goal !== "number" || goal <= 0) return undefined;
  return value >= goal;
}
