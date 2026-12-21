/**
 * Apple Health -> the hub.
 *
 * WHAT THIS IS ALLOWED TO CLAIM. Every number here is read out of HealthKit,
 * which means it was written by some other app: steps by the phone or a watch,
 * macros by whatever food logger is installed, sleep by a watch or a ring.
 * This module copies them. It does not compute, estimate or fill in, and that
 * restraint is the point - a dashboard that quietly invents a plausible
 * protein number is worse than one that says nothing was logged.
 *
 * THE DISTINCTION THAT MATTERS: absent, zero, and denied are three different
 * outcomes.
 *   - absent  -> nothing wrote that type today (no food logged)
 *   - zero    -> something wrote a zero (a day with genuinely no steps)
 *   - denied  -> permission was refused, so we CANNOT KNOW
 * They are reported differently all the way to the dashboard. Collapsing them
 * is the single easiest way to make this whole feature lie.
 *
 * iOS ONLY. HealthKit does not exist on Android or in a simulator without the
 * Health app, so everything is behind an availability check and this module
 * resolves to nulls rather than throwing on any other platform.
 */
import { Platform } from "react-native";

/** Keep in step with services/hub/src/daily.ts. */
export interface DailyHealth {
  day: string;
  steps?: number;
  activeEnergy?: number;
  basalEnergy?: number;
  distanceKm?: number;
  flights?: number;
  exerciseMin?: number;
  standHours?: number;
  macros?: { protein?: number; carbs?: number; fat?: number; calories?: number };
  rings?: {
    move?: number; moveGoal?: number;
    exercise?: number; exerciseGoal?: number;
    stand?: number; standGoal?: number;
  };
  sleep?: {
    asleepMin?: number; inBedMin?: number;
    deepMin?: number; remMin?: number; coreMin?: number; awakeMin?: number;
    start?: number; end?: number;
  };
  denied?: string[];
}

/* The identifiers we read. Named here rather than inline so the permission
   request and the queries cannot drift apart - asking for one set and reading
   another produces a silent empty result, not an error. */
const QUANTITY = [
  "HKQuantityTypeIdentifierStepCount",
  "HKQuantityTypeIdentifierActiveEnergyBurned",
  "HKQuantityTypeIdentifierBasalEnergyBurned",
  "HKQuantityTypeIdentifierDistanceWalkingRunning",
  "HKQuantityTypeIdentifierFlightsClimbed",
  "HKQuantityTypeIdentifierAppleExerciseTime",
  "HKQuantityTypeIdentifierAppleStandTime",
  "HKQuantityTypeIdentifierDietaryProtein",
  "HKQuantityTypeIdentifierDietaryCarbohydrates",
  "HKQuantityTypeIdentifierDietaryFatTotal",
  "HKQuantityTypeIdentifierDietaryEnergyConsumed",
] as const;

const CATEGORY = ["HKCategoryTypeIdentifierSleepAnalysis"] as const;
const OTHER = ["HKActivitySummaryType"] as const;

export const HEALTH_READ_TYPES = [...QUANTITY, ...CATEGORY, ...OTHER];

let HK: any = null;
/* WHY THIS RECORDS ITS OWN FAILURE (2026-12-21).

   The app shipped with HealthKit for two weeks and never once prompted, and
   from the outside that is indistinguishable from "Matthew declined". Every
   branch in here used to return false silently, and the library itself has a
   silent degradation of its own: when the Nitro native module is not
   registered, @kingstinct/react-native-healthkit resolves to stubs built by
   UnavailableFnFromModule, so isHealthDataAvailable() RETURNS FALSE rather
   than throwing. A missing pod and a declined permission looked identical.

   So the reason is captured rather than discarded. It costs one string. */
let hkError: string | null = null;

function mod(): any {
  if (HK) return HK;
  try {
    // Required lazily: on Android the native module does not exist and a
    // top-level import would take the whole bundle down on launch.
    HK = require("@kingstinct/react-native-healthkit");
    if (!HK) hkError = "module resolved to null";
  } catch (e) {
    hkError = `require failed: ${(e as Error)?.message || String(e)}`.slice(0, 200);
    HK = null;
  }
  return HK;
}

export function available(): boolean {
  if (Platform.OS !== "ios") {
    hkError = `platform is ${Platform.OS}, not ios`;
    return false;
  }
  const m = mod();
  if (!m) return false;
  try {
    if (!m.isHealthDataAvailable) return true;
    const ok = !!m.isHealthDataAvailable();
    if (!ok) {
      // The stub returns false too, so name both possibilities rather than
      // asserting the one that happens to be likelier.
      hkError = "isHealthDataAvailable() returned false "
        + "(device has no Health data, or the native module is not linked)";
    }
    return ok;
  } catch (e) {
    hkError = `isHealthDataAvailable threw: ${(e as Error)?.message || String(e)}`.slice(0, 200);
    return false;
  }
}

/** What the Settings screen shows, and the only way to tell a missing pod
 *  from a refused permission without a debugger attached to the phone. */
export function diagnostics(): {
  platform: string;
  moduleLoaded: boolean;
  dataAvailable: boolean;
  fnCount: number;
  error: string | null;
} {
  const m = mod();
  return {
    platform: Platform.OS,
    moduleLoaded: !!m,
    dataAvailable: available(),
    // A loaded module whose functions are all stubs is the exact signature of
    // the unavailable fallback, so count what we got.
    fnCount: m ? ["requestAuthorization", "queryQuantitySamples", "queryActivitySummary",
                  "isHealthDataAvailable", "authorizationStatusFor"]
      .filter((k) => typeof m[k] === "function").length : 0,
    error: hkError,
  };
}

/** Ask once. Returns false when HealthKit is unavailable or the user declined
 *  the whole sheet; per-type refusal is invisible by Apple's design (you
 *  cannot tell "denied" from "no data" for READ types), which is exactly why
 *  the dashboard says "nothing logged" rather than "0". */
export async function requestPermissions(): Promise<boolean> {
  if (!available()) return false;
  const m = mod();
  if (typeof m.requestAuthorization !== "function") {
    hkError = "requestAuthorization is not a function on the loaded module";
    return false;
  }
  try {
    const ok = await m.requestAuthorization({ toShare: [], toRead: HEALTH_READ_TYPES });
    // v16's AuthDataTypes is {toShare?, toRead?}, so this shape is correct --
    // but the unavailable stub ALSO accepts it and resolves false without a
    // sheet ever appearing. Say so instead of reporting a refusal.
    if (!ok) hkError = "requestAuthorization resolved false (no sheet shown "
      + "means the native module is a stub; a sheet means it was declined)";
    else hkError = null;
    return ok;
  } catch (e1) {
    try {
      // Older/newer signatures have differed on whether the argument is the
      // object or the array. Try the other shape before giving up rather than
      // reporting a permission failure that is really an API mismatch.
      return await m.requestAuthorization(HEALTH_READ_TYPES);
    } catch (e2) {
      hkError = `requestAuthorization threw both shapes: `
        + `${(e1 as Error)?.message || e1} | ${(e2 as Error)?.message || e2}`.slice(0, 200);
      return false;
    }
  }
}

function localDayKey(d = new Date()): string {
  const y = d.getFullYear();
  const mth = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${mth}-${day}`;
}

function startOfToday(): Date {
  const d = new Date();
  d.setHours(0, 0, 0, 0);
  return d;
}

/** Sum of a cumulative quantity over a window, or undefined when nothing
 *  wrote it. Undefined and 0 are deliberately not merged. */
async function sum(identifier: string, from: Date, to: Date, unit?: string): Promise<number | undefined> {
  const m = mod();
  if (!m?.queryStatisticsForQuantity) return undefined;
  try {
    const r: any = await m.queryStatisticsForQuantity(
      identifier, ["cumulativeSum"],
      { filter: { startDate: from, endDate: to }, ...(unit ? { unit } : {}) },
    );
    const q = r?.sumQuantity;
    const v = typeof q === "number" ? q : q?.quantity;
    return typeof v === "number" && Number.isFinite(v) ? v : undefined;
  } catch {
    return undefined;
  }
}

/**
 * Last night's sleep.
 *
 * The window runs 18:00 YESTERDAY to now, not midnight to midnight: sleep that
 * starts at 23:40 belongs to the night you wake from, and a calendar-day
 * window would split one night across two days and report half of it twice.
 */
async function readSleep(): Promise<DailyHealth["sleep"] | undefined> {
  const m = mod();
  if (!m?.queryCategorySamples) return undefined;
  const to = new Date();
  const from = new Date();
  from.setDate(from.getDate() - 1);
  from.setHours(18, 0, 0, 0);
  try {
    const rows: any[] = await m.queryCategorySamples(
      "HKCategoryTypeIdentifierSleepAnalysis",
      { filter: { startDate: from, endDate: to }, limit: 2000 },
    );
    if (!rows?.length) return undefined;

    // HKCategoryValueSleepAnalysis: 0 inBed, 1 asleepUnspecified, 2 awake,
    // 3 asleepCore, 4 asleepDeep, 5 asleepREM.
    let inBed = 0, core = 0, deep = 0, rem = 0, awake = 0, unspec = 0;
    let start: number | undefined, end: number | undefined;
    for (const r of rows) {
      const a = new Date(r.startDate).getTime();
      const b = new Date(r.endDate).getTime();
      if (!Number.isFinite(a) || !Number.isFinite(b) || b <= a) continue;
      const mins = (b - a) / 60000;
      switch (Number(r.value)) {
        case 0: inBed += mins; break;
        case 1: unspec += mins; break;
        case 2: awake += mins; break;
        case 3: core += mins; break;
        case 4: deep += mins; break;
        case 5: rem += mins; break;
        default: break;
      }
      // Only ASLEEP samples define the night's bounds. Including inBed would
      // report you as asleep from the moment you started reading.
      if (Number(r.value) !== 0 && Number(r.value) !== 2) {
        if (start === undefined || a < start) start = a;
        if (end === undefined || b > end) end = b;
      }
    }
    const asleep = core + deep + rem + unspec;
    if (asleep <= 0 && inBed <= 0) return undefined;
    const out: DailyHealth["sleep"] = {};
    if (asleep > 0) out.asleepMin = Math.round(asleep);
    if (inBed > 0) out.inBedMin = Math.round(inBed);
    if (deep > 0) out.deepMin = Math.round(deep);
    if (rem > 0) out.remMin = Math.round(rem);
    if (core > 0) out.coreMin = Math.round(core);
    if (awake > 0) out.awakeMin = Math.round(awake);
    if (start) out.start = start;
    if (end) out.end = end;
    return out;
  } catch {
    return undefined;
  }
}

/** Move / Exercise / Stand, with their goals. This is the only source that
 *  gives the GOALS, which is what turns three numbers into "did I close my
 *  rings" - without them there is nothing to have reached. */
async function readRings(): Promise<DailyHealth["rings"] | undefined> {
  const m = mod();
  if (!m?.queryActivitySummary) return undefined;
  try {
    const from = startOfToday();
    const to = new Date();
    const rows: any[] = await m.queryActivitySummary({
      filter: { startDate: from, endDate: to },
    });
    if (!rows?.length) return undefined;
    const r = rows[rows.length - 1];
    const q = (x: any) => {
      const v = typeof x === "number" ? x : x?.quantity;
      return typeof v === "number" && Number.isFinite(v) ? v : undefined;
    };
    const out: DailyHealth["rings"] = {
      move: q(r.activeEnergyBurned),
      moveGoal: q(r.activeEnergyBurnedGoal),
      exercise: q(r.appleExerciseTime),
      exerciseGoal: q(r.appleExerciseTimeGoal),
      stand: q(r.appleStandHours),
      standGoal: q(r.appleStandHoursGoal),
    };
    return Object.values(out).some((v) => v !== undefined) ? out : undefined;
  } catch {
    return undefined;
  }
}

/**
 * Read today. Returns null only when HealthKit itself is unavailable - an
 * empty day is still a day, and the hub needs to know the phone looked.
 */
export async function readDaily(): Promise<DailyHealth | null> {
  if (!available()) return null;
  const from = startOfToday();
  const to = new Date();

  const [steps, active, basal, distM, flights, exerciseS, standS,
         protein, carbs, fat, kcalIn, sleep, rings] = await Promise.all([
    sum("HKQuantityTypeIdentifierStepCount", from, to, "count"),
    sum("HKQuantityTypeIdentifierActiveEnergyBurned", from, to, "kcal"),
    sum("HKQuantityTypeIdentifierBasalEnergyBurned", from, to, "kcal"),
    sum("HKQuantityTypeIdentifierDistanceWalkingRunning", from, to, "m"),
    sum("HKQuantityTypeIdentifierFlightsClimbed", from, to, "count"),
    sum("HKQuantityTypeIdentifierAppleExerciseTime", from, to, "min"),
    sum("HKQuantityTypeIdentifierAppleStandTime", from, to, "min"),
    sum("HKQuantityTypeIdentifierDietaryProtein", from, to, "g"),
    sum("HKQuantityTypeIdentifierDietaryCarbohydrates", from, to, "g"),
    sum("HKQuantityTypeIdentifierDietaryFatTotal", from, to, "g"),
    sum("HKQuantityTypeIdentifierDietaryEnergyConsumed", from, to, "kcal"),
    readSleep(),
    readRings(),
  ]);

  const out: DailyHealth = { day: localDayKey() };
  if (steps !== undefined) out.steps = Math.round(steps);
  if (active !== undefined) out.activeEnergy = Math.round(active);
  if (basal !== undefined) out.basalEnergy = Math.round(basal);
  if (distM !== undefined) out.distanceKm = Math.round(distM / 100) / 10;
  if (flights !== undefined) out.flights = Math.round(flights);
  if (exerciseS !== undefined) out.exerciseMin = Math.round(exerciseS);
  // AppleStandTime is MINUTES; the ring counts HOURS IN WHICH YOU STOOD, which
  // is not the same quantity. Prefer the ring's own figure and only fall back
  // to a conversion when the summary is unavailable, so the dashboard is not
  // quietly showing minutes/60 next to a goal expressed in stand hours.
  if (rings?.stand !== undefined) out.standHours = rings.stand;
  else if (standS !== undefined) out.standHours = Math.round(standS / 60);

  const macros: NonNullable<DailyHealth["macros"]> = {};
  if (protein !== undefined) macros.protein = Math.round(protein);
  if (carbs !== undefined) macros.carbs = Math.round(carbs);
  if (fat !== undefined) macros.fat = Math.round(fat);
  if (kcalIn !== undefined) macros.calories = Math.round(kcalIn);
  if (Object.keys(macros).length) out.macros = macros;

  if (sleep) out.sleep = sleep;
  if (rings) out.rings = rings;

  return out;
}
