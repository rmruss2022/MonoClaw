/**
 * Ship today's Apple Health totals to the hub, on a timer.
 *
 * DELIBERATELY NOT INSIDE useRing. The ring loop only runs while a ring is
 * linked, and steps, sleep and the food you logged are true whether or not a
 * ring is on your finger. Hanging this off the BLE connection would mean the
 * health card silently stopped updating every time the ring fell off, and the
 * dashboard would show a stale day with no explanation.
 *
 * Cadence is five minutes, not fifteen. HealthKit reads are cheap - no radio,
 * no sensor, just a database query - so the reason to space them out is only
 * network, and the day is being rewritten continuously as food gets logged.
 */
import { AppState } from "react-native";

import { api } from "@/api/client";

import { available, diagnostics, readDaily, requestPermissions } from "./healthkit";

const EVERY_MS = 5 * 60_000;

let timer: ReturnType<typeof setInterval> | null = null;
let granted = false;
let asked = false;
let lastSentKey = "";

/* Every exit from pushOnce used to be a bare `return`, so "HealthKit is not
 * linked", "you declined", "the phone was locked so every read came back
 * undefined" and "the POST 401'd" were one indistinguishable silence. That is
 * why nobody could answer "is the fitness data wired up?" for two weeks. */
export type PumpStage =
  | "idle" | "unavailable" | "declined" | "no-read" | "empty" | "sending" | "sent" | "send-failed";

let status: { stage: PumpStage; at: number; detail: string; lastSentAt: number } = {
  stage: "idle", at: 0, detail: "not run yet", lastSentAt: 0,
};

function mark(stage: PumpStage, detail: string): void {
  status = { ...status, stage, detail, at: Date.now() };
}

/** Read by the Settings screen. Never throws. */
export function pumpStatus() {
  return { ...status, hk: diagnostics() };
}

/** Compact enough to compare: if nothing about the day changed, do not spend
 *  a request saying so. The hub merges, so a repeat is harmless - it is just
 *  pointless, and a log full of identical writes hides the real ones. */
function fingerprint(d: unknown): string {
  try { return JSON.stringify(d); } catch { return String(Date.now()); }
}

async function pushOnce(force = false): Promise<void> {
  if (!available()) {
    mark("unavailable", diagnostics().error || "HealthKit unavailable");
    return;
  }
  if (!granted) {
    if (asked && !force) { mark("declined", "permission not granted"); return; }
    asked = true;
    granted = await requestPermissions();
    if (!granted) {
      mark("declined", diagnostics().error || "permission not granted");
      return;
    }
  }
  const daily = await readDaily();
  if (!daily) { mark("no-read", "readDaily returned null"); return; }

  /* A day with no metrics is what the hub received on 2026-12-13 and it is
   * NOT nothing-to-report: on a locked phone HealthKit is encrypted and every
   * sum() comes back undefined. Post it anyway when it carries `denied`, so
   * the hub can tell a refusal from a locked phone - but never let it
   * overwrite a good day with a blank one. */
  const { day: _d, ...metrics } = daily as unknown as Record<string, unknown>;
  if (Object.keys(metrics).length === 0) {
    mark("empty", "HealthKit returned no values (phone locked, or no permission)");
    return;
  }

  const fp = fingerprint(daily);
  if (!force && fp === lastSentKey) return;
  try {
    mark("sending", `${Object.keys(metrics).length} field(s)`);
    await api("/health/daily", { method: "POST", body: daily });
    lastSentKey = fp;
    status = { stage: "sent", at: Date.now(), lastSentAt: Date.now(),
               detail: `${Object.keys(metrics).join(", ")}` };
  } catch (e) {
    // Leave lastSentKey alone so the next tick retries this exact day rather
    // than treating a failed send as delivered.
    mark("send-failed", `${(e as Error)?.message || String(e)}`.slice(0, 160));
  }
}

/** Settings' "Connect Apple Health" button. Forces the sheet and a send. */
export async function connectAppleHealth(): Promise<void> {
  asked = false;
  granted = false;
  await pushOnce(true);
}

export function startDailyHealthPump(): () => void {
  if (timer) return () => {};
  // Fire immediately so a freshly opened app shows today rather than waiting
  // out the first interval.
  void pushOnce(true);
  timer = setInterval(() => void pushOnce(), EVERY_MS);

  // Coming back to the foreground is the moment most likely to follow a meal
  // being logged in another app, so it is worth an extra read.
  const sub = AppState.addEventListener("change", (s) => {
    if (s === "active") void pushOnce(true);
  });

  return () => {
    if (timer) clearInterval(timer);
    timer = null;
    sub.remove();
  };
}
