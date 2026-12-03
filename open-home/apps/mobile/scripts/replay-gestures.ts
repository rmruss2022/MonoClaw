/**
 * Replay recorded clips through the real gesture engine, and search for
 * thresholds that actually work.
 *
 *   node --experimental-strip-types scripts/replay-gestures.ts clips.jsonl
 *   node --experimental-strip-types scripts/replay-gestures.ts clips.jsonl --search
 *
 * WHY THIS EXISTS
 * Every number in DEFAULT_CONFIG was reasoned from first principles and none
 * was ever fitted to a recorded tap. `jolt` sat at 0.146 g for months — inside
 * the band of ordinary arm movement — producing ~66 phantom taps an hour,
 * while a real double tap came through as a single. Argument cannot settle
 * that; replaying this hand's taps against candidate numbers can.
 *
 * IT IMPORTS THE SHIPPING ENGINE, deliberately — not a copy of the algorithm.
 * A harness with its own reimplementation measures the harness. Any result
 * here is a claim about the code the phone runs, or it is worthless.
 */
import { readFileSync } from "node:fs";

import { Engine, DEFAULT_CONFIG, type Config, type Sample } from "../src/ring/gestures.ts";

interface Clip {
  label: string;
  recordedAt?: number;
  hz?: number;
  samples: Sample[];
}

/** What the engine should emit for a clip of each label. `noise` expects nothing. */
type Expect = string | null;

function expected(label: string): Expect {
  return label === "noise" ? null : label;
}

function load(path: string): Clip[] {
  const clips: Clip[] = [];
  for (const line of readFileSync(path, "utf8").split("\n")) {
    const s = line.trim();
    if (!s) continue;
    try {
      const c = JSON.parse(s) as Clip;
      if (c?.label && Array.isArray(c.samples) && c.samples.length) clips.push(c);
    } catch {
      /* a half-written final line is not worth failing the whole run over */
    }
  }
  return clips;
}

/** Run one clip and return every gesture the engine emitted. */
function replay(clip: Clip, cfg: Partial<Config>): string[] {
  const out: string[] = [];
  const e = new Engine((g) => out.push(g.kind), cfg);
  for (const s of clip.samples) e.feed(s);
  // The live loop calls tick() every poll, so a trailing burst still closes.
  // Without this, the last tap of every clip would be silently dropped and the
  // harness would under-report exactly the gesture we care about.
  const last = clip.samples[clip.samples.length - 1].t;
  e.tick(last + 1.0);
  return out;
}

interface Score {
  correct: number;
  total: number;
  /** clips that should have produced nothing but did */
  falsePositives: number;
  noiseClips: number;
  /** label -> what came out, counted */
  confusion: Record<string, Record<string, number>>;
}

function score(clips: Clip[], cfg: Partial<Config>): Score {
  const s: Score = { correct: 0, total: 0, falsePositives: 0, noiseClips: 0, confusion: {} };
  for (const c of clips) {
    const got = replay(c, cfg);
    const want = expected(c.label);
    const key = got.length === 0 ? "(nothing)" : got.join("+");
    (s.confusion[c.label] ??= {})[key] = ((s.confusion[c.label] ??= {})[key] ?? 0) + 1;

    if (want === null) {
      s.noiseClips += 1;
      if (got.length === 0) s.correct += 1;
      else s.falsePositives += 1;
    } else if (got.length === 1 && got[0] === want) {
      // Exactly one gesture, and the right one. A clip that emits
      // "tap+double_tap" is NOT a success: the wake would have fired twice.
      s.correct += 1;
    }
    s.total += 1;
  }
  return s;
}

function report(name: string, s: Score): void {
  const pct = s.total ? ((s.correct / s.total) * 100).toFixed(1) : "0.0";
  console.log(`\n=== ${name} ===`);
  console.log(`  ${s.correct}/${s.total} clips correct (${pct}%)`);
  if (s.noiseClips) {
    console.log(`  false positives on noise: ${s.falsePositives}/${s.noiseClips}`);
  }
  for (const [label, got] of Object.entries(s.confusion)) {
    const parts = Object.entries(got)
      .sort((a, b) => b[1] - a[1])
      .map(([k, n]) => `${k} ×${n}`)
      .join(", ");
    console.log(`  ${label.padEnd(12)} -> ${parts}`);
  }
}

function main(): void {
  const [path, ...flags] = process.argv.slice(2);
  if (!path) {
    console.error("usage: replay-gestures.ts <clips.jsonl> [--search]");
    process.exit(2);
  }
  const clips = load(path);
  if (!clips.length) {
    console.error(`no usable clips in ${path}`);
    process.exit(1);
  }

  const byLabel: Record<string, number> = {};
  for (const c of clips) byLabel[c.label] = (byLabel[c.label] ?? 0) + 1;
  const rates = clips.map((c) => c.hz ?? 0).filter((h) => h > 0).sort((a, b) => a - b);
  const medHz = rates.length ? rates[Math.floor(rates.length / 2)] : 0;

  console.log(`${clips.length} clips: ${Object.entries(byLabel).map(([k, n]) => `${k} ×${n}`).join(", ")}`);
  console.log(`median sample rate: ${medHz} Hz`);
  // Said up front because it invalidates everything below if it is low. Our own
  // harness caught a natural double tap 10% of the time at 12 Hz and every time
  // at 50 Hz — below ~25 Hz no threshold choice rescues it, and tuning would
  // just be fitting noise.
  if (medHz && medHz < 25) {
    console.log(`  ⚠ too slow to resolve a double tap. Fix the sample rate first —`);
    console.log(`    no threshold in this search will save it.`);
  }

  report("shipping defaults", score(clips, DEFAULT_CONFIG));

  if (!flags.includes("--search")) {
    console.log("\n(pass --search to look for better thresholds)");
    return;
  }

  // Grid search over the two numbers that decide everything. `release` is
  // searched as a FRACTION of jolt rather than independently: it is the
  // re-arm level, so a pair where release >= jolt can never re-arm between the
  // two taps of a double tap, and searching them independently wastes most of
  // the grid on combinations that cannot work by construction.
  let best: { cfg: Partial<Config>; s: Score } | null = null;
  const results: { cfg: Partial<Config>; s: Score }[] = [];
  for (let jolt = 800; jolt <= 6000; jolt += 200) {
    for (const frac of [0.2, 0.3, 0.4, 0.5, 0.6, 0.7]) {
      const cfg = { jolt, release: Math.round(jolt * frac) };
      const s = score(clips, cfg);
      results.push({ cfg, s });
      if (!best || s.correct > best.s.correct ||
          (s.correct === best.s.correct && s.falsePositives < best.s.falsePositives)) {
        best = { cfg, s };
      }
    }
  }

  console.log("\n=== top 8 by clips correct, ties broken by fewer false positives ===");
  results
    .sort((a, b) => b.s.correct - a.s.correct || a.s.falsePositives - b.s.falsePositives)
    .slice(0, 8)
    .forEach(({ cfg, s }) => {
      const pct = ((s.correct / s.total) * 100).toFixed(1);
      console.log(
        `  jolt ${String(cfg.jolt).padStart(4)} (${((cfg.jolt! / 8192)).toFixed(2)}g)  ` +
        `release ${String(cfg.release).padStart(4)}  ` +
        `${s.correct}/${s.total} (${pct}%)  fp ${s.falsePositives}/${s.noiseClips}`,
      );
    });

  if (best) report(`best: jolt ${best.cfg.jolt}, release ${best.cfg.release}`, best.s);
  console.log(
    "\nA grid search overfits a small set. Record more clips — especially noise —" +
    "\nbefore moving DEFAULT_CONFIG, and keep a held-out session to check against.",
  );
}

main();
