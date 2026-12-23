/**
 * open-home greeting agent — the house saying hello when you open the app.
 *
 * Deliberately a SEPARATE agent from the presence welcome in index.ts. That one
 * fires when someone ARRIVES home, over Wi-Fi presence — walking through the
 * door. This one fires when the app is OPENED, which is a different moment: you
 * might already be home, on the couch, reaching for your phone. Keeping them
 * apart means each can have its own voice and its own cadence without one
 * stepping on the other.
 *
 * It composes a short, time-of-day-aware spoken greeting — reusing a "greeting"
 * briefing when one is defined (so the house's own voice and profile flow
 * through), falling back to the conversational brain, and finally to a clean
 * deterministic line built from the profile name and the hour. Then it speaks
 * it through the same hub speech primitive every other surface uses.
 *
 * Debounced: opening the app three times in a minute should greet you once, not
 * three times over each other. The debounce window is in-module state — the
 * agent is a singleton for the life of the hub, like presence.
 */
import * as speech from "./speech.ts";
import * as voiceagent from "./voiceagent.ts";
import * as briefings from "./briefings.ts";
import * as profile from "./profile.ts";

export interface GreetResult {
  /** The greeting text, whether or not it was spoken. */
  text: string;
  /** True if it was actually sent to the speaker (TTS enabled and not debounced). */
  spoken: boolean;
}

export interface GreetOpts {
  /** Skip the debounce and greet regardless of how recently we last did. */
  force?: boolean;
}

// Repeated app opens within this window reuse the last greeting silently rather
// than talking over themselves. One open is one greeting; a pocket-launch loop
// is still one greeting.
const DEBOUNCE_MS = Number(process.env.OPEN_HOME_GREETING_DEBOUNCE_MS ?? 60_000);

/** Morning / afternoon / evening / night, from the local hour. */
function timeOfDay(hour = new Date().getHours()): briefings.TimeOfDay {
  if (hour < 5) return "night";
  if (hour < 12) return "morning";
  if (hour < 17) return "afternoon";
  if (hour < 22) return "evening";
  return "night";
}

/**
 * Clean deterministic greeting — no LLM, no network, never throws.
 *
 * The floor under everything else: if briefings and the voice agent are both
 * unavailable (no key configured on a fresh box), the house still says
 * something warm and correct rather than nothing.
 */
function fallbackGreeting(): string {
  const p = profile.get();
  const name = p.name ? `, ${p.name}` : "";
  const tod = timeOfDay();
  const line =
    tod === "night" ? `Still up${name}?` :
    tod === "morning" ? `Good morning${name}.` :
    tod === "afternoon" ? `Good afternoon${name}.` :
    `Good evening${name}.`;
  return line;
}

/**
 * Compose the greeting text, best available source first.
 *
 *   1. A "greeting" briefing, if one is defined for this time of day — that is
 *      the house's own configured voice, and it flows the profile through.
 *   2. The conversational brain, asked for one warm spoken line.
 *   3. The deterministic fallback above.
 *
 * Any failure in (1) or (2) falls through to the next, so a dead key or a
 * timed-out LLM never leaves the app open with silence where a hello should be.
 */
async function composeText(): Promise<string> {
  const tod = timeOfDay();

  // (1) A greeting-shaped briefing: one whose first section is a greeting, for
  // this time of day. `forTimeOfDay` already filters to enabled briefings.
  try {
    const b = briefings.forTimeOfDay(tod);
    if (b && b.sections.some((s) => s.type === "greeting")) {
      const { text } = await briefings.compose(b);
      if (text.trim()) return text.trim();
    }
  } catch { /* fall through to the brain */ }

  // (2) The conversational brain — a single warm spoken line, no device status.
  if (voiceagent.enabled()) {
    try {
      const p = profile.get();
      const who = p.name ? ` ${p.name}` : "";
      const r = await voiceagent.runAgent(
        `It is the ${tod}. I just opened the home app. Greet me${who} in one short, warm spoken sentence — no questions, no status report, no device readout.`,
      );
      const reply = String(r?.reply ?? "").trim();
      if (reply) return reply;
    } catch { /* fall through to the deterministic line */ }
  }

  // (3) The floor.
  return fallbackGreeting();
}

export class GreetingAgent {
  // Last time we actually spoke a greeting, for the debounce. 0 = never.
  private lastGreetedAt = 0;

  /**
   * Greet. Composes the text, speaks it when TTS is enabled and the debounce
   * window has passed, and returns both the text and whether it was spoken.
   *
   * Never throws for the ordinary reasons (TTS disabled, debounced, LLM down):
   * the caller is a fire-and-forget app-open hook, so a thrown error there is
   * just a lost greeting with a stack trace. It returns the text regardless so
   * a client could show it even on a muted box.
   */
  async greet(opts: GreetOpts = {}): Promise<GreetResult> {
    const now = Date.now();
    const debounced = !opts.force && now - this.lastGreetedAt < DEBOUNCE_MS;

    const text = await composeText();

    // TTS off (no key on a fresh box) or debounced: hand back the text, say
    // nothing out loud, do not touch the debounce clock.
    if (!speech.enabled() || debounced) {
      return { text, spoken: false };
    }

    // Not awaited: a composed greeting can be a couple of sentences of audio,
    // and the app-open request should not hang on the speaker finishing. Mirror
    // the /speak route, which fire-and-forgets for the same reason.
    this.lastGreetedAt = now;
    speech.speak(text).catch(() => {});
    return { text, spoken: true };
  }
}
