/**
 * Labelled capture of raw ring samples, for tuning the detector against real
 * data instead of guesses.
 *
 * WHY THIS EXISTS
 * Every threshold in gestures.ts was reasoned from first principles and none
 * was ever fitted to a recorded tap. That is how `jolt` spent months at 0.146g
 * — inside the band of ordinary arm movement — producing ~66 phantom taps an
 * hour, and why a real double tap registers as a single. You cannot fix that
 * by argument; you need examples of what this hand's taps actually look like.
 *
 * WHAT IT RECORDS
 * The raw (x, y, z, t) stream, tapped off BEFORE the engine, so a clip can be
 * replayed through any candidate config offline. Recording gesture events
 * instead would be recording the output of the thing under test.
 *
 * WHY THE PROMPTED WINDOW
 * Ground truth is the whole value here. A free-form "record, then tag it
 * afterwards" pass leaves fuzzy boundaries, and the boundary is exactly where
 * tap-versus-double-tap is decided. So the UI counts you in and marks the
 * window itself: the label is attached by the clock, not by memory.
 *
 * NOISE IS A LABEL TOO. A detector scored only on gestures you performed on
 * purpose will happily fire sixty times an hour while you wash up. Clips
 * labelled `noise` are what make a false-positive rate measurable, so they are
 * a first-class capture mode rather than an afterthought.
 */
import type { Sample } from "./gestures";

export type ClipLabel = "double_tap" | "tap" | "triple_tap" | "hold" | "noise";

export interface Clip {
  label: ClipLabel;
  /** ms since epoch, for ordering clips in a session */
  recordedAt: number;
  /** achieved sample rate over this clip — the number that decides the feature */
  hz: number;
  samples: Sample[];
}

/** Seconds of history kept so a clip can include the lead-in before the tap. */
const BUFFER_S = 40;

/**
 * Captured either side of the prompted window.
 *
 * The lead-in matters more than it looks: the engine calibrates its rest level
 * from the first `calibrateN` samples and tracks drift only while quiet, so a
 * clip that starts at the instant of impact gives the replay no rest level to
 * measure deviation against, and every threshold would be scored against a
 * reference the live engine would never have had.
 */
const PRE_S = 1.5;
const POST_S = 1.0;

export class Recorder {
  private buf: Sample[] = [];
  private clips: Clip[] = [];
  private windowStart: number | null = null;
  private windowLabel: ClipLabel | null = null;

  /** Feed every sample here, recording or not — the lead-in has to already exist. */
  push(s: Sample): void {
    this.buf.push(s);
    const cutoff = s.t - BUFFER_S;
    while (this.buf.length && this.buf[0].t < cutoff) this.buf.shift();
  }

  /** Mark the start of a prompted window. */
  begin(label: ClipLabel): void {
    this.windowLabel = label;
    this.windowStart = this.buf.length ? this.buf[this.buf.length - 1].t : 0;
  }

  get recording(): boolean {
    return this.windowStart !== null;
  }

  /**
   * Close the window and keep the clip.
   *
   * Returns null when nothing usable arrived — a dropped link mid-countdown
   * would otherwise bank an empty clip that silently weakens the dataset.
   */
  end(): Clip | null {
    const start = this.windowStart;
    const label = this.windowLabel;
    this.windowStart = null;
    this.windowLabel = null;
    if (start === null || label === null) return null;

    const from = start - PRE_S;
    const samples = this.buf.filter((s) => s.t >= from);
    if (samples.length < 10) return null;

    const span = samples[samples.length - 1].t - samples[0].t;
    const clip: Clip = {
      label,
      recordedAt: Date.now(),
      hz: span > 0 ? Math.round(((samples.length - 1) / span) * 10) / 10 : 0,
      // Copy: the buffer keeps mutating underneath us as samples arrive.
      samples: samples.map((s) => ({ ...s })),
    };
    this.clips.push(clip);
    return clip;
  }

  /** Seconds to wait after the prompt before `end()` — window plus settle. */
  static readonly POST_S = POST_S;

  get count(): number {
    return this.clips.length;
  }

  counts(): Record<string, number> {
    const out: Record<string, number> = {};
    for (const c of this.clips) out[c.label] = (out[c.label] ?? 0) + 1;
    return out;
  }

  all(): Clip[] {
    return this.clips;
  }

  clear(): void {
    this.clips = [];
  }
}
