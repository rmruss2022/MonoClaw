/**
 * The ring, owned by the phone.
 *
 * This is the half that was missing: ble.ts can drive a ring and gestures.ts
 * can recognise one, but nothing connected them to the app or to the hub.
 *
 * WHAT TALKS TO WHAT
 *   ring --BLE--> this hook --HTTP--> hub      (gestures become actions)
 *                      |
 *                      '--> React state        (the screen shows the link)
 *
 * The hub remains the thing that decides what a double tap MEANS — the phone
 * only reports that one happened (POST /ring/gesture). That keeps the meaning
 * in one place for both transports, so the Pi and the phone cannot drift into
 * disagreeing about the same knock.
 *
 * THE NATIVE MODULE IS LOADED LAZILY, ON PURPOSE. react-native-ble-plx cannot
 * run in Expo Go, and the rest of the app still has to work there. So we
 * require() it at connect time and report "needs a dev build" as a state
 * rather than crashing the screen on import.
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { AppState, PermissionsAndroid, Platform } from "react-native";

import { api } from "@/api/client";
import { useCommand } from "@/api/hooks";

import { RingLink, type RingTelemetry } from "./ble";
import type { Gesture } from "./gestures";
import { Recorder, type Clip, type ClipLabel } from "./recorder";

export type LinkState =
  | "idle"
  | "unsupported"
  | "scanning"
  | "connecting"
  | "live"
  | "error";

export interface RingHook {
  state: LinkState;
  message: string | null;
  telemetry: RingTelemetry;
  lastGesture: (Gesture & { sentToHub: boolean }) | null;
  /** Newest first, capped — enough to see what the radio did without a console. */
  log: string[];
  connect: () => void;
  disconnect: () => void;

  /** Labelled capture, for tuning the detector against real taps. */
  rec: {
    /** Counts by label, so the screen can show what the set still lacks. */
    counts: Record<string, number>;
    total: number;
    /** Non-null while a prompted window is open. */
    capturing: ClipLabel | null;
    /** The clip just banked, for immediate "that one looked like X" feedback. */
    last: Clip | null;
    begin: (label: ClipLabel) => void;
    end: () => Clip | null;
    clear: () => void;
    /** POST every clip to the hub. Resolves to how many landed. */
    upload: () => Promise<number>;
  };
}

/** Keep the phone's telemetry posts rare; gestures are never throttled. */
const STATE_POST_MS = 20_000;
/* How often to take a PPG reading. MINUTES, deliberately: the measurement
   powers the sensor LEDs, and a tight loop would flatten the ring in an
   afternoon. Fifteen minutes gives a usable trend without the cost. */
const HEALTH_EVERY_MS = 15 * 60_000;
/* How often the phone listens for the room beacons, and for how long.
   45 s with a 4 s window: long enough to catch several advertisements from
   every node (they advertise every 300-350 ms), short enough that walking
   between rooms shows up before it stops mattering. The radio is already
   powered for the ring link, so the marginal cost is the scan window. */
const PROX_EVERY_MS = 45_000;
const PROX_SCAN_MS = 4_000;
/* The hub's beacon list only changes when a node is added or moved. */
const BEACON_MAP_TTL_MS = 10 * 60_000;
/* Named, not anonymous. A presence record that cannot be traced back to a real
   device is how a leftover test client once showed on the dashboard as
   Matthew's actual location for fifteen minutes. */
const PROX_CLIENT = "matt-iphone";

/**
 * Android needs runtime permission before a scan returns anything at all —
 * it does not error, it just silently finds nothing, which is a miserable
 * thing to debug. iOS handles this through the Info.plist strings in app.json.
 */
async function askAndroid(): Promise<string | null> {
  if (Platform.OS !== "android") return null;
  const api = Number(Platform.Version);
  const want =
    api >= 31
      ? [
          PermissionsAndroid.PERMISSIONS.BLUETOOTH_SCAN,
          PermissionsAndroid.PERMISSIONS.BLUETOOTH_CONNECT,
        ]
      : [PermissionsAndroid.PERMISSIONS.ACCESS_FINE_LOCATION];
  const got = await PermissionsAndroid.requestMultiple(want);
  const denied = Object.entries(got)
    .filter(([, v]) => v !== PermissionsAndroid.RESULTS.GRANTED)
    .map(([k]) => k.split(".").pop());
  return denied.length ? `Bluetooth permission denied: ${denied.join(", ")}` : null;
}

export function useRing(): RingHook {
  const run = useCommand();
  const runRef = useRef(run);
  runRef.current = run;

  const [state, setState] = useState<LinkState>("idle");
  const [message, setMessage] = useState<string | null>(null);
  const [telemetry, setTelemetry] = useState<RingTelemetry>({ connected: false });
  const [lastGesture, setLastGesture] = useState<(Gesture & { sentToHub: boolean }) | null>(null);
  const [log, setLog] = useState<string[]>([]);

  const link = useRef<RingLink | null>(null);
  const manager = useRef<any>(null);
  const lastStatePost = useRef(0);
  const lastHealth = useRef(0);
  const lastProx = useRef(0);
  // Two indexes over the same hub beacon list. `bySuffix` is the one that works
  // in the background (see scanBeacons); `byName` stays as the fallback for a
  // node that has not been reflashed with the service UUID yet, and for third
  // party beacons like the X10 that only ever had a name.
  const beaconMap = useRef<{
    at: number;
    byName: Record<string, string>;
    bySuffix: Record<string, string>;
  }>({
    at: 0,
    byName: {},
    bySuffix: {},
  });
  const alive = useRef(true);

  // One recorder for the life of the screen. It must outlive individual
  // connections: the rolling buffer is what supplies a clip's lead-in, and
  // rebuilding it per connect would mean the first clip after any reconnect
  // silently had no rest level for the replay to calibrate against.
  const recorder = useRef(new Recorder());
  const [recCounts, setRecCounts] = useState<Record<string, number>>({});
  const [recTotal, setRecTotal] = useState(0);
  const [capturing, setCapturing] = useState<ClipLabel | null>(null);
  const [lastClip, setLastClip] = useState<Clip | null>(null);

  const note = useCallback((line: string) => {
    const stamp = new Date().toLocaleTimeString([], { hour12: false });
    setLog((prev) => [`${stamp}  ${line}`, ...prev].slice(0, 40));
  }, []);

  const disconnect = useCallback(() => {
    const l = link.current;
    link.current = null;
    setState("idle");
    // Fire and forget: stop() writes `a1 02` so the LEDs cannot be left on,
    // and we do not want the UI waiting on a radio that may already be gone.
    l?.stop().catch(() => {});
  }, []);

  // A live BLE connection must not outlive the screen, or the ring stays
  // claimed by a component nobody can see any more.
  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
      link.current?.stop().catch(() => {});
      link.current = null;
      try {
        manager.current?.destroy();
      } catch {
        /* never constructed */
      }
      manager.current = null;
    };
  }, []);

  const connect = useCallback(() => {
    void (async () => {
      if (link.current) return;

      if (!manager.current) {
        try {
          // eslint-disable-next-line @typescript-eslint/no-require-imports
          const mod = require("react-native-ble-plx");
          manager.current = new mod.BleManager();
        } catch (e) {
          setState("unsupported");
          setMessage(
            "Bluetooth needs a dev build of this app — react-native-ble-plx is a native module and Expo Go cannot load it.",
          );
          note(`native module missing: ${(e as Error).message}`);
          return;
        }
      }

      const denied = await askAndroid();
      if (denied) {
        setState("error");
        setMessage(denied);
        return;
      }

      const l = new RingLink(manager.current, {
        onLog: (line) => alive.current && note(line),
        // Unconditional, not gated on `capturing`. The buffer has to already
        // hold the seconds before the prompt or every clip loses its lead-in.
        onSample: (s) => recorder.current.push(s),
        onTelemetry: (t) => {
          if (!alive.current) return;
          setTelemetry((prev) => ({ ...prev, ...t }));
          if (!t.connected) return;
          // Report upward so the rest of the house (and the web surface) sees
          // the same ring whichever radio is holding it.
          const now = Date.now();
          const interesting = t.battery !== undefined || t.charging !== undefined;
          if (interesting || now - lastStatePost.current > STATE_POST_MS) {
            lastStatePost.current = now;
            // Forward the whole patch rather than cherry-picking fields. This
            // listed battery/charging/rssi only, so `hz` — which ble.ts
            // measures and reports every 2s — was computed, shown in the app,
            // and then dropped here. It read as null on the hub for three days
            // while the achieved sample rate was the one number needed to tune
            // double-tap detection. The hub has its own allowlist, so sending
            // everything is safe; a second filter here is just another place
            // for a new field to go missing without a word.
            void runRef.current("/ring/state", { ...t }).catch(() => {});
            // Health is posted on its OWN cadence to its OWN endpoint. Folding
            // it into the 20s telemetry tick would mean either spamming empty
            // health fields or dropping gesture ticks.
            if (Date.now() - lastHealth.current > HEALTH_EVERY_MS) {
              lastHealth.current = Date.now();
              const rl: any = link.current;
              if (rl?.measureVitals) {
                void rl.measureVitals()
                  .then((v: { hr: number | null; spo2: number | null }) => {
                    const body: Record<string, number> = { t: Date.now() };
                    if (typeof v.hr === "number") body.hr = v.hr;
                    if (typeof v.spo2 === "number") body.spo2 = v.spo2;
                    // Only post when something was actually measured. A reply
                    // of "nothing" must not land in the archive as a reading.
                    if (body.hr !== undefined || body.spo2 !== undefined) {
                      void runRef.current("/ring/health", body).catch(() => {});
                    } else {
                      /* A measurement that yielded NOTHING is still a fact, and
                         until now it was a fact that existed only in the app's
                         own on-screen log - unreadable from anywhere else. The
                         ring went sixteen hours without a reading while staying
                         connected, worn and streaming, and answering "why" meant
                         asking a human to open a phone and read a list. Post the
                         miss so the dashboard can distinguish "nothing is trying"
                         from "it tries every fifteen minutes and the sensor
                         returns nothing". Deliberately NOT sent to /ring/health:
                         a miss must never land in the archive looking like a
                         reading. */
                      void runRef.current("/ring/state", {
                        measureFail: Date.now(),
                        measureFailKind: "no usable hr or spo2",
                      }).catch(() => {});
                    }
                  })
                  .catch(() => {});
              }
            }

            /* ---- room presence -------------------------------------------
               The hub has had a full RSSI model (EMA smoothing, a 6 dB switch
               margin, reading TTLs) since the beginning and NOTHING has ever
               fed it, so every snapshot carried `presence: []` and both
               dashboards said "location unknown" while two beacons advertised
               in two rooms. This is the missing half.

               Resolving by NAME is not a shortcut: iOS will not give an app a
               BLE MAC, and the hub keys beacons by MAC, so the hub's own list
               is the only thing that can join the two. */
            if (Date.now() - lastProx.current > PROX_EVERY_MS) {
              lastProx.current = Date.now();
              const rl: any = link.current;
              if (rl?.scanBeacons) {
                void (async () => {
                  try {
                    const map = beaconMap.current;
                    if (Date.now() - map.at > BEACON_MAP_TTL_MS) {
                      const r: any = await api("/rooms").catch(() => null);
                      const list: any[] = Array.isArray(r?.beacons) ? r.beacons : [];
                      if (list.length) {
                        const byName: Record<string, string> = {};
                        const bySuffix: Record<string, string> = {};
                        for (const b of list) {
                          if (!b?.id) continue;
                          const id = String(b.id);
                          if (b?.name) byName[String(b.name).toLowerCase()] = id;
                          // Last three octets of the address, which is what the
                          // node advertises. The hub stores ids colon-separated
                          // and in mixed case across entries, so normalise both
                          // sides rather than trusting either.
                          const hex = id.toLowerCase().replace(/[^0-9a-f]/g, "");
                          if (hex.length === 12) bySuffix[hex.slice(-6)] = id;
                        }
                        beaconMap.current = { at: Date.now(), byName, bySuffix };
                      }
                    }
                    const { byName, bySuffix } = beaconMap.current;
                    // Foreground scans wide and sees everything including the
                    // beacons that are not ours; backgrounded, iOS returns
                    // nothing at all unless we name a service, so there we
                    // trade the third party beacons for working at all.
                    const foreground = AppState.currentState === "active";
                    const heard: Array<{ name: string; rssi: number; suffix?: string }> =
                      await rl.scanBeacons(PROX_SCAN_MS, {
                        names: Object.keys(byName),
                        filtered: !foreground,
                      });
                    const readings = heard
                      .map((h) => ({
                        // Suffix first: it is the identifier that survives a
                        // background scan, and it cannot be ambiguous the way
                        // two nodes sharing a stale name can.
                        id:
                          (h.suffix && bySuffix[h.suffix]) ||
                          byName[h.name.toLowerCase()],
                        rssi: h.rssi,
                      }))
                      // An unmapped name tells the hub nothing and it drops it
                      // anyway; not sending it keeps the log honest about what
                      // was actually usable.
                      .filter((r) => !!r.id);
                    if (readings.length) {
                      void runRef.current("/rooms/proximity", {
                        client: PROX_CLIENT,
                        readings,
                      }).catch(() => {});
                      note(
                        `heard ${readings.length} beacon${readings.length === 1 ? "" : "s"}` +
                          ` (${foreground ? "fg/wide" : "bg/filtered"}): ` +
                          heard
                            .map((h) => `${h.suffix ?? (h.name || "?")} ${h.rssi}`)
                            .join(", "),
                      );
                    }
                  } catch {}
                })();
              }
            }
          }
        },
        onGesture: (g) => {
          if (!alive.current) return;
          // Optimistic in the UI, then corrected: a gesture the hub never
          // received should not look like one that worked.
          setLastGesture({ ...g, sentToHub: false });
          // No `value` any more: it only ever carried music_volume's roll
          // angle, and music mode is gone.
          void runRef
            .current("/ring/gesture", { kind: g.kind })
            .then((r) => {
              if (!alive.current) return;
              const ok = !!r;
              setLastGesture({ ...g, sentToHub: ok });
              note(
                ok
                  ? `${g.kind} -> hub: ${(r as any)?.did ?? "accepted"}`
                  : `${g.kind} -> hub unreachable`,
              );
            })
            .catch(() => {
              if (alive.current) note(`${g.kind} -> hub error`);
            });
        },
      });
      link.current = l;

      try {
        setState("scanning");
        setMessage(null);
        const dev = await l.find();
        if (!alive.current) return;
        setState("connecting");
        await l.connect(dev);
        if (!alive.current) return;
        setState("live");
        // Polling is the data path and it never returns while connected.
        void l.startPolling().catch((e: Error) => {
          if (!alive.current) return;
          setState("error");
          setMessage(e.message);
        });
      } catch (e) {
        if (!alive.current) return;
        link.current = null;
        setState("error");
        setMessage((e as Error).message);
        note(`failed: ${(e as Error).message}`);
      }
    })();
  }, [note]);

  const recBegin = useCallback((label: ClipLabel) => {
    recorder.current.begin(label);
    setCapturing(label);
  }, []);

  const recEnd = useCallback(() => {
    const clip = recorder.current.end();
    setCapturing(null);
    if (clip) {
      setLastClip(clip);
      setRecCounts(recorder.current.counts());
      setRecTotal(recorder.current.count);
      note(`recorded ${clip.label}: ${clip.samples.length} samples @ ${clip.hz} Hz`);
    } else {
      // Say so rather than appearing to succeed. A clip that never arrived is
      // the one failure that would quietly weaken the dataset.
      note("clip discarded — no samples arrived (link dropped?)");
    }
    return clip;
  }, [note]);

  const recClear = useCallback(() => {
    recorder.current.clear();
    setRecCounts({});
    setRecTotal(0);
    setLastClip(null);
  }, []);

  const recUpload = useCallback(async () => {
    const clips = recorder.current.all();
    if (!clips.length) return 0;
    let sent = 0;
    // One POST per clip. A single batch of 100 clips at 50 Hz is megabytes of
    // JSON over a phone link; one failure would lose the whole session's work.
    for (const c of clips) {
      try {
        await runRef.current("/ring/recording", c as any);
        sent += 1;
      } catch {
        note(`upload failed after ${sent}/${clips.length} — kept locally, retry`);
        return sent;
      }
    }
    note(`uploaded ${sent} clips`);
    recorder.current.clear();
    setRecCounts({});
    setRecTotal(0);
    return sent;
  }, [note]);

  return {
    state, message, telemetry, lastGesture, log, connect, disconnect,
    rec: {
      counts: recCounts,
      total: recTotal,
      capturing,
      last: lastClip,
      begin: recBegin,
      end: recEnd,
      clear: recClear,
      upload: recUpload,
    },
  };
}
