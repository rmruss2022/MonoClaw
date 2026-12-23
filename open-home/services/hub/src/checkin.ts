/**
 * Periodic spoken check-in — "what is going on in the house, and in his day".
 *
 * WHY THIS EXISTS AS A HUB SERVICE AND NOT A CRON JOB. The four daily
 * briefings (news, AI, security, OpenClaw) are OpenClaw automations and they
 * all deliver to Telegram; none of them has ever made a sound in the house.
 * The only things that have ever spoken here are the arrival greeting and a
 * voice-agent reply. A check-in that must know whether he is home, which sink
 * is live, and what the rooms are doing belongs next to presence and speech,
 * not in a scheduler that would have to ask the hub all of it over HTTP.
 *
 * THE RULES IT OBEYS, each because of something already learned here:
 *
 *   - NEVER TALK TO AN EMPTY HOUSE. Gated on presence.anyoneHome(). A spoken
 *     report nobody hears is not a quiet success, it is a wasted model call
 *     and a lie in the log.
 *   - NEVER TALK AT NIGHT. Quiet hours default 23:00-08:00. The battery
 *     watchdog taught this the hard way: alerting into unattended hours is
 *     measurably worthless (0 of 3 overnight, 7 of 7 by day).
 *   - RECORD EVERY RUN, INCLUDING THE SILENT ONES. A check that only writes a
 *     record when it speaks is indistinguishable from a check that is not
 *     running — which is exactly how the health pump hid for two weeks. Every
 *     run stores a reason, so "it has been quiet" can always be read as either
 *     "correctly silent" or "broken".
 *   - SAY WHICH SINK IT CAME OUT OF. The X10 drops to the Pi's built-in jack
 *     without saying so; if a check-in plays into a 3.5mm jack nobody is near,
 *     the report must show that rather than claim the living room heard it.
 */
import * as presence from "./presence.ts";
import * as speech from "./speech.ts";
import * as pwRouter from "./pwRouter.ts";
import { durableStore } from "./durableStore.ts";

const DATA_DIR = new URL("../.data/", import.meta.url);

export type Outcome = "spoke" | "skipped-away" | "skipped-quiet" | "skipped-speaking" | "failed";

export interface CheckinReport {
  at: number;
  outcome: Outcome;
  /** What it said, or why it did not. Always populated. */
  text: string;
  /** Which audio sink actually carried it, and the room that implies. */
  sink?: string;
  room?: string;
  /** How long compose+speak took, so a slow model shows up as a number. */
  ms?: number;
  /** Facts the line was built from, so a wrong statement can be traced. */
  context?: Record<string, unknown>;
  /** True when the line came from the local composer because the model failed.
   *  It still SPOKE - that is the point - but the reason is kept so a run of
   *  degraded check-ins is visible rather than looking like normal service. */
  degraded?: boolean;
  /** The model error that forced the fallback, verbatim and trimmed. */
  modelError?: string;
}

const store = durableStore<CheckinReport[]>(DATA_DIR, "checkins.json", "checkins");
const CAP = 60;
let reports: CheckinReport[] = (() => {
  const s = store.load([]);
  return Array.isArray(s) ? s.slice(-CAP) : [];
})();

export function log(limit = 20): CheckinReport[] {
  return reports.slice(-Math.max(1, Math.min(limit, CAP))).reverse();
}

export function lastRun(): CheckinReport | undefined {
  return reports[reports.length - 1];
}

function record(r: CheckinReport): void {
  reports.push(r);
  if (reports.length > CAP) reports = reports.slice(-CAP);
  try { store.save(reports); } catch {}
  console.log(
    `[checkin] ${r.outcome}${r.degraded ? " (local)" : ""}` +
    (r.room ? ` room=${r.room}` : "") +
    (r.sink ? ` sink=${r.sink}` : "") +
    (r.ms ? ` ${r.ms}ms` : "") +
    ` :: ${r.text.slice(0, 120)}`,
  );
}

/** Map a PipeWire sink to a human room. One speaker today, so this is small on
 *  purpose — but it is a map, not a hardcoded string, because the moment a
 *  second speaker exists the report must not keep saying "Living Room". */
const SINK_ROOMS: Array<[RegExp, string]> = [
  [/X10|bluez/i, "Living Room"],
  [/Built-?in|analog|alsa/i, "Living Room (Pi jack)"],
];

function roomForSink(sink: string): string {
  for (const [re, room] of SINK_ROOMS) if (re.test(sink)) return room;
  return "Unknown room";
}

async function currentSink(): Promise<{ sink: string; room: string }> {
  try {
    const st = await pwRouter.status();
    const name = st?.default || "";
    const pretty = st?.sinks?.find((s: any) => s?.name === name)?.description || name;
    return { sink: pretty || "unknown", room: roomForSink(`${name} ${pretty}`) };
  } catch {
    return { sink: "unknown", room: "Unknown room" };
  }
}

const QUIET_START = Number(process.env.OPEN_HOME_CHECKIN_QUIET_START ?? 23);
const QUIET_END = Number(process.env.OPEN_HOME_CHECKIN_QUIET_END ?? 8);

function inQuietHours(d = new Date()): boolean {
  const h = d.getHours();
  // Wraps midnight, so this cannot be a single comparison.
  return QUIET_START > QUIET_END ? h >= QUIET_START || h < QUIET_END : h >= QUIET_START && h < QUIET_END;
}

/** Everything the line is allowed to be built from. Gathered by the caller and
 *  passed in, so this module does not reach into every subsystem itself and
 *  become impossible to test. */
export interface HomeFacts {
  people: Array<{ name: string; home: boolean; sinceMs: number }>;
  lightsOn?: number;
  lightsTotal?: number;
  tempF?: number | null;
  targetF?: number | null;
  playing?: boolean;
  nowPlaying?: string | null;
  motionLastMs?: number | null;
  todos?: string[];
  allLocked?: boolean;
}

/**
 * Build a check-in line from the facts alone, with no model involved.
 *
 * Deliberately plain. The goal is not to imitate the model, it is to be TRUE
 * and to still be a voice in the room when the API is down or unpaid.
 */
export function localCompose(f: HomeFacts, now = new Date()): string {
  const hour = now.getHours();
  const part = hour < 12 ? "morning" : hour < 18 ? "afternoon" : "evening";
  const here = f.people.filter((p) => p.home).map((p) => p.name);
  const bits: string[] = [];

  bits.push(here.length === 1 ? `Good ${part}, ${here[0]}.` : `Good ${part}.`);

  if (typeof f.tempF === "number") {
    bits.push(typeof f.targetF === "number" && f.targetF !== f.tempF
      ? `It's ${f.tempF} degrees, heading for ${f.targetF}.`
      : `It's ${f.tempF} degrees.`);
  }
  if (typeof f.lightsOn === "number" && typeof f.lightsTotal === "number" && f.lightsTotal > 0) {
    bits.push(f.lightsOn === 0
      ? "All the lights are off."
      : `${f.lightsOn} of ${f.lightsTotal} lights are on.`);
  }
  if (f.playing && f.nowPlaying) bits.push(`${f.nowPlaying} is playing.`);
  if (f.allLocked === false) bits.push("Something is still unlocked.");
  if (f.todos && f.todos.length) {
    bits.push(f.todos.length === 1
      ? `One thing on your list: ${f.todos[0]}.`
      : `${f.todos.length} things on your list, starting with ${f.todos[0]}.`);
  }
  // Never return an empty string: silence is the failure this exists to avoid.
  if (bits.length === 1) bits.push("Nothing needs you right now.");
  return bits.join(" ");
}

function hhmm(ms: number): string {
  const mins = Math.max(0, Math.round(ms / 60000));
  if (mins < 60) return `${mins} minutes`;
  const h = Math.floor(mins / 60);
  const m = mins % 60;
  return m ? `${h}h ${m}m` : `${h} hours`;
}

/** The prompt. Deliberately narrow: this is a spoken sentence or three in a
 *  room, not a dashboard read aloud. The arrival greeting already learned that
 *  walking through a door is not the moment for a device list. */
export function buildPrompt(f: HomeFacts, now = new Date()): string {
  const here = f.people.filter((p) => p.home);
  const lines: string[] = [];
  lines.push(`Time: ${now.toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" })}.`);
  if (here.length) {
    lines.push(`Home: ${here.map((p) => `${p.name} (${hhmm(Date.now() - p.sinceMs)})`).join(", ")}.`);
  } else lines.push("Home: nobody.");
  if (f.lightsTotal) lines.push(`Lights: ${f.lightsOn ?? 0} of ${f.lightsTotal} on.`);
  if (f.tempF != null) lines.push(`Temperature: ${f.tempF}F, target ${f.targetF ?? "?"}F.`);
  lines.push(`Music: ${f.playing ? `playing ${f.nowPlaying ?? "something"}` : "nothing playing"}.`);
  if (f.motionLastMs) lines.push(`Last motion: ${hhmm(Date.now() - f.motionLastMs)} ago.`);
  if (f.allLocked === false) lines.push("Doors: something is unlocked.");
  if (f.todos?.length) lines.push(`Open todos: ${f.todos.slice(0, 3).join("; ")}.`);

  return [
    "You are a home assistant speaking a short check-in OUT LOUD in the room.",
    "Two or three sentences, maximum 55 words. Conversational, not a status dump.",
    "Lead with whatever is actually notable; if nothing is notable, say so briefly and stop.",
    "Do not list devices. Do not read numbers you were not given. Never invent anything.",
    "No markdown, no emoji - this is being spoken.",
    "",
    "Facts:",
    ...lines,
  ].join("\n");
}

type Composer = (prompt: string) => Promise<string>;

/** Run one check-in. Exported so it can be fired on demand from an endpoint,
 *  which is also how it gets tested without waiting three hours. */
export async function runOnce(
  facts: HomeFacts,
  compose: Composer,
  opts: { force?: boolean } = {},
): Promise<CheckinReport> {
  const t0 = Date.now();

  if (!opts.force && !presence.anyoneHome()) {
    const r: CheckinReport = { at: t0, outcome: "skipped-away", text: "Nobody home - stayed quiet." };
    record(r); return r;
  }
  if (!opts.force && inQuietHours()) {
    const r: CheckinReport = {
      at: t0, outcome: "skipped-quiet",
      text: `Quiet hours (${QUIET_START}:00-${QUIET_END}:00) - stayed quiet.`,
    };
    record(r); return r;
  }
  if (speech.speaking()) {
    // Talking over the previous utterance is worse than skipping one slot.
    const r: CheckinReport = { at: t0, outcome: "skipped-speaking", text: "Already speaking - skipped this slot." };
    record(r); return r;
  }

  const where = await currentSink();
  try {
    // The model is an ENHANCEMENT, not a dependency. Three check-ins in a row
    // failed outright today - two model timeouts and a `gemini HTTP 402` when
    // the Google credits ran out - and the house simply went silent. A spoken
    // check-in whose whole job is "say something every three hours" must not
    // be killable by someone else's billing, so a failed compose now falls
    // back to a line built locally from the same facts.
    let text = "";
    let degraded = false;
    let modelError: string | undefined;
    try {
      text = (await compose(buildPrompt(facts))).trim();
      if (!text) throw new Error("composer returned nothing");
    } catch (e) {
      modelError = ((e as Error)?.message || String(e)).slice(0, 200);
      text = localCompose(facts);
      degraded = true;
      console.warn(`[checkin] model unavailable, speaking locally :: ${modelError}`);
    }
    await speech.speak(text);
    const r: CheckinReport = {
      at: t0, outcome: "spoke", text, sink: where.sink, room: where.room,
      ms: Date.now() - t0, degraded, modelError,
      context: {
        home: facts.people.filter((p) => p.home).map((p) => p.name),
        lightsOn: facts.lightsOn, tempF: facts.tempF, playing: facts.playing,
      },
    };
    record(r); return r;
  } catch (e) {
    const r: CheckinReport = {
      at: t0, outcome: "failed", sink: where.sink, room: where.room,
      ms: Date.now() - t0,
      text: `Check-in failed: ${(e as Error)?.message || String(e)}`.slice(0, 300),
    };
    record(r); return r;
  }
}

let timer: ReturnType<typeof setInterval> | null = null;
export const EVERY_MS = Number(process.env.OPEN_HOME_CHECKIN_MS ?? 3 * 60 * 60 * 1000);

/* The gatherer and composer are kept so that EVERY path - the timer and the
 * manual /checkins/run - builds facts the same way.
 *
 * They were not, and it mattered: the route assembled its own facts from
 * home.summary(), so fixing the light counts in the scheduled gatherer left
 * the manual run unchanged. Worse, the manual run is what I was using to
 * verify the feature, so I was testing a path production never takes. Two
 * copies of "what is true about the house" is one copy too many. */
let gatherFn: (() => Promise<HomeFacts>) | null = null;
let composeFn: Composer | null = null;

/** The same facts the scheduled check-in uses. Throws if start() has not run. */
export async function facts(): Promise<HomeFacts> {
  if (!gatherFn) throw new Error("checkin.start() has not run; no gatherer registered");
  return gatherFn();
}

export function composer(): Composer {
  if (!composeFn) throw new Error("checkin.start() has not run; no composer registered");
  return composeFn;
}

export function start(gather: () => Promise<HomeFacts>, compose: Composer): void {
  gatherFn = gather;
  composeFn = compose;
  if (timer) return;
  const tick = async () => {
    try { await runOnce(await gather(), compose); }
    catch (e) { record({ at: Date.now(), outcome: "failed", text: `gather failed: ${(e as Error)?.message}` }); }
  };
  // No immediate run on boot: the hub restarts often during development and a
  // greeting on every restart is how an assistant becomes something you mute.
  timer = setInterval(tick, EVERY_MS);
  console.log(`[checkin] scheduled every ${Math.round(EVERY_MS / 60000)}m, quiet ${QUIET_START}:00-${QUIET_END}:00`);
}

export function nextRunAtMs(): number | null {
  return timer ? Date.now() + EVERY_MS : null;
}
