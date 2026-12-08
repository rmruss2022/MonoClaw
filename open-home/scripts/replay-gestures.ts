/*
 * Replay labelled ring clips through the REAL Engine and grid-search its
 * config. gestures.ts has asked for this since the thresholds were written:
 *
 *   "Both numbers are still a GUESS — reasoned from first principles, never
 *    fitted to a recorded tap. That is what the recorder [...] and
 *    scripts/replay-gestures.ts exist to fix"
 *
 * That script did not exist. This is it.
 *
 * Why replay rather than score features directly: an offline analysis can
 * measure whatever quantity it likes, but the Engine decides on `dev`, the
 * deviation of magnitude from a DRIFTING rest baseline it maintains itself.
 * A threshold tuned on sample-to-sample jerk is simply a different number and
 * cannot be pasted in. Feeding the clips through this exact class is the only
 * way the constants mean anything.
 *
 *   node --experimental-strip-types replay-gestures.ts clips.jsonl [--recent N]
 */
import { readFileSync } from "node:fs";
import { Engine, type Gesture, type Sample } from "./gestures.ts";

type Clip = { label: string; samples: Sample[]; hz?: number };

const args = process.argv.slice(2);
const path = args[0] ?? "clips.jsonl";
const recentIdx = args.indexOf("--recent");
const recentN = recentIdx >= 0 ? Number(args[recentIdx + 1]) : 30;

const all: Clip[] = readFileSync(path, "utf8")
  .split("\n")
  .filter((l) => l.trim())
  .map((l) => JSON.parse(l));
const clips = all.slice(-recentN);

/** Run one clip through a fresh Engine and collect what it emits. */
function run(clip: Clip, cfg: Record<string, number>): string[] {
  const out: string[] = [];
  const e = new Engine((g: Gesture) => out.push(g.kind), cfg as never);
  for (const s of clip.samples) e.feed(s);
  const last = clip.samples[clip.samples.length - 1];
  // Without tick() a trailing burst never closes, so the final — and often
  // only — gesture in a clip is silently dropped.
  if (last) e.tick(last.t + 1.0);
  return out;
}

const TRIGGER = "double_tap";

function score(cfg: Record<string, number>) {
  let hit = 0, miss = 0, falseWake = 0, noiseN = 0;
  const emitted: Record<string, Record<string, number>> = {};
  for (const c of clips) {
    const got = run(c, cfg);
    emitted[c.label] ??= {};
    for (const g of got) emitted[c.label][g] = (emitted[c.label][g] ?? 0) + 1;
    if (!got.length) emitted[c.label]["(silent)"] = (emitted[c.label]["(silent)"] ?? 0) + 1;

    if (c.label === TRIGGER) got.includes(TRIGGER) ? hit++ : miss++;
    if (c.label === "noise") {
      noiseN++;
      if (got.includes(TRIGGER)) falseWake++;
    }
  }
  return { hit, miss, falseWake, noiseN, emitted };
}

// Grid over the constants that actually gate a burst. holdFloor is swept too
// because a hold firing CANCELS a burst (closeBurst returns early when
// holdFired), so a too-eager hold silently eats double taps.
const grid: Array<Record<string, number>> = [];
// `release` is the RE-ARM level: dev must fall below it before a second
// strike counts. With a jerk gate supplying the selectivity, release can be
// relaxed a long way -- its old job was rejecting sustained motion, and jerk
// now does that better. Sweeping it upward is the whole point of this pass.
for (const jolt of [1400, 1800, 2200, 2600])
  for (const release of [800, 1200, 1800, 2400, 3200])
    for (const burstEnd of [0.30, 0.35, 0.45])
      for (const minGap of [0.03, 0.05, 0.08])
        for (const holdFloor of [1000, 2500])
          for (const joltJerk of [1500, 2000, 2500, 3000])
            grid.push({ jolt, release, burstEnd, minGap, maxGap: 0.9,
                        holdFloor, holdTime: 0.8, joltJerk });

type Row = { cfg: Record<string, number>; hit: number; falseWake: number };
const rows: Row[] = [];
for (const cfg of grid) {
  const s = score(cfg);
  rows.push({ cfg, hit: s.hit, falseWake: s.falseWake });
}

// Zero false wakes first, always. A miss costs one retry; a false wake wakes
// the house, and 265 of those in 15 minutes is the failure that started this.
rows.sort((a, b) => a.falseWake - b.falseWake || b.hit - a.hit);

const nTrigger = clips.filter((c) => c.label === TRIGGER).length;
const nNoise = clips.filter((c) => c.label === "noise").length;
console.log(`${clips.length} clips (${nTrigger} ${TRIGGER}, ${nNoise} noise)\n`);
console.log("top configs, zero-false-wake first:\n");
console.log("  jolt  release  burstEnd  minGap  holdFloor  joltJerk   recall  falseWake");
const seen = new Set<string>();
for (const r of rows) {
  const k = `${r.hit}/${r.falseWake}`;
  if (seen.has(k)) continue;
  seen.add(k);
  if (seen.size > 6) break;
  console.log(
    `  ${String(r.cfg.jolt).padStart(4)}  ${String(r.cfg.release).padStart(7)}` +
      `  ${String(r.cfg.burstEnd).padStart(8)}  ${String(r.cfg.minGap).padStart(6)}` +
      `  ${String(r.cfg.holdFloor).padStart(9)}  ${String(r.cfg.joltJerk).padStart(8)}` +
      `   ${r.hit}/${nTrigger}     ${r.falseWake}/${nNoise}`,
  );
}

const best = rows[0];
console.log(`\nbest: ${JSON.stringify(best.cfg)}`);
console.log(`      recall ${best.hit}/${nTrigger}, false wakes ${best.falseWake}/${nNoise}\n`);
console.log("what every class emits under that config:");
const detail = score(best.cfg);
for (const lab of ["noise", "tap", "double_tap", "triple_tap", "hold"]) {
  if (detail.emitted[lab]) console.log(`  ${lab.padEnd(11)} ${JSON.stringify(detail.emitted[lab])}`);
}
