/**
 * The Python test suite, ported alongside the engine.
 *
 * The point is not coverage for its own sake: the phone and the Pi must agree
 * about what a double tap is, so the port needs to be demonstrably faithful.
 * These are the same nine cases as test_gestures.py, plus the same sample-rate
 * sweep, so a disagreement between the two implementations shows up here
 * rather than in Matthew's living room.
 *
 * No test framework — the app has none, and adding one to prove a port is the
 * wrong trade. Run it directly:
 *
 *   npx tsx src/ring/gestures.test.ts
 *   # or: node --experimental-strip-types src/ring/gestures.test.ts
 */
// Values and types split: node's type-stripping cannot import a type as a
// value, and these three are types.
import { COUNTS_PER_G, DEFAULT_CONFIG, Engine } from "./gestures.ts";
import type { Config, Gesture, Sample } from "./gestures.ts";

const G = COUNTS_PER_G;

function trace(opts: {
  duration: number;
  hz: number;
  taps?: number[];
  spike?: number;
  spikeWidth?: number;
  rollRamp?: [number, number, number];
}): Sample[] {
  const { duration, hz, taps = [], spike = 4000, spikeWidth = 0.03, rollRamp } = opts;
  const out: Sample[] = [];
  const n = Math.floor(duration * hz);
  for (let i = 0; i < n; i++) {
    const t = i / hz;
    let ang = 0;
    if (rollRamp) {
      const [s0, s1, deg] = rollRamp;
      if (t >= s1) ang = deg;
      else if (t > s0) ang = (deg * (t - s0)) / (s1 - s0);
    }
    const rad = (ang * Math.PI) / 180;
    let z = G * Math.cos(rad);
    const y = G * Math.sin(rad);
    for (const tp of taps) {
      if (Math.abs(t - tp) <= spikeWidth / 2) z += spike;
    }
    out.push({ x: 0, y, z, t });
  }
  return out;
}

function run(samples: Sample[], cfg?: Partial<Config>): Gesture[] {
  const got: Gesture[] = [];
  const e = new Engine((g) => got.push(g), cfg);
  for (const s of samples) e.feed(s);
  e.tick(samples[samples.length - 1].t + 1);
  return got;
}

const kinds = (gs: Gesture[]) => gs.map((g) => g.kind);

// ------------------------------------------------------------------ tests ---
const tests: Array<[string, () => string]> = [
  ["still hand -> nothing", () => {
    const gs = run(trace({ duration: 5, hz: 250 }));
    if (gs.length) throw new Error(`a still hand produced ${kinds(gs)}`);
    return "still hand -> nothing";
  }],
  ["one tap -> tap", () => {
    const gs = run(trace({ duration: 4, hz: 250, taps: [2.0] }));
    if (kinds(gs).join() !== "tap") throw new Error(kinds(gs).join());
    return "one tap -> tap";
  }],
  ["double tap @250Hz", () => {
    const gs = run(trace({ duration: 4, hz: 250, taps: [2.0, 2.2] }));
    if (!kinds(gs).includes("double_tap")) throw new Error(kinds(gs).join());
    return "double tap @250Hz -> double_tap";
  }],
  ["a double tap emits exactly one gesture", () => {
    // The regression this guards is now broader than music mode, which is
    // gone: ANY second gesture from one physical double tap is a bug. It used
    // to also arm a 5s roll window, so every wake was followed by a burst of
    // volume events from the arm movement that follows a tap — 4280 of them
    // against 356 taps over 23h of wear. A wake that fires twice cuts off the
    // listening window it just opened.
    const gs = run(trace({ duration: 4, hz: 250, taps: [2.0, 2.2] }));
    if (kinds(gs).join() !== "double_tap") {
      throw new Error(`one double tap produced ${kinds(gs).join("+") || "nothing"}`);
    }
    return "double tap -> exactly one double_tap, nothing else";
  }],
  ["triple tap", () => {
    const gs = run(trace({ duration: 4, hz: 250, taps: [2.0, 2.18, 2.36] }));
    if (!kinds(gs).includes("triple_tap")) throw new Error(kinds(gs).join());
    return "triple tap -> triple_tap";
  }],
  ["wide spike is still one tap", () => {
    // Hysteresis. A 40 ms spike at 250 Hz spans ~10 samples; without the
    // release band that reads as ten taps.
    const gs = run(trace({ duration: 4, hz: 250, taps: [2.0], spikeWidth: 0.04 }));
    if (kinds(gs).join() !== "tap") throw new Error(`hysteresis failed: ${kinds(gs)}`);
    return "wide single spike -> still one tap";
  }],
  ["sustained press -> hold", () => {
    const samples: Sample[] = [];
    for (let i = 0; i < 4 * 250; i++) {
      const t = i / 250;
      const extra = t >= 1.0 && t <= 2.5 ? 4000 : 0;
      samples.push({ x: 0, y: 0, z: G + extra, t });
    }
    const gs = run(samples);
    if (!kinds(gs).includes("hold")) throw new Error(kinds(gs).join());
    return "sustained press -> hold";
  }],
  ["a MODEST sustained press is a hold", () => {
    // The regression this pins. Hold used to require dev >= jolt (0.32 g)
    // continuously, which a real press never produces — an accelerometer
    // measures acceleration, not the static force of a finger resting on a
    // ring. 0 of 6 recorded holds were detected. 1500 counts is inside the
    // band real holds actually sit in, and well under jolt.
    const samples: Sample[] = [];
    for (let i = 0; i < 4 * 50; i++) {
      const t = i / 50;
      samples.push({ x: 0, y: 0, z: G + (t >= 1.0 && t <= 2.5 ? 1500 : 0), t });
    }
    const gs = run(samples);
    if (!kinds(gs).includes("hold")) {
      throw new Error(`1.5s at 1500 counts must be a hold, got ${kinds(gs).join() || "nothing"}`);
    }
    return "1.5s at 1500 counts (under jolt) -> hold";
  }],
  ["one long press reports hold ONCE", () => {
    // holdFired is re-armed when the run ends, not on every quiet sample.
    // Clearing it in the quiet branch would let one press report repeatedly,
    // and every report is a wake.
    const samples: Sample[] = [];
    for (let i = 0; i < 6 * 50; i++) {
      const t = i / 50;
      samples.push({ x: 0, y: 0, z: G + (t >= 1.0 && t <= 5.0 ? 1500 : 0), t });
    }
    const n = run(samples).filter((g) => g.kind === "hold").length;
    if (n !== 1) throw new Error(`a 4s press reported hold ${n} times`);
    return "4s press -> exactly one hold";
  }],
  ["a brief dip does not break a hold", () => {
    // At 9 Hz one unlucky sample would otherwise restart the clock and a hold
    // could never accumulate. That is what holdQuiet is for.
    const samples: Sample[] = [];
    for (let i = 0; i < 4 * 50; i++) {
      const t = i / 50;
      const inPress = t >= 1.0 && t <= 2.6;
      samples.push({ x: 0, y: 0, z: G + (inPress && i % 17 !== 0 ? 1500 : 0), t });
    }
    if (!kinds(run(samples)).includes("hold")) throw new Error("a dip ended the hold");
    return "press with intermittent dips -> still a hold";
  }],
  ["a rolling hand emits nothing at all", () => {
    // Music mode is gone, so a roll is now just motion. This is the cheapest
    // guard against reintroducing a mode that reads ordinary wrist rotation
    // as input: a hand rotates all day, and 23h of wear proved what that
    // costs — 4280 volume events nobody asked for.
    const gs = run(trace({ duration: 6, hz: 250, rollRamp: [1.8, 2.8, 40] }));
    if (gs.length) throw new Error(`a roll emitted ${kinds(gs).join()}`);
    return "roll alone -> nothing";
  }],
  ["roll with no wake gesture -> nothing", () => {
    // The whole reason the mode is modal: a hand rotates all day.
    const gs = run(trace({ duration: 6, hz: 250, rollRamp: [1.0, 3.0, 70] }));
    if (gs.length) throw new Error(`roll without a wake gesture emitted ${kinds(gs)}`);
    return "roll with no wake gesture -> nothing";
  }],
];

function rateSweep(): void {
  const rates = [12, 25, 50, 125, 250];
  const gaps = [0.1, 0.15, 0.2, 0.25, 0.3];
  if (Math.max(...gaps) >= DEFAULT_CONFIG.burstEnd) throw new Error("gaps must be inside the burst window");
  console.log("\n  double-tap detection, by sample rate and inter-tap gap");
  console.log(`  (tap = 30 ms transient; burst window = ${DEFAULT_CONFIG.burstEnd * 1000} ms;`);
  console.log("   8 phase offsets per cell, since whether a transient lands on a");
  console.log("   sample is luck at low rates)\n");
  console.log("        gap:" + gaps.map((g) => `${Math.round(g * 1000)}ms`.padStart(7)).join(""));
  for (const hz of rates) {
    let row = `  ${String(hz).padStart(5)} Hz:  `;
    for (const gap of gaps) {
      let detected = 0;
      const trials = 8;
      for (let p = 0; p < trials; p++) {
        const offset = p / trials / hz;
        const gs = run(trace({ duration: 4, hz, taps: [2 + offset, 2 + offset + gap] }));
        if (kinds(gs).includes("double_tap")) detected++;
      }
      const ok = detected >= trials / 2;
      row += `${(ok ? "D" : ".") + `(${detected}/${trials})`}`.padStart(9);
    }
    console.log(row);
  }
  console.log();
}

let failed = 0;
console.log("gesture engine tests (TypeScript port)\n");
for (const [name, fn] of tests) {
  try {
    console.log(`   ok   ${fn()}`);
  } catch (e) {
    failed++;
    console.log(`  FAIL  ${name}: ${(e as Error).message}`);
  }
}
rateSweep();
console.log(`  ${tests.length - failed}/${tests.length} tests passed`);
if (failed) process.exit(1);
