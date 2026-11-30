/**
 * Ring gestures — a direct port of services/ring-bridge/gestures.py.
 *
 * WHY A PORT AND NOT A SECOND DESIGN
 * The phone and the Pi must agree about what a double tap is, or the same
 * knock does different things depending on which radio heard it. So this is
 * deliberately a line-by-line port rather than an idiomatic rewrite: same
 * constants, same state machine, same ordering. The Python tests were ported
 * alongside it (gestures.test.ts) so "the port is faithful" is a checked claim
 * rather than an intention.
 *
 * MUSIC MODE IS GONE (30 Nov). Removed outright, not feature-flagged. Over 23
 * hours of ordinary wear the hub logged 353 music_enter and 4280 music_volume
 * against 356 double taps — every wake also armed a roll-to-change-volume
 * window, and ordinary arm movement inside that window emitted roughly twelve
 * volume events per wake. Until a double tap is reliable there is no case for
 * a second gesture mode riding on the back of it, and keeping the dead code
 * meant reasoning about every threshold change twice. Removed from the Python
 * port in the same commit. If music returns it gets its own trigger.
 *
 * No Bluetooth in this file. It is a function of (x, y, z, t), which is what
 * makes it testable without a ring — see the test file.
 */

/** Counts per g. Logging only; the rest level is calibrated, not assumed. */
export const COUNTS_PER_G = 8192;

export type GestureKind = "tap" | "double_tap" | "triple_tap" | "hold";

export interface Sample {
  x: number;
  y: number;
  z: number;
  /** seconds, monotonic */
  t: number;
}

export interface Gesture {
  kind: GestureKind;
  at: number;
  /** hand orientation from BEFORE the gesture, when obtainable */
  orientation?: [number, number, number];
}

export interface Config {
  jolt: number;
  release: number;
  still: number;
  minGap: number;
  burstEnd: number;
  maxGap: number;
  refractory: number;
  holdTime: number;
  /**
   * The level a hold has to stay ABOVE, which is deliberately far below
   * `jolt`. See DEFAULT_CONFIG for why.
   */
  holdFloor: number;
  /** Samples allowed to dip below `holdFloor` without ending the hold. */
  holdQuiet: number;
  calibrateN: number;
  restAlpha: number;
  orientationLead: number;
  orientationMaxAge: number;
}

/** Identical to the Python defaults. Change both or neither. */
export const DEFAULT_CONFIG: Config = {
  // Thresholds are RAW COUNTS against COUNTS_PER_G = 8192, so they are
  // readable as fractions of g. The old jolt of 1200 was 0.146 g — squarely
  // inside the band of ordinary arm movement, which is why 30 minutes of wear
  // produced 48 phantom taps. 2600 counts = 0.32 g sits above normal motion
  // and below a real tap; release rises with it so the detector re-arms on a
  // genuine settle rather than on a lull.
  //
  // Both numbers are still a GUESS — reasoned from first principles, never
  // fitted to a recorded tap. That is what the recorder in the Ring tab and
  // scripts/replay-gestures.ts exist to fix: record labelled clips, replay
  // them through this exact class, and choose the thresholds that actually
  // separate this hand's taps from this hand's noise.
  jolt: 2600,
  release: 1200,
  still: 500,
  minGap: 0.05,
  burstEnd: 0.55,
  maxGap: 0.9,
  refractory: 0.4,

  // HOLD IS NOT A SUSTAINED JOLT, and treating it as one is why it never
  // fired. An accelerometer measures acceleration, not force: pressing a
  // finger against a ring and keeping it there is a *static* load, and static
  // load is invisible to it. Requiring `dev >= jolt` (0.32 g) continuously for
  // 1.4 s asked for something a real hold never produces — 0 of 6 recorded
  // holds were detected, while the 127 "holds" the hub logged during ordinary
  // wear were arm movement clearing 0.32 g for over a second.
  //
  // What a hold actually looks like, measured off six recorded clips: a
  // sustained, MODEST disturbance — mostly 600-2600 counts — lasting a second
  // or more, often with a tilt as the finger presses. So the rule is a floor
  // to stay above rather than a ceiling to clear, with a tolerance for the odd
  // sample dipping under.
  //
  // These three numbers come from a grid search over 43 labelled clips,
  // scored on what actually matters: hold AND double tap both wake Jarvis, so
  // either firing is a success, while a single tap or ordinary movement
  // firing is a failure. At floor 1000 / 0.8 s / 1 quiet sample, 12 of 26
  // intentional gestures wake with 1 false wake in 17 — against roughly 1 in
  // 26 before. Raising the floor to 1500 gives 8 of 26 with zero false wakes
  // if a stray wake ever proves worse than a missed one.
  holdTime: 0.8,
  holdFloor: 1000,
  holdQuiet: 1,
  calibrateN: 15,
  restAlpha: 0.02,
  orientationLead: 0.3,
  orientationMaxAge: 4.0,
};

export function magnitude(s: Sample): number {
  return Math.sqrt(s.x * s.x + s.y * s.y + s.z * s.z);
}

function median(xs: number[]): number {
  const a = [...xs].sort((p, q) => p - q);
  return a[Math.floor(a.length / 2)];
}

export class Engine {
  readonly cfg: Config;
  private emit: (g: Gesture) => void;
  rest: number | null = null;
  private calib: number[] = [];
  private armed = true;
  private burst: number[] = [];
  private lastReport = -1e9;
  private stillHist: Array<{ t: number; v: [number, number, number] }> = [];
  private aboveSince: number | null = null;
  private holdFired = false;
  /** Consecutive samples below `holdFloor` inside a candidate hold. */
  private quietRun = 0;

  constructor(onGesture: (g: Gesture) => void, cfg?: Partial<Config>) {
    this.emit = onGesture;
    this.cfg = { ...DEFAULT_CONFIG, ...(cfg ?? {}) };
  }

  /**
   * The pose from just before `when`, or undefined.
   *
   * Two exclusions carried over from the prior art, both learned the hard way:
   * readings AFTER the gesture began are a lie (mid-swing looks like pure
   * gravity while the wrist has already turned), and stale readings are worse
   * than none because they match confidently and wrongly.
   */
  private orientationBefore(when: number): [number, number, number] | undefined {
    const cutoff = when - this.cfg.orientationLead;
    const usable = this.stillHist.filter((h) => h.t <= cutoff);
    if (usable.length === 0) return undefined;
    if (when - usable[usable.length - 1].t > this.cfg.orientationMaxAge) return undefined;
    const recent = usable.slice(-8).map((h) => h.v);
    const n = recent.length;
    return [
      recent.reduce((a, v) => a + v[0], 0) / n,
      recent.reduce((a, v) => a + v[1], 0) / n,
      recent.reduce((a, v) => a + v[2], 0) / n,
    ];
  }

  feed(s: Sample): void {
    const mag = magnitude(s);

    if (this.rest === null) {
      this.calib.push(mag);
      if (this.calib.length >= this.cfg.calibrateN) this.rest = median(this.calib);
      return;
    }

    const dev = Math.abs(mag - this.rest);
    const quiet = dev < this.cfg.release;

    if (quiet) {
      // Track drift, but only while nothing is happening — otherwise a gesture
      // moves the reference it is being measured against.
      this.rest += this.cfg.restAlpha * (mag - this.rest);
      this.armed = true;
      // aboveSince and holdFired are NOT cleared here. `holdFloor` (1000) sits
      // BELOW `release` (1200), so a sample inside a perfectly good hold also
      // counts as quiet — clearing the run here would reset the hold clock on
      // almost every sample and a hold could never accumulate. The hold branch
      // below owns both, and ends the run via holdQuiet.
    }

    if (dev < this.cfg.still) {
      this.stillHist.push({ t: s.t, v: [s.x, s.y, s.z] });
      while (this.stillHist.length && s.t - this.stillHist[0].t > 15) this.stillHist.shift();
    }

    // Hold: a run of samples above `holdFloor`, not above `jolt`. `holdQuiet`
    // consecutive dips are tolerated inside the run, because at 9 Hz a single
    // unlucky sample would otherwise restart the clock and a hold could never
    // accumulate.
    //
    // The `burst.length <= 1` guard stays and matters more now that the floor
    // is low: without it a triple tap would satisfy the hold run before the
    // third tap landed, fire hold, and `closeBurst` would then discard the
    // burst — turning "stop talking" into "wake up".
    if (dev >= this.cfg.holdFloor) {
      if (this.aboveSince === null) this.aboveSince = s.t;
      this.quietRun = 0;
      if (
        !this.holdFired &&
        s.t - this.aboveSince >= this.cfg.holdTime &&
        this.burst.length <= 1
      ) {
        this.holdFired = true;
        this.report("hold", s.t, this.aboveSince);
        return;
      }
    } else if (this.aboveSince !== null) {
      this.quietRun += 1;
      if (this.quietRun > this.cfg.holdQuiet) {
        // The run is genuinely over. Re-arming holdFired here rather than in
        // the quiet branch is what stops one long hold reporting repeatedly.
        this.aboveSince = null;
        this.quietRun = 0;
        this.holdFired = false;
      }
    }

    if (this.burst.length) {
      const gap = s.t - this.burst[this.burst.length - 1];
      if (gap > this.cfg.burstEnd || gap > this.cfg.maxGap) this.closeBurst(s.t);
    }

    if (s.t - this.lastReport < this.cfg.refractory) return;
    if (dev < this.cfg.jolt || !this.armed) return;

    // Hysteresis: nothing counts again until it settles back inside `release`.
    this.armed = false;
    if (this.burst.length && s.t - this.burst[this.burst.length - 1] < this.cfg.minGap) {
      return; // same tap, seen twice
    }
    this.burst.push(s.t);
  }

  private closeBurst(now: number): void {
    const n = this.burst.length;
    const start = this.burst.length ? this.burst[0] : now;
    this.burst = [];
    if (n === 0 || this.holdFired) return;
    const kind: GestureKind = n === 1 ? "tap" : n === 2 ? "double_tap" : "triple_tap";
    this.report(kind, now, start);
  }

  private report(kind: GestureKind, now: number, eventStart: number): void {
    this.lastReport = now;
    this.emit({ kind, at: now, orientation: this.orientationBefore(eventStart) });
  }

  /** Call when samples stop arriving, so a trailing burst still closes. */
  tick(now: number): void {
    if (this.burst.length && now - this.burst[this.burst.length - 1] > this.cfg.burstEnd) {
      this.closeBurst(now);
    }
  }
}
