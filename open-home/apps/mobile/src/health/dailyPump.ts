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

import { available, readDaily, requestPermissions } from "./healthkit";

const EVERY_MS = 5 * 60_000;

let timer: ReturnType<typeof setInterval> | null = null;
let granted = false;
let asked = false;
let lastSentKey = "";

/** Compact enough to compare: if nothing about the day changed, do not spend
 *  a request saying so. The hub merges, so a repeat is harmless - it is just
 *  pointless, and a log full of identical writes hides the real ones. */
function fingerprint(d: unknown): string {
  try { return JSON.stringify(d); } catch { return String(Date.now()); }
}

async function pushOnce(force = false): Promise<void> {
  if (!available()) return;
  if (!granted) {
    if (asked) return;          // declined once; do not nag on every tick
    asked = true;
    granted = await requestPermissions();
    if (!granted) return;
  }
  const daily = await readDaily();
  if (!daily) return;
  const fp = fingerprint(daily);
  if (!force && fp === lastSentKey) return;
  try {
    await api("/health/daily", { method: "POST", body: daily });
    lastSentKey = fp;
  } catch {
    // Leave lastSentKey alone so the next tick retries this exact day rather
    // than treating a failed send as delivered.
  }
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
