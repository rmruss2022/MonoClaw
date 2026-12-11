/**
 * Keep the dashboard fed while the app is closed.
 *
 * THE PROBLEM THIS EXISTS FOR, measured rather than assumed. The hub's own
 * logs show ring posts per hour on 2026-12-09:
 *
 *     12h: 11    13h: 0    14h: 0    15h: 0
 *     16h: 0     17h: 0    18h: 0    19h: 0
 *
 * Eleven posts in the minutes the app was on screen, then nothing for seven
 * hours. Same shape overnight: zero from 18h to 09h. The app is not crashing
 * and the ring is not failing - iOS suspends the process, and our ring data
 * path is REQUEST/RESPONSE. We write a poll command and the ring answers.
 * That loop is driven by JavaScript timers, and a suspended app has no
 * timers, so nothing is ever asked and nothing ever answers.
 *
 * `bluetooth-central` does not save us: iOS wakes a central when a connected
 * peripheral PUSHES a notification on its own, and this ring only ever
 * replies to something we sent. The one mode that does stream (`a1 04`) turns
 * the PPG LEDs on and empties the battery in hours, which is why ble.ts
 * deliberately avoids it.
 *
 * So the fix is to stop fighting the suspension and use it as the schedule.
 * iOS grants background execution every fifteen to thirty minutes, which is
 * almost exactly the fifteen-minute cadence the health loop already wanted.
 *
 * WHAT THIS TASK DOES, IN PRIORITY ORDER:
 *   1. HealthKit. A database read - no radio, no sensor, no connection - so
 *      it is fast, cannot fail for physical reasons, and keeps steps, sleep,
 *      macros and the rings current with the app closed. This is the part
 *      that will actually work reliably.
 *   2. NOT YET: ring state and a heart-rate reading, to be attempted
 *      opportunistically after step 1 with a deliberately short budget.
 *      Needs the radio and a reconnect, and is separate work.
 *
 * The order matters because the budget is short and shared: the cheap
 * certain thing must not be starved by the expensive uncertain one.
 */
import * as BackgroundTask from "expo-background-task";
import * as TaskManager from "expo-task-manager";

import { api } from "@/api/client";

import { available, readDaily } from "./healthkit";

export const HEALTH_BG_TASK = "openhome-health-refresh";

/* Fifteen minutes is the floor iOS accepts; it treats everything as a hint
   and schedules on its own judgement of how much you use the app. Asking for
   less does not get you less, it just makes the intent unreadable. */
const MINIMUM_INTERVAL_MIN = 15;

TaskManager.defineTask(HEALTH_BG_TASK, async () => {
  try {
    if (!available()) return BackgroundTask.BackgroundTaskResult.Success;
    const daily = await readDaily();
    if (!daily) return BackgroundTask.BackgroundTaskResult.Success;

    /* HealthKit is encrypted while the phone is locked, so each sum() returns
       undefined and readDaily yields a bare {day}. Posting that would make a
       stale day look freshly refreshed by a background wake. It is "nothing to
       do", not a failure, so return Success to avoid iOS throttling future wakes. */
    const { day: _day, ...metrics } = daily;
    if (Object.keys(metrics).length === 0) return BackgroundTask.BackgroundTaskResult.Success;

    /* Mark the write as having come from a background wake. Without this,
       "the app is open and posting" and "iOS woke us for 20 seconds" look
       identical on the hub - and they have very different implications for
       how stale the next reading will be. */
    await api("/health/daily", {
      method: "POST",
      body: { ...daily, source: "background" },
      timeoutMs: 8000,
    });
    return BackgroundTask.BackgroundTaskResult.Success;
  } catch {
    /* Failed is not the same as "nothing to do". iOS uses the result to decide
       how generous to be with future wakes, so reporting success on an error
       would be lying to the scheduler about work we did not do. */
    return BackgroundTask.BackgroundTaskResult.Failed;
  }
});

/** Register once. Safe to call on every launch - re-registering an existing
 *  task is a no-op rather than a duplicate. */
export async function registerHealthBackgroundTask(): Promise<void> {
  try {
    const status = await BackgroundTask.getStatusAsync();
    if (status === BackgroundTask.BackgroundTaskStatus.Restricted) return;
    const already = await TaskManager.isTaskRegisteredAsync(HEALTH_BG_TASK);
    if (already) return;
    await BackgroundTask.registerTaskAsync(HEALTH_BG_TASK, {
      minimumInterval: MINIMUM_INTERVAL_MIN,
    });
  } catch {
    /* A device that refuses background execution still works in the
       foreground; this must never block launch. */
  }
}
