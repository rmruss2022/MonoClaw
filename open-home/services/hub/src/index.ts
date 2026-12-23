/**
 * open-home hub — entry point.
 *
 * Zero-dependency skeleton so the repo runs on a fresh checkout with just Node 20+.
 * As the project grows this gets swapped for Fastify + a real MQTT bus (see ARCHITECTURE.md),
 * but the shape — HTTP API + realtime + agent loop + device bus — stays the same.
 *
 * Serves both the JSON API and the dashboard (apps/app) from the same origin, so the
 * UI needs no CORS and there is a single URL to hit.
 */
import { createServer } from "node:http";
import { createServer as createHttpsServer } from "node:https";
import { readFile, appendFile, mkdir } from "node:fs/promises";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { EventBus } from "./bus.ts";
import { Agent } from "./agent.ts";
import { docsIndexHtml, docPageHtml } from "./docs.ts";
import * as home from "./home.ts";
import * as ai from "./ai.ts";
import * as voiceagent from "./voiceagent.ts";
import * as speech from "./speech.ts";
import * as audio from "./audio.ts";
import * as spotify from "./spotify.ts";
import * as recipes from "./recipes.ts";
import * as cooking from "./cooking.ts";
import * as curator from "./curator.ts";
import * as speakerService from "./speakerService.ts";
import * as localAudio from "./localAudio.ts";
import * as calibration from "./calibration.ts";
import * as snapcast from "./snapcast.ts";
import * as pwRouter from "./pwRouter.ts";
import * as lights from "./lights.ts";
import * as party from "./party.ts";
import * as localLights from "./localLights.ts";
import * as hub from "./hub.ts";
import * as climate from "./climate.ts";
import * as localClimate from "./localClimate.ts";
import * as devEmulator from "./devEmulator.ts";
import * as auth from "./auth.ts";
import * as proximity from "./proximity.ts";
import * as ring from "./ring.ts";
import * as health from "./health.ts";
import * as daily from "./daily.ts";
import * as presence from "./presence.ts";
import * as checkin from "./checkin.ts";
import * as connectivity from "./connectivity.ts";
import { execFile as _execFile } from "node:child_process";

const PORT = Number(process.env.OPEN_HOME_PORT ?? 4700);
/**
 * Where recorded gesture clips land. Outside the repo on purpose — this is
 * captured data, not source, and a `git clean` during a debugging session
 * should not throw away an afternoon of someone tapping their own finger.
 */
const RING_DATA_DIR =
  process.env.OPEN_HOME_RING_DATA ?? join(process.env.HOME ?? "/tmp", ".openhome", "ring-data");
// The account/identity service. The hub proxies email+password sign-in to it so
// home.bedrock.casa is the ONE site — the cloud stays an invisible backend.
const CLOUD_URL = process.env.OPEN_HOME_CLOUD_URL || "https://openhome-cloud-production.up.railway.app";
// The TV content-router. The hub proxies the web TV tab to it with the user's
// existing session (oh_auth), so the TV tab needs no second login.
const TV_ROUTER_URL = process.env.OPEN_HOME_TV_URL || "https://openhome-tv-production.up.railway.app";
const HTTPS_PORT = Number(process.env.OPEN_HOME_HTTPS_PORT ?? 4443);
// Dev mode gates in-app test tooling (e.g. the emulated "test thermostat" button).
// Off by default; enable with OPEN_HOME_DEV=1.
const DEV = process.env.OPEN_HOME_DEV === "1";
const DASHBOARD = new URL("../../../apps/app/index.html", import.meta.url);
const CONTROL = new URL("../../../apps/app/control.html", import.meta.url);
const MUSIC = new URL("../../../apps/app/music.html", import.meta.url);
const SPEAKERS = new URL("../../../apps/app/speakers.html", import.meta.url);
const LIGHTS = new URL("../../../apps/app/lights.html", import.meta.url);
const SETUP = new URL("../../../apps/app/setup.html", import.meta.url);
const CLIMATE = new URL("../../../apps/app/climate.html", import.meta.url);
// Liquid Glass room view (DESIGN-GLASS.md). New visual language; served
// alongside the existing pages rather than replacing them, so the old control
// surface keeps working while this one is proven on real rooms.
const GLASS = new URL("../../../apps/app/glass.html", import.meta.url);
// Single-page app shell. Served for EVERY in-app route so deep links and
// refreshes work; the client router reads location.pathname and mounts the
// matching screen. Each tab used to be its own document, which made switching
// tabs a full page load - backdrop re-downloaded, state re-fetched, white
// flash. The -classic routes stay separate documents on purpose.
const SHELL = new URL("../../../apps/app/shell.html", import.meta.url);
const SHELL_ROUTES = new Set([
  "/", "/app", "/control", "/control.html",
  "/lights", "/lights.html", "/climate", "/climate.html",
  "/music", "/music.html", "/speakers", "/speakers.html",
  "/glass", "/glass.html", "/room",
  "/house", "/house.html", "/tvremote",
]);
// The pre-Liquid-Glass climate page, kept reachable at /climate-classic so the
// redesign never costs a working surface.
const CLIMATE_CLASSIC = new URL("../../../apps/app/climate-classic.html", import.meta.url);
const LIGHTS_CLASSIC = new URL("../../../apps/app/lights-classic.html", import.meta.url);
const MUSIC_CLASSIC = new URL("../../../apps/app/music-classic.html", import.meta.url);
const SPEAKERS_CLASSIC = new URL("../../../apps/app/speakers-classic.html", import.meta.url);
const CONTROL_CLASSIC = new URL("../../../apps/app/control-classic.html", import.meta.url);
const HEALTH = new URL("../../../apps/app/health.html", import.meta.url);
const COOKING = new URL("../../../apps/app/cooking.html", import.meta.url);
const TV = new URL("../../../apps/app/tv.html", import.meta.url);

function numParam(v: string | null, min: number, max: number): number | undefined { if (v == null || v === "") return undefined; const n = Number(v); if (!Number.isFinite(n)) return undefined; return Math.min(max, Math.max(min, Math.round(n))); }
function readBody(req: import("node:http").IncomingMessage): Promise<string> {
  return new Promise((resolve) => {
    let data = "";
    req.on("data", (c) => { data += c; if (data.length > 8e6) req.destroy(); });
    req.on("end", () => resolve(data));
    req.on("error", () => resolve(""));
  });
}

const bus = new EventBus();
const agent = new Agent(bus);
void spotify.load(); // restore Spotify sign-in from disk if present

// Cooking timers announce themselves on the bus when they finish.
cooking.onTimerDone((t, s) => {
  bus.publish({ type: "cooking.timer.done", ts: Date.now(), payload: { label: t.label, recipe: s.recipeTitle } });
});

// Heartbeat so the event feed isn't empty on first run.
setInterval(() => {
  bus.publish({ type: "hub.heartbeat", ts: Date.now(), payload: { ok: true } });
}, 15_000);

// Ambient simulator — the mock house nudges itself so the feed feels like a real home.
setInterval(() => {
  const ev = home.simulateTick(Date.now());
  if (ev) bus.publish({ type: ev.type, ts: Date.now(), payload: ev.payload });
}, 12_000);

// Advance the music playhead so the now-playing UI feels live.
setInterval(() => audio.tick(2_000), 2_000);

// Mirror Spotify's real playback into Now Playing when signed in. (Skipped while
// rate-limited so we don't pile onto a 429.)
setInterval(async () => {
  if (!spotify.connected() || spotify.rateLimited()) return;
  try { const np = await spotify.currentlyPlaying(); if (np) audio.applySpotifyPlayback(np); } catch {}
}, 12_000);

// Keep the live Connect devices (Mac/iPhone/…) synced into the speaker model.
speakerService.refresh().catch(() => {});
setInterval(() => { if (!spotify.rateLimited()) speakerService.refresh().catch(() => {}); }, 15_000);

// Maintain onboarded local Wi-Fi/Bluetooth speakers — reconnect on drop.
setInterval(() => { localAudio.maintain().catch(() => {}); }, 15_000);

// Maintain onboarded local lights (ESPHome/Matter) — reconnect on drop.
setInterval(() => { localLights.maintain().catch(() => {}); }, 15_000);

// Who is home, over Wi-Fi. Not room detection — one hub cannot do rooms — but
// present/away with no extra hardware.
presence.onArrival(async (p) => {
  // Greet an arrival out loud. Deliberately brief and not a status report:
  // walking through the door is not the moment for a list of devices.
  try {
    const hour = new Date().getHours();
    const part = hour < 12 ? "morning" : hour < 17 ? "afternoon" : "evening";
    const open = (await personalTodos()).slice(0, 2);
    const tail = open.length ? ` You've still got ${open.join(" and ")}.` : "";
    await speech.speak(`Welcome home, ${p.name}. Hope the ${part} went well.${tail}`);
  } catch (e) { console.log("[presence] greeting failed:", (e as Error)?.message); }
});
presence.start();

/* Periodic spoken check-in. Gated inside checkin.ts on presence and quiet
   hours; every run is recorded, including the silent ones, so "it has been
   quiet" can be read as correctly-silent rather than broken. */
checkin.start(
  async () => {
    const s: any = home.summary();
    const people = presence.list().map((p: any) => ({
      name: p.name, home: !!p.home, sinceMs: Number(p.since) || Date.now(),
    }));
    let nowPlaying: string | null = null;
    try {
      const st: any = await spotify.state();
      if (st?.item) nowPlaying = `${st.item.name ?? ""} by ${st.item.artist ?? ""}`.trim();
    } catch {}
    let todos: string[] = [];
    try { todos = await personalTodos(); } catch {}

    // home.summary() counts only its own device model, which has NO onboarded
    // ESPHome/Matter bulbs in it - it reports lightsTotal 0 while a real bulb
    // is visibly on, so the spoken check-in never mentioned the lights and the
    // room view showed none. The lights module is the authority on lights.
    let lightsOn = s?.lightsOn ?? 0;
    let lightsTotal = s?.lightsTotal ?? 0;
    try {
      const ls: any[] = (lights.state() as any)?.lights ?? [];
      if (ls.length) {
        lightsOn = ls.filter((l) => l.on).length;
        lightsTotal = ls.length;
      }
    } catch {}

    return {
      people,
      lightsOn, lightsTotal,
      tempF: s?.temp ?? null, targetF: s?.target ?? null,
      playing: !!s?.anyPlaying, nowPlaying,
      allLocked: s?.allLocked,
      todos,
    };
  },
  (prompt) => voiceagent.composeText(prompt),
);

/** Open todo titles for the welcome-home line. Best effort. */
async function personalTodos(): Promise<string[]> {
  try {
    const r = await fetch("https://dash.bedrock.casa/api/todo", { signal: AbortSignal.timeout(4000) });
    const j: any = await r.json();
    return (j?.todos ?? []).filter((t: any) => !t.done).map((t: any) => String(t.text)).filter(Boolean);
  } catch { return []; }
}

// Maintain onboarded thermostats (ESPHome/Matter) — reconnect on drop.
setInterval(() => { localClimate.maintain().catch(() => {}); }, 15_000);

// Mirror agent/scene thermostat changes onto the real primary thermostat.
setInterval(() => { climate.syncMockToPrimary().catch(() => {}); }, 4_000);

// Poll the Snapcast server (synchronized multi-room), if one is running.
snapcast.refresh().catch(() => {});
setInterval(() => { snapcast.refresh().catch(() => {}); }, 20_000);

function spotifyHint(m: string): string {
  if (m.includes("rate_limited")) return "Spotify is rate-limiting us — pausing a moment, try again shortly.";
  if (m.includes("no_device") || m.includes("404")) return "no_device";
  if (m.includes("403")) return "Spotify needs Premium for remote playback.";
  return "Couldn't reach Spotify — try again.";
}
function json(res: import("node:http").ServerResponse, body: unknown, code = 200): void {
  res.statusCode = code;
  res.setHeader("Content-Type", "application/json");
  res.end(JSON.stringify(body));
}

function parseObjectBody(body: string): Record<string, unknown> | null { try { const v = JSON.parse(body || "{}"); return v && typeof v === "object" && !Array.isArray(v) ? (v as Record<string, unknown>) : null; } catch { return null; } }

const handler = async (req: import("node:http").IncomingMessage, res: import("node:http").ServerResponse) => {
  const url = (req.url ?? "/").split("?")[0];

  // --- Access gate ---------------------------------------------------------
  // When a passphrase is configured the hub is private: every route except the
  // login flow and /health requires a valid signed session cookie. Disabled
  // automatically when OPEN_HOME_PASSWORD is unset (fresh local dev).
  if (auth.enabled()) {
    // Optional network allowlist (CF-Connecting-IP) — a belt-and-suspenders
    // layer on top of the passphrase. No-op unless OPEN_HOME_ALLOW_IPS is set.
    if (auth.ipBlocked(req)) {
      res.statusCode = 403;
      res.setHeader("Content-Type", "text/plain; charset=utf-8");
      // Tell the caller WHICH address was refused. It is their own IP, so
      // there is nothing to leak, and without it a locked-out owner has no
      // way to say what needs allowing - the page just says no forever.
      res.end(
        "Forbidden — this home only accepts connections from approved networks.\n" +
        `Your address: ${auth.clientIp(req)}\n`,
      );
      return;
    }
    if (url === "/login") {
      if (req.method === "POST") {
        const body = await readBody(req);
        const pw = new URLSearchParams(body).get("password") ?? "";
        // Native/API clients ask for JSON and get the session token in the body
        // (they replay it as the oh_auth cookie); browsers get the usual redirect.
        const wantsJson = (req.headers.accept ?? "").includes("application/json");
        const ok = auth.checkPassword(pw);
        if (ok) {
          const token = auth.makeToken();
          res.setHeader("Set-Cookie", auth.setCookieHeader(token));
          if (wantsJson) {
            json(res, { ok: true, token });
          } else {
            res.statusCode = 302;
            res.setHeader("Location", "/");
            res.end();
          }
        } else if (wantsJson) {
          json(res, { ok: false, error: "bad_password" }, 401);
        } else {
          res.statusCode = 401;
          res.setHeader("Content-Type", "text/html; charset=utf-8");
          res.setHeader("Cache-Control", "no-store");
          res.end(auth.loginPage("Wrong passphrase. Try again."));
        }
        return;
      }
      res.statusCode = 200;
      res.setHeader("Content-Type", "text/html; charset=utf-8");
      res.setHeader("Cache-Control", "no-store");
      res.end(auth.loginPage());
      return;
    }
    if (url === "/logout") {
      res.statusCode = 302;
      res.setHeader("Set-Cookie", auth.clearCookieHeader());
      res.setHeader("Location", "/login");
      res.end();
      return;
    }
    // Account sign-in (email+password) — proxied to the cloud identity service so
    // this one site handles it. On success we store the home grant as oh_auth.
    if (url === "/account-login" && req.method === "POST") {
      let email = "", password = "";
      try { const p = JSON.parse((await readBody(req)) || "{}"); email = String(p.email ?? ""); password = String(p.password ?? ""); } catch {}
      try {
        const lr = await fetch(`${CLOUD_URL}/api/login`, {
          method: "POST", headers: { "Content-Type": "application/json", Accept: "application/json" },
          body: JSON.stringify({ email, password }),
        });
        const lj: any = await lr.json().catch(() => ({}));
        if (!lj.ok || !lj.token) { json(res, { ok: false, error: "bad_login" }, 401); return; }
        const hr = await fetch(`${CLOUD_URL}/api/home`, { headers: { Authorization: `Bearer ${lj.token}` } });
        const hj: any = await hr.json().catch(() => ({}));
        if (!hj.ok || !hj.homeToken) { json(res, { ok: false, error: "no_home" }, 400); return; }
        res.setHeader("Set-Cookie", auth.setCookieHeader(hj.homeToken));
        json(res, { ok: true });
      } catch {
        json(res, { ok: false, error: "cloud_unreachable" }, 502);
      }
      return;
    }
    // Single sign-on hand-off from the openhome-cloud control-plane. The cloud
    // app signs the user in, then hands them here with a valid home token; we
    // store it as the session cookie and drop them into the house — no passphrase.
    if (url === "/sso") {
      let token = "";
      if (req.method === "POST") {
        token = new URLSearchParams(await readBody(req)).get("token") ?? "";
      } else {
        token = new URL(req.url ?? "/", "http://x").searchParams.get("token") ?? "";
      }
      res.statusCode = 302;
      if (auth.validHomeToken(token)) {
        res.setHeader("Set-Cookie", auth.setCookieHeader(token));
        res.setHeader("Location", "/");
      } else {
        res.setHeader("Location", "/login");
      }
      res.end();
      return;
    }
    // Reachable without credentials, by design. A brand-new app has no login
    // yet, so discovery has to work before auth does — the same bargain every
    // Chromecast and Sonos makes with its LAN.
    //
    // What these can leak: the hub's name, its addresses, and a 6-character
    // code that expires in 10 minutes and is single-use. What they cannot do:
    // read or change anything in the house. Claiming a code links an app to a
    // home; it does not grant device control, which still needs the home token.
    const PUBLIC_PATHS = ["/health", "/hub/pair", "/hub/pair/claim", "/hub/connectivity"];
    if (!PUBLIC_PATHS.includes(url.split("?")[0]) && !auth.cookieAuthed(req)) {
      const accept = req.headers.accept ?? "";
      if (accept.includes("text/html")) {
        res.statusCode = 302;
        res.setHeader("Location", "/login");
        res.end();
      } else {
        json(res, { error: "unauthorized", login: "/login" }, 401);
      }
      return;
    }
  }

  // Home = the control surface (same-origin UI)
  if (url === "/") {
    try {
      const html = await readFile(CONTROL, "utf8");
      res.statusCode = 200;
      res.setHeader("Content-Type", "text/html; charset=utf-8");
      res.setHeader("Cache-Control", "no-store");
      res.end(html);
      return;
    } catch {
      json(res, { error: "control_not_found" }, 500);
      return;
    }
  }

  // Legacy hub dashboard (status / devices / event stream)
  if (url === "/dashboard" || url === "/index.html") {
    try {
      const html = await readFile(DASHBOARD, "utf8");
      res.statusCode = 200;
      res.setHeader("Content-Type", "text/html; charset=utf-8");
      res.setHeader("Cache-Control", "no-store");
      res.end(html);
      return;
    } catch {
      json(res, { error: "dashboard_not_found" }, 500);
      return;
    }
  }

  // Voice/text agent — the AI brain drives the house; keyword NLU is the fallback.
  if (url === "/agent" && req.method === "POST") {
    const body = await readBody(req);
    let text = "";
    try { text = String(JSON.parse(body || "{}").text ?? ""); } catch {}
    // Real conversational agent (Claude via ccut gateway) — home control + web search.
    if (voiceagent.enabled() && text.trim()) {
      try {
        const r = await voiceagent.runAgent(text);
        console.log(`[agent] (ccut) in=${JSON.stringify(text)} actions=${JSON.stringify(r.actions)} reply=${JSON.stringify(r.reply)}`);
        json(res, { ok: true, heard: text, reply: r.reply, understood: r.understood, actions: r.actions, source: "agent", summary: home.summary(), listen: !!r.listen });
        return;
      } catch (e) { console.log("[agent] ccut error:", (e as Error)?.message); }
    }
    if (ai.aiEnabled()) {
      try {
        const r = await ai.aiText(text);
        const done = await ai.execute(r.actions);
        console.log(`[agent] in=${JSON.stringify(text)} model=${JSON.stringify(r.actions)} executed=${JSON.stringify(done)} reply=${JSON.stringify(r.reply)}`);
        done.forEach((a) => bus.publish({ type: `agent.${a.label}`, ts: Date.now(), payload: { via: "voice", text } }));
        json(res, { ok: true, heard: text, reply: r.reply, understood: done.length > 0, actions: done, source: "ai", summary: home.summary() });
        return;
      } catch (e) { console.log("[agent] AI error:", (e as Error)?.message); }
    }
    const r = home.respond(text);
    bus.publish({ type: r.action ? `agent.${r.action}` : "agent.unrecognized", ts: Date.now(), payload: { via: "voice", text } });
    json(res, { ok: true, heard: text, ...r, source: "keyword", summary: home.summary() });
    return;
  }

  // Say something on the room speaker. Any surface can make the house talk —
  // useful on its own, and the only way to check speech levels without firing
  // a whole scene.
  if (url === "/speak" && req.method === "POST") {
    if (!speech.enabled()) { json(res, { ok: false, error: "no_tts", provider: speech.provider() }, 503); return; }
    const body = await readBody(req);
    let text = "";
    try { text = String(JSON.parse(body || "{}").text ?? ""); } catch {}
    if (!text.trim()) { json(res, { ok: false, error: "empty_text" }, 400); return; }
    // Not awaited: a long passage would otherwise hold the request open for
    // the whole duration of the audio.
    speech.speak(text).catch(() => {});
    json(res, { ok: true, provider: speech.provider(), chars: text.length });
    return;
  }
  if (url === "/speak/stop" && req.method === "POST") { speech.stop(); json(res, { ok: true }); return; }
  // The voice client polls this between turns: reopening the mic while the
  // reply is still playing means transcribing ourselves.
  if (url === "/speak/status") { json(res, { speaking: speech.speaking() }); return; }
  // The voice client calls this the instant the wake word fires, so the music
  // drops while Matthew is talking rather than only once the reply starts.
  if (url === "/speak/listening" && req.method === "POST") {
    const body = await readBody(req);
    let on = true;
    try { on = JSON.parse(body || "{}").on !== false; } catch {}
    await speech.duckForListening(on);
    json(res, { ok: true, listening: on });
    return;
  }

  // Voice agent — real speech: browser sends captured audio, Gemini transcribes + acts.
  if (url === "/agent/audio" && req.method === "POST") {
    // Two separate capabilities: something must transcribe the speech, and
    // something must understand it. Claude does the second but cannot do the
    // first, so say which half is missing instead of a blanket "ai_disabled".
    if (!ai.sttEnabled()) { console.log("[agent/audio] rejected: no_speech_to_text"); json(res, { ok: false, error: "no_speech_to_text", reply: "No speech-to-text provider is configured on this hub." }, 503); return; }
    if (!ai.aiEnabled()) { console.log("[agent/audio] rejected: ai_disabled"); json(res, { ok: false, error: "ai_disabled" }, 503); return; }
    const body = await readBody(req);
    let audio = "", mime = "audio/webm";
    try { const p = JSON.parse(body || "{}"); audio = String(p.audio ?? ""); mime = String(p.mime ?? mime); } catch {}
    console.log(`[agent/audio] received b64bytes=${audio.length} mime=${mime}`);
    if (!audio) { json(res, { ok: false, error: "empty_audio", reply: "I didn't catch any audio — hold a moment longer." }, 200); return; }
    try {
      // Transcribe, then hand the words to the SAME brain /agent uses.
      // voiceagent drives the real onboarded lights, music and scenes; ai.execute
      // only touches the mock house, so audio commands used to report success
      // while nothing in the room changed.
      const tSTT = Date.now();
      const transcript = await ai.transcribe(audio, mime);
      console.log(`[agent/audio] stt ${Date.now() - tSTT}ms -> ${JSON.stringify(transcript).slice(0, 80)}`);
      if (!transcript) { json(res, { ok: true, transcript: "", reply: "I didn't catch that.", actions: [], source: "stt", summary: home.summary() }); return; }

      if (voiceagent.enabled()) {
        try {
          const tAgent = Date.now();
          const r = await voiceagent.runAgent(transcript);
          console.log(`[agent/audio] agent ${Date.now() - tAgent}ms actions=${JSON.stringify(r.actions)} listen=${!!r.listen}`);
          r.actions?.forEach?.((a: any) => bus.publish({ type: `agent.${a?.label ?? a}`, ts: Date.now(), payload: { via: "audio" } }));
          // Answer out loud on the room's speaker. Deliberately not awaited:
          // the morning report is a couple of minutes of audio, and the phone
          // should get its response immediately rather than after the speech.
          if (r.reply) speech.speak(r.reply).catch(() => {});
          json(res, { ok: true, transcript, reply: r.reply, understood: r.understood, actions: r.actions, source: "agent-audio", summary: home.summary(), spoken: speech.enabled(), listen: !!r.listen });
          return;
        } catch (e) { console.log("[agent/audio] voiceagent error:", (e as Error)?.message); }
      }

      const r = await ai.aiText(transcript);
      const done = await ai.execute(r.actions);
      console.log(`[agent/audio] transcript=${JSON.stringify(transcript)} model=${JSON.stringify(r.actions)} executed=${JSON.stringify(done)}`);
      done.forEach((a) => bus.publish({ type: `agent.${a.label}`, ts: Date.now(), payload: { via: "audio" } }));
      json(res, { ok: true, transcript, reply: r.reply, actions: done, source: "ai-audio", summary: home.summary() });
    } catch (e) {
      const m = (e as Error)?.message || "";
      console.log("[agent/audio] error:", m);
      json(res, { ok: false, error: "ai_error", reply: `Speech failed: ${m.slice(0, 120)}` }, 502);
    }
    return;
  }

  // Client-side voice diagnostics (so we can see where iOS mic capture fails).
  if (url === "/debug/voice" && req.method === "POST") {
    const body = await readBody(req);
    console.log("[voice-debug]", body.slice(0, 400));
    json(res, { ok: true });
    return;
  }

  // Radial gesture control surface
  // ---- single-page app shell -------------------------------------------
  // Must come before the individual page routes: those files still exist but
  // are no longer what the browser is given for a tab.
  if (SHELL_ROUTES.has(url)) {
    try {
      const html = await readFile(SHELL, "utf8");
      res.statusCode = 200;
      res.setHeader("Content-Type", "text/html; charset=utf-8");
      res.setHeader("Cache-Control", "no-store");
      res.end(html);
    } catch {
      json(res, { error: "shell_not_found" }, 500);
    }
    return;
  }
  if (url === "/control") {
    if (req.method === "POST") {
      const body = await readBody(req);
      let action = "unknown", angle: number | undefined;
      try { const p = JSON.parse(body || "{}"); action = String(p.action ?? "unknown"); angle = p.angle; } catch {}
      // Real devices first. home.control() only moves the mock house, so the
      // radial dial used to report success while the room stayed dark.
      let result: any = null;
      if (voiceagent.enabled()) {
        try { result = await voiceagent.runControl(action); }
        catch (e) { console.log("[control] real action failed:", (e as Error)?.message); }
      }
      // Keep the mock model in step either way: the UI reads its summary, and
      // keys with no hardware (cameras, doorbell) have nowhere else to go.
      const mock = home.control(action);
      // Say it out loud, not awaited — the morning report is minutes of audio
      // and the dial needs its snackbar back immediately.
      if (result?.say) { speech.speak(result.say).catch(() => {}); delete result.say; }
      result = result ? { ...mock, ...result } : mock;
      bus.publish({ type: `control.${action}`, ts: Date.now(), payload: { via: "radial", angle, ...result } });
      json(res, { ok: true, action, ...result, summary: home.summary() });
      return;
    }
    try {
      const html = await readFile(CONTROL, "utf8");
      res.statusCode = 200;
      res.setHeader("Content-Type", "text/html; charset=utf-8");
      res.setHeader("Cache-Control", "no-store");
      res.end(html);
    } catch {
      json(res, { error: "control_not_found" }, 500);
    }
    return;
  }

  // Music app (same-origin UI)
  if (url === "/music" || url === "/music.html") {
    try {
      const html = await readFile(MUSIC, "utf8");
      res.statusCode = 200;
      res.setHeader("Content-Type", "text/html; charset=utf-8");
      res.setHeader("Cache-Control", "no-store");
      res.end(html);
    } catch {
      json(res, { error: "music_not_found" }, 500);
    }
    return;
  }
  if (url === "/speakers" || url === "/speakers.html") {
    try {
      const html = await readFile(SPEAKERS, "utf8");
      res.statusCode = 200;
      res.setHeader("Content-Type", "text/html; charset=utf-8");
      res.setHeader("Cache-Control", "no-store");
      res.end(html);
    } catch {
      json(res, { error: "speakers_not_found" }, 500);
    }
    return;
  }
  if (url === "/lights" || url === "/lights.html") {
    try {
      const html = await readFile(LIGHTS, "utf8");
      res.statusCode = 200;
      res.setHeader("Content-Type", "text/html; charset=utf-8");
      res.setHeader("Cache-Control", "no-store");
      res.end(html);
    } catch {
      json(res, { error: "lights_not_found" }, 500);
    }
    return;
  }
  if (url === "/glass" || url === "/glass.html" || url === "/room") {
    try {
      const html = await readFile(GLASS, "utf8");
      res.statusCode = 200;
      res.setHeader("Content-Type", "text/html; charset=utf-8");
      res.setHeader("Cache-Control", "no-store");
      res.end(html);
    } catch {
      json(res, { error: "glass_not_found" }, 500);
    }
    return;
  }
  if (url === "/music-classic" || url === "/music-classic.html") {
    try {
      const html = await readFile(MUSIC_CLASSIC, "utf8");
      res.statusCode = 200;
      res.setHeader("Content-Type", "text/html; charset=utf-8");
      res.setHeader("Cache-Control", "no-store");
      res.end(html);
    } catch {
      json(res, { error: "music_classic_not_found" }, 500);
    }
    return;
  }
  if (url === "/speakers-classic" || url === "/speakers-classic.html") {
    try {
      const html = await readFile(SPEAKERS_CLASSIC, "utf8");
      res.statusCode = 200;
      res.setHeader("Content-Type", "text/html; charset=utf-8");
      res.setHeader("Cache-Control", "no-store");
      res.end(html);
    } catch {
      json(res, { error: "speakers_classic_not_found" }, 500);
    }
    return;
  }
  if (url === "/control-classic" || url === "/control-classic.html") {
    try {
      const html = await readFile(CONTROL_CLASSIC, "utf8");
      res.statusCode = 200;
      res.setHeader("Content-Type", "text/html; charset=utf-8");
      res.setHeader("Cache-Control", "no-store");
      res.end(html);
    } catch {
      json(res, { error: "control_classic_not_found" }, 500);
    }
    return;
  }
  if (url === "/lights-classic" || url === "/lights-classic.html") {
    try {
      const html = await readFile(LIGHTS_CLASSIC, "utf8");
      res.statusCode = 200;
      res.setHeader("Content-Type", "text/html; charset=utf-8");
      res.setHeader("Cache-Control", "no-store");
      res.end(html);
    } catch {
      json(res, { error: "lights_classic_not_found" }, 500);
    }
    return;
  }
  if (url === "/climate-classic" || url === "/climate-classic.html") {
    try {
      const html = await readFile(CLIMATE_CLASSIC, "utf8");
      res.statusCode = 200;
      res.setHeader("Content-Type", "text/html; charset=utf-8");
      res.setHeader("Cache-Control", "no-store");
      res.end(html);
    } catch {
      json(res, { error: "climate_classic_not_found" }, 500);
    }
    return;
  }
  if (url === "/climate" || url === "/climate.html") {
    try {
      const html = await readFile(CLIMATE, "utf8");
      res.statusCode = 200;
      res.setHeader("Content-Type", "text/html; charset=utf-8");
      res.setHeader("Cache-Control", "no-store");
      res.end(html);
    } catch {
      json(res, { error: "climate_not_found" }, 500);
    }
    return;
  }
  // TV content-router, served under this one front door. The browser "TV"
  // (/mock), the standalone remote (/remote) and every router API they call use
  // location.origin, so proxying these paths lets the whole TV stack live on
  // home.bedrock.casa instead of the raw Railway URL. The pages carry their own
  // router tokens in Authorization (passed through), and the SSE stream is piped
  // rather than buffered so the mock TV updates live.
  {
    const isTvRouter =
      url === "/mock" || url === "/remote" || url === "/remote/login" ||
      url === "/sticks" || url === "/trending" || url === "/route" || url === "/search" ||
      url.startsWith("/stick/") || url.startsWith("/sticks/") || url.startsWith("/title/");
    if (isTvRouter) {
      const fullPath = req.url ?? "/"; // keep the query string
      const method = req.method ?? "GET";
      const body = method === "POST" ? await readBody(req) : undefined;
      const isStream = url.startsWith("/stick/") && url.endsWith("/stream");
      const authz = req.headers["authorization"];
      try {
        const r = await fetch(`${TV_ROUTER_URL}${fullPath}`, {
          method,
          headers: {
            Accept: isStream ? "text/event-stream" : "*/*",
            ...(method === "POST" ? { "Content-Type": "application/json" } : {}),
            ...(authz ? { Authorization: String(authz) } : {}),
          },
          body,
        });
        if (isStream && r.body) {
          res.statusCode = r.status;
          res.setHeader("Content-Type", "text/event-stream");
          res.setHeader("Cache-Control", "no-store");
          res.setHeader("Connection", "keep-alive");
          const { Readable } = await import("node:stream");
          Readable.fromWeb(r.body as any).pipe(res);
          return;
        }
        const text = await r.text();
        res.statusCode = r.status;
        res.setHeader("Content-Type", r.headers.get("content-type") || "application/json");
        res.setHeader("Cache-Control", "no-store");
        res.end(text);
      } catch {
        json(res, { error: "tv_router_unreachable" }, 502);
      }
      return;
    }
  }
  // TV tab proxy: forward /tv/api/* to the content-router with the user's session
  // grant (oh_auth) as the Bearer token — no second login on the TV tab.
  if (url.startsWith("/tv/api/")) {
    const fullPath = (req.url ?? "/").slice("/tv/api".length); // keeps the query string
    const token = auth.parseCookies(req.headers.cookie)[auth.cookieName()] ?? "";
    const method = req.method ?? "GET";
    const body = method === "POST" ? await readBody(req) : undefined;
    try {
      const r = await fetch(`${TV_ROUTER_URL}${fullPath}`, {
        method,
        headers: { Accept: "application/json", "Content-Type": "application/json", Authorization: `Bearer ${token}` },
        body,
      });
      const text = await r.text();
      res.statusCode = r.status;
      res.setHeader("Content-Type", "application/json");
      res.setHeader("Cache-Control", "no-store");
      res.end(text);
    } catch {
      json(res, { error: "tv_router_unreachable" }, 502);
    }
    return;
  }
  if (url === "/tv" || url === "/tv.html") {
    try {
      const html = await readFile(TV, "utf8");
      res.statusCode = 200;
      res.setHeader("Content-Type", "text/html; charset=utf-8");
      res.setHeader("Cache-Control", "no-store");
      res.end(html);
    } catch {
      json(res, { error: "tv_not_found" }, 500);
    }
    return;
  }
  if (url === "/setup" || url === "/setup.html" || url === "/welcome") {
    try {
      const html = await readFile(SETUP, "utf8");
      res.statusCode = 200;
      res.setHeader("Content-Type", "text/html; charset=utf-8");
      res.setHeader("Cache-Control", "no-store");
      res.end(html);
    } catch {
      json(res, { error: "setup_not_found" }, 500);
    }
    return;
  }

  // Static assets (images for docs/dashboard)
  if (url.startsWith("/assets/")) {
    const name = url.slice("/assets/".length);
    // allow one level of subfolder (e.g. brand/logo.svg); block traversal
    if (!/^[a-zA-Z0-9._-]+(\/[a-zA-Z0-9._-]+)?$/.test(name) || name.includes("..")) {
      json(res, { error: "bad_asset" }, 400); return;
    }
    const types: Record<string, string> = {
      ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
      ".webp": "image/webp", ".svg": "image/svg+xml",
      ".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8",
      ".glb": "model/gltf-binary",
    };
    const ext = name.slice(name.lastIndexOf("."));
    try {
      const buf = await readFile(new URL(`../../../apps/app/assets/${name}`, import.meta.url));
      /* Revalidate instead of re-downloading. Everything here was no-store,
         which is right for a 2 KB logo and wrong for the house model: that is
         over a megabyte of mesh fetched again on every single page load, over
         a LAN, from a Pi. A content hash lets the browser ask "still this
         one?" and get a 304 with no body. Still no-cache, so a rebuilt model
         is picked up immediately - the hash changes, the answer is 200. */
      const etag = `"${createHash("sha1").update(buf).digest("base64url").slice(0, 22)}"`;
      if (req.headers["if-none-match"] === etag) {
        res.statusCode = 304;
        res.setHeader("ETag", etag);
        res.setHeader("Cache-Control", "no-cache");
        res.end();
        return;
      }
      res.statusCode = 200;
      res.setHeader("Content-Type", types[ext] ?? "application/octet-stream");
      res.setHeader("Cache-Control", "no-cache");
      res.setHeader("ETag", etag);
      res.end(buf);
    } catch {
      json(res, { error: "asset_not_found", name }, 404);
    }
    return;
  }

  // Docs pages (rendered from the real .md files)
  if (url === "/docs" || url === "/docs/") {
    res.statusCode = 200;
    res.setHeader("Content-Type", "text/html; charset=utf-8");
    res.end(docsIndexHtml());
    return;
  }
  if (url.startsWith("/docs/")) {
    const slug = url.slice("/docs/".length).replace(/\/+$/, "");
    const html = await docPageHtml(slug);
    if (html) {
      res.statusCode = 200;
      res.setHeader("Content-Type", "text/html; charset=utf-8");
      res.setHeader("Cache-Control", "no-store");
      res.end(html);
    } else {
      json(res, { error: "doc_not_found", slug }, 404);
    }
    return;
  }

  // JSON API
  if (url === "/health") {
    json(res, { status: "ok", service: "open-home-hub", uptime: process.uptime(), model: agent.modelLabel, devices: home.summary().devices });
    return;
  }
  if (url === "/devices") {
    // Merge real onboarded thermostats; hide the mock thermostat when a real one exists.
    const rows = climate.deviceRows();
    let devices = home.flat();
    const sum = home.summary();
    if (rows.length) {
      devices = devices.filter((d: any) => d.id !== "thermostat_main").concat(rows as any);
      sum.devices = devices.length;
    }
    json(res, { devices, summary: sum });
    return;
  }
  if (url === "/home") {
    // home.ts keeps its own device model and deliberately holds no demo lights,
    // so its snapshot reported lightsTotal 0 while a real onboarded bulb was on.
    // Every consumer of /home - the room view, the dashboard, the spoken
    // check-in - was blind to the one real light in the house. Merged here
    // rather than in each client, so there is one answer to "what lights exist".
    const snap: any = home.snapshot();
    try {
      const ls: any[] = (lights.state() as any)?.lights ?? [];
      const known = new Set((snap.devices ?? []).map((d: any) => d.id));
      for (const l of ls) {
        if (known.has(l.id)) continue;
        snap.devices.push({
          id: l.id, name: l.name, type: "light", room: l.room ?? "-", icon: "bulb",
          on: !!l.on,
          state: l.on ? `${l.brightness ?? 100}%` : "off",
          raw: { brightness: l.brightness, rgb: l.rgb, backend: l.backend, real: l.real },
        });
      }
      if (ls.length) {
        snap.summary.lightsOn = ls.filter((l) => l.on).length;
        snap.summary.lightsTotal = ls.length;
        snap.summary.devices = snap.devices.length;
      }
    } catch (e) {
      console.warn(`[home] could not merge lights: ${(e as Error)?.message}`);
    }
    json(res, snap);
    return;
  }
  // ---- account dashboard ---------------------------------------------------
  if (url === "/account/overview") {
    // Integrations are reported by PRESENCE ONLY. Never echo a credential.
    const keyed = (v?: string) => !!(v && v.trim());
    const spotifyConnected = (() => {
      try { return spotify.connected(); } catch { return false; }
    })();

    const conn = connectivity.status();
    const cfg = hub.config();

    json(res, {
      hub: {
        name: cfg.hubName || "openhome",
        homeName: cfg.homeName || null,
        hubId: conn.hubId,
        paired: conn.paired,
        uptimeSec: Math.round(process.uptime()),
        node: process.version,
      },
      network: {
        addresses: conn.addresses,
        customUrl: conn.customUrl,
        publishing: conn.publishing,
        cloudUrl: conn.cloudUrl,
        lastRegister: conn.lastRegister,
      },
      clients: proximity.presence().map(p => ({
        client: p.client,
        room: p.room,
        confidence: Math.round(p.confidence * 100) / 100,
        lastSeen: p.at,
        since: p.since,
      })),
      rooms: proximity.rooms(),
      beacons: proximity.beacons(),
      integrations: [
        { id: "spotify",    name: "Spotify",        connected: spotifyConnected,
          detail: spotifyConnected ? "account linked" : "not linked" },
        { id: "anthropic",  name: "Anthropic Claude", connected: keyed(process.env.ANTHROPIC_API_KEY),
          detail: "agent brain" },
        { id: "gemini",     name: "Google Gemini",  connected: keyed(process.env.GOOGLE_GENAI_TOKEN),
          detail: "voice transcription" },
        { id: "elevenlabs", name: "ElevenLabs",     connected: keyed(process.env.ELEVENLABS_API_KEY),
          detail: "speech output" },
        { id: "snapcast",   name: "Snapcast",       connected: keyed(process.env.SNAPCAST_HOST),
          detail: "multi-room audio" },
      ],
      // Names only, deliberately. There is no endpoint that returns a value.
      credentials: [
        "ANTHROPIC_API_KEY", "GOOGLE_GENAI_TOKEN", "ELEVENLABS_API_KEY",
        "SPOTIFY_CLIENT_ID", "SPOTIFY_CLIENT_SECRET", "HOME_TOKEN_SECRET",
        "OPEN_HOME_PASSWORD",
      ].map(k => ({ name: k, configured: keyed(process.env[k]) })),
      privacy: {
        publishAddresses: conn.publishing,
        note: conn.publishing
          ? "Hub addresses are cached in the cloud so a new phone connects instantly."
          : "Addresses are not stored in the cloud. New devices must discover on the LAN or pair with a code.",
      },
    });
    return;
  }

  // ---- reachability + pairing (see CONNECTIVITY.md) -----------------------
  if (url === "/hub/connectivity") { json(res, connectivity.status()); return; }

  // Unauthenticated ON PURPOSE: this is how a brand-new app on the same LAN
  // discovers a hub before it has any credentials. It returns addresses and a
  // short-lived code — never device data and never a token.
  if (url === "/hub/pair") {
    const { code, expiresIn } = connectivity.pairingCode();
    json(res, {
      hubId: connectivity.hubId(),
      hubName: hub.config().hubName || "openhome",
      code, expiresIn,
      addresses: connectivity.addresses(),
    });
    return;
  }

  if (url === "/hub/pair/claim" && req.method === "POST") {
    const body = await readBody(req);
    let code = "";
    try { code = String(JSON.parse(body || "{}").code ?? ""); } catch {}
    if (!connectivity.consumePairingCode(code)) { json(res, { error: "bad_or_expired_code" }, 401); return; }
    json(res, {
      ok: true,
      hubId: connectivity.hubId(),
      addresses: connectivity.addresses(),
      home: hub.config(),
    });
    return;
  }

  // ---- room presence -------------------------------------------------------
  if (url === "/presence/log") {
    json(res, { events: presence.log(Number(new URL(req.url ?? "/", "http://x").searchParams.get("limit") ?? 50)) });
    return;
  }
  if (url === "/presence") {
    if (req.method === "POST") {
      const body = await readBody(req);
      try {
        const p = JSON.parse(body || "{}");
        if (p.remove) presence.remove(String(p.remove));
        else presence.add({ id: String(p.id || p.name || "").toLowerCase().replace(/\s+/g, "_"), name: String(p.name || p.id || ""), host: p.host, ip: p.ip, mac: p.mac, ports: p.ports });
      } catch {}
    }
    json(res, { people: presence.list(), anyoneHome: presence.anyoneHome() });
    return;
  }
  if (url === "/rooms") {
    json(res, {
      rooms: proximity.rooms(),
      beacons: proximity.beacons(),
      presence: proximity.presence(),
    });
    return;
  }

  // ---- The ring ----
  // Telemetry in, from whichever client owns the BLE connection: the Pi today,
  // the phone when it is away from the house. Both post the same shape.
  if (url === "/ring" && req.method === "GET") { json(res, ring.get()); return; }

  // ---- Health telemetry ----
  // Whichever client owns the BLE link pushes readings here. Deliberately NOT
  // folded into /ring/state: gesture telemetry arrives every 20 s on a timer,
  // while a heart-rate reading arrives whenever a measurement completes, which
  // is minutes apart and often not at all. One endpoint would mean either
  // spamming empty health fields or dropping gesture ticks.
  if (url === "/ring/health" && req.method === "POST") {
    const body = await readBody(req);
    let p: any = {};
    try { p = JSON.parse(body || "{}"); } catch {}
    const took: string[] = [];
    // An explicit timestamp matters: a phone that was out of range uploads a
    // BATCH when it reconnects, and without this every one of those readings
    // lands at the moment of upload -- which draws an hour of history as a
    // vertical line and makes the chart lie about when anything happened.
    const when = typeof p.t === "number" && p.t > 1.7e12 ? p.t : Date.now();
    for (const m of ["hr", "spo2", "hrv", "steps"] as const) {
      if (typeof p[m] === "number" && health.record(m, p[m], when)) took.push(m);
    }
    health.patchDevice(p);
    // Report what was ACCEPTED, not what arrived. A PPG sensor on a finger
    // that moved returns confident nonsense rather than an error, so values
    // are range-checked; a rejected reading must not look like a success.
    json(res, { ok: true, accepted: took });
    return;
  }
  /* Daily totals from the phone's HealthKit store.
     Separate from /ring/health because the shapes are genuinely different: that
     one is an instantaneous sample at a timestamp, this is a calendar day that
     keeps being rewritten as food gets logged and sleep gets scored. Posting a
     day twice is normal and must merge, not duplicate. */
  if (url === "/health/daily" && req.method === "POST") {
    const body = await readBody(req);
    let p: any = {};
    try { p = JSON.parse(body || "{}"); } catch {}
    const saved = daily.record(p);
    // Say what arrived vs what stuck. An empty log here used to be
    // indistinguishable from "the phone never called".
    {
      const arrived = Object.keys(p ?? {}).filter((k) => (p as any)[k] !== undefined);
      const stored = saved ? Object.keys(saved).filter((k) => k !== "day" && k !== "at") : [];
      const dropped = arrived.filter((k) => k !== "day" && !stored.includes(k));
      const nested = ["macros", "rings", "sleep"]
        .filter((k) => p?.[k] && typeof p[k] === "object")
        .map((k) => `${k}{${Object.keys(p[k]).filter((kk) => p[k][kk] !== undefined).length}}`)
        .join(" ");
      console.log(
        `[health/daily] ${saved ? "stored" : "REJECTED"} day=${p?.day ?? "?"} ` +
        `source=${p?.source ?? "-"} arrived=[${arrived.join(",")}] ` +
        `stored=[${stored.join(",")}]` +
        (dropped.length ? ` DROPPED=[${dropped.join(",")}]` : "") +
        (nested ? ` ${nested}` : "") +
        (Array.isArray(p?.denied) && p.denied.length ? ` DENIED=[${p.denied.join(",")}]` : "") +
        (arrived.filter((k) => k !== "day" && k !== "source").length === 0
          ? "  <-- NO METRICS: phone sent a bare day"
          : ""),
      );
    }
    if (!saved) { json(res, { error: "day_required" }, 400); return; }
    // Echo what was STORED, not what arrived. Values outside plausible bounds
    // are dropped silently by design (a unit bug upstream sends 9000 g of
    // protein, not a big lunch) and the phone deserves to see that happen
    // rather than assume its write landed.
    json(res, { ok: true, stored: saved });
    return;
  }

  if (url === "/health/daily" && req.method === "GET") {
    json(res, { today: daily.get(), recent: daily.recent(7) });
    return;
  }

  if (url === "/health/data" && req.method === "GET") {
    const h = health.get();
    json(res, {
      ...h,
      summary: {
        hr: health.summary("hr"),
        spo2: health.summary("spo2"),
        hrv: health.summary("hrv"),
      },
      ring: ring.get(),
      // Carried on the EXISTING endpoint rather than a new one the pusher
      // would have to learn: openhome-push.py already fetches /health/data
      // every 30s, and one more key costs nothing while a second request
      // doubles the ways the snapshot can arrive half-built.
      daily: daily.get() ?? null,
      dailyRecent: daily.recent(7),
    });
    return;
  }
  if (url === "/vitals" || url === "/vitals.html") {
    try {
      const html = await readFile(HEALTH, "utf8");
      res.statusCode = 200;
      res.setHeader("Content-Type", "text/html; charset=utf-8");
      res.setHeader("Cache-Control", "no-store");
      res.end(html);
    } catch {
      json(res, { error: "vitals_not_found" }, 500);
    }
    return;
  }
  // Zero the wake counter, so you can stand in the room, tap, and watch a
  // number move — instead of reading a journal over SSH to find out whether
  // your own hand worked.
  if (url === "/ring/wakes/reset" && req.method === "POST") {
    json(res, ring.resetWakeCounter());
    return;
  }
  if (url === "/ring/state" && req.method === "POST") {
    const body = await readBody(req);
    let p: any = {}; try { p = JSON.parse(body || "{}"); } catch {}
    const patch: any = {};
    // "hz" matters as much as battery here: the client measures its achieved
    // sample rate, and double-tap detection is ~100% at 50 Hz and ~0% at 12 Hz.
    // A quiet drop in rate presents as "the ring stopped working". It was being
    // sent by the phone and silently dropped by this allowlist.
    // "connected" was dropped for exactly the same reason: the phone sends
    // {connected, hz} on every telemetry tick, so with both absent from this
    // list the hub logged "[ring] state {}" and ring state read connected:
    // null while the ring was plainly working.
    // measureFail/measureFailKind: a PPG attempt that produced nothing. This
    // list is why the diagnostic was invisible for sixteen hours - a field the
    // phone sends and this loop does not name is dropped in silence, which has
    // now cost us hz once and connected once. Add the key WITH the sender.
    for (const k of ["rssi", "battery", "charging", "worn", "steps", "heartRate",
                     "firmware", "hz", "connected", "measureFail", "measureFailKind"]) {
      if (p[k] !== undefined) patch[k] = p[k];
    }
    // battery arrives either flat or nested, depending on which client sent it
    if (p.battery && typeof p.battery === "object") {
      patch.battery = p.battery.level; patch.charging = p.battery.charging;
    }
    console.log(`[ring] state ${JSON.stringify(patch)}`);
    json(res, ring.report(patch));
    return;
  }
  // A labelled clip of raw accelerometer samples, for tuning the detector.
  //
  // Stored as JSONL — one clip per line, appended — because the consumer is
  // scripts/replay-gestures.ts streaming it, and because an append cannot
  // corrupt the clips already recorded if the hub dies mid-write. A session of
  // twenty double taps is twenty lines; nothing here needs a database.
  //
  // The hub does NOT parse or score the samples. Detection runs on the phone,
  // which holds the radio and has the memory; this endpoint is a filing
  // cabinet so the data survives the app being closed.
  if (url === "/ring/recording" && req.method === "POST") {
    const body = await readBody(req);
    let p: any = {}; try { p = JSON.parse(body || "{}"); } catch {}
    const label = String(p.label || "");
    const samples = Array.isArray(p.samples) ? p.samples : [];
    if (!label || samples.length === 0) {
      json(res, { ok: false, error: "need label and samples" }, 400);
      return;
    }
    try {
      await mkdir(RING_DATA_DIR, { recursive: true });
      await appendFile(
        join(RING_DATA_DIR, "clips.jsonl"),
        JSON.stringify({
          label,
          recordedAt: p.recordedAt ?? Date.now(),
          hz: p.hz ?? 0,
          samples,
        }) + "\n",
      );
    } catch (e) {
      // Say the write failed. The phone keeps its clips until the hub confirms,
      // so a reported failure means "retry", not "your session is gone".
      console.log("[ring] clip write failed:", (e as Error).message);
      json(res, { ok: false, error: "write_failed" }, 500);
      return;
    }
    console.log(`[ring] clip ${label}: ${samples.length} samples @ ${p.hz ?? "?"} Hz`);
    json(res, { ok: true, label, samples: samples.length });
    return;
  }
  // A gesture happened. The receiver does detection; the hub decides meaning.
  if (url === "/ring/gesture" && req.method === "POST") {
    const body = await readBody(req);
    let p: any = {}; try { p = JSON.parse(body || "{}"); } catch {}
    const kind = String(p.kind || "");
    if (!kind) { json(res, { ok: false, error: "no_kind" }, 400); return; }
    const did = await ring.gesture(kind as any, p.value);
    console.log(`[ring] gesture ${kind}${p.value != null ? ` (${p.value})` : ""} -> ${did}`);
    json(res, { ok: true, kind, did, state: ring.get() });
    return;
  }
  // Start a voice turn without the wake word. Used by the ring, and useful on
  // its own from the app as a push-to-talk button.
  if (url === "/agent/wake" && req.method === "POST") {
    const body = await readBody(req);
    let p: any = {}; try { p = JSON.parse(body || "{}"); } catch {}
    const sent = ring.wakeVoice(String(p.source || "api"));
    // `sent` is whether the datagram left, NOT whether anything received it.
    // UDP cannot tell us the latter and this must not pretend otherwise.
    json(res, { ok: sent, sent, note: sent ? "datagram sent to the voice client" : "could not send" });
    return;
  }
  if (url === "/rooms/proximity" && req.method === "POST") {
    const body = await readBody(req);
    let client = "", readings: any[] = [];
    try {
      const b = JSON.parse(body || "{}");
      client = String(b.client ?? b.deviceId ?? "phone");
      readings = Array.isArray(b.readings) ? b.readings : [];
    } catch {}
    if (!readings.length) { json(res, { error: "no_readings" }, 400); return; }
    json(res, { ok: true, presence: proximity.report(client, readings) });
    return;
  }

  if (url.startsWith("/rooms/here")) {
    const q = new URL(url, "http://x").searchParams.get("client") || undefined;
    json(res, proximity.hereRoom(q));
    return;
  }

  if (url === "/rooms/beacons" && req.method === "POST") {
    const body = await readBody(req);
    try {
      const b = JSON.parse(body || "{}");
      if (!b.id) { json(res, { error: "id_required" }, 400); return; }
      const list = b.remove
        ? proximity.removeBeacon(String(b.id))
        : proximity.setBeacon(
            {
              id: String(b.id),
              // An omitted room must stay omitted, not become "". setBeacon
              // drops undefined before merging, and "" is not undefined -- it
              // is an assertion that this beacon belongs to a room with no
              // name, which groups it under a blank heading on every dashboard.
              room: b.room === undefined ? (undefined as unknown as string) : String(b.room),
              name: b.name ? String(b.name) : undefined,
              speakerId: b.speakerId ? String(b.speakerId) : undefined,
            },
            // Only a payload that actually mentions `pin` gets a say; the room
            // nodes never send it, which is what protects a human correction
            // from being reverted by a 60-second heartbeat.
            typeof b.pin === "boolean" ? b.pin : undefined,
          );
      json(res, { ok: true, beacons: list });
    } catch { json(res, { error: "bad_json" }, 400); }
    return;
  }

  // Read-only discovery. Finding a device and committing it to a room are
  // separate actions on purpose — a sweep must never rearrange a home by itself.
  if (url.startsWith("/rooms/sweep")) {
    const sh = (cmd: string, args: string[], ms = 20000) =>
      new Promise<string>((resolve) => {
        const c = _execFile(cmd, args, { timeout: ms }, (_e, so) => resolve(String(so || "")));
        c.on("error", () => resolve(""));
      });
    const secs = Math.min(30, Math.max(5, Number(new URL(url, "http://x").searchParams.get("seconds") || 12)));
    await sh("bluetoothctl", ["--timeout", String(secs), "scan", "on"], (secs + 5) * 1000);
    const devs = await sh("bluetoothctl", ["devices"], 8000);
    const bluetooth = devs.split("\n").map(l => l.trim()).filter(Boolean).map(l => {
      const m = l.match(/^Device\s+([0-9A-Fa-f:]{17})\s+(.*)$/);
      return m ? { id: m[1], name: m[2] } : null;
    }).filter(Boolean);

    let sinks: any[] = [];
    try {
      const out = await sh("pactl", ["-f", "json", "list", "sinks"], 8000);
      sinks = JSON.parse(out || "[]").map((s: any) => ({
        id: s.index, nodeName: s.name, name: s.description,
        kind: String(s.name).startsWith("bluez") ? "bluetooth" : "local",
      }));
    } catch {}

    const mapped = new Set(proximity.beacons().map(b => b.id.toLowerCase()));
    json(res, {
      scannedSeconds: secs,
      bluetooth: bluetooth.map((b: any) => ({ ...b, mapped: mapped.has(b.id.toLowerCase()) })),
      sinks,
      rooms: proximity.rooms(),
    });
    return;
  }

  if (url === "/scenes") {
    if (req.method === "POST") {
      const body = await readBody(req);
      let id = "";
      try { id = String(JSON.parse(body || "{}").id ?? ""); } catch {}
      const scene = home.activateScene(id);
      bus.publish({ type: `scene.${id}`, ts: Date.now(), payload: { via: "api" } });
      json(res, { ok: true, scene, summary: home.summary() });
      return;
    }
    json(res, { scenes: home.getScenes() });
    return;
  }
  // Set an individual device: POST /device { id, patch }
  if (url === "/device" && req.method === "POST") {
    const body = await readBody(req);
    const p = parseObjectBody(body); if (!p) { json(res, { error: "invalid_body" }, 400); return; } const id = String(p.id ?? ""); const rawPatch = p.patch ?? {}; if (!id || !rawPatch || typeof rawPatch !== "object" || Array.isArray(rawPatch)) { json(res, { error: "id_and_patch_object_required" }, 400); return; } const patch = rawPatch as Record<string, unknown>;
    const dev = home.setDevice(id, patch);
    if (!dev) { json(res, { error: "device_not_found", id }, 404); return; }
    bus.publish({ type: `device.${id}`, ts: Date.now(), payload: patch });
    json(res, { ok: true, device: dev });
    return;
  }
  if (url === "/events/recent") {
    json(res, { events: bus.recent() });
    return;
  }

  // ---- Recipe toolkit (discovery & planning) ----
  if (url === "/cooking" || url === "/cooking.html") {
    try {
      const html = await readFile(COOKING, "utf8");
      res.statusCode = 200; res.setHeader("Content-Type", "text/html; charset=utf-8"); res.setHeader("Cache-Control", "no-store");
      res.end(html);
    } catch { json(res, { error: "cooking_not_found" }, 500); }
    return;
  }
  if (url === "/recipes") {
    json(res, { recipes: recipes.listRecipes().map((r) => recipes.summary(r)) });
    return;
  }
  if (url === "/recipes/suggest") {
    const sp = new URL(req.url ?? "/", "http://x").searchParams;
    const people = numParam(sp.get("people"), 1, 50);
    const diet = (sp.get("diet") ?? "").split(",").map((d) => d.trim()).filter(Boolean);
    const maxMinutes = numParam(sp.get("max"), 1, 1440);
    const query = sp.get("q") ?? undefined;
    const hits = recipes.suggest({ people, diet, maxMinutes, query, limit: 8 });
    json(res, { recipes: hits.map((r) => recipes.summary(r, people)) });
    return;
  }
  if (url.startsWith("/recipes/")) {
    const sp = new URL(req.url ?? "/", "http://x").searchParams;
    const servings = numParam(sp.get("servings"), 1, 50);
    const idPart = decodeURIComponent(url.slice("/recipes/".length));
    const r = recipes.getRecipe(idPart);
    if (!r) { json(res, { error: "recipe_not_found", id: idPart }, 404); return; }
    json(res, { recipe: recipes.detail(r, servings) });
    return;
  }

  // ---- Cooking mode (guided session) ----
  if (url === "/cooking/state") { json(res, { session: cooking.view() }); return; }
  if (url === "/cooking/history") { json(res, { history: cooking.getHistory() }); return; }
  if (url === "/cooking/stats") {
    const rid = new URL(req.url ?? "/", "http://x").searchParams.get("recipeId") || undefined;
    json(res, { stats: cooking.stats(rid) });
    return;
  }
  if (url === "/cooking/start" && req.method === "POST") {
    const body = await readBody(req);
    let recipe = "", servings: number | undefined;
    try { const p = JSON.parse(body || "{}"); recipe = String(p.recipeId ?? p.recipe ?? ""); if (p.servings) servings = Number(p.servings); } catch {}
    const r = cooking.start(recipe, servings);
    if (!r.ok) { json(res, { error: r.error }, 400); return; }
    bus.publish({ type: "cooking.start", ts: Date.now(), payload: { recipe } });
    json(res, r); return;
  }
  if ((url === "/cooking/next" || url === "/cooking/prev") && req.method === "POST") {
    const r = url.endsWith("next") ? cooking.next() : cooking.prev();
    json(res, r, r.ok ? 200 : 409); return;
  }
  if (url === "/cooking/goto" && req.method === "POST") {
    const body = await readBody(req); let step = 1;
    try { step = Math.trunc(Number(JSON.parse(body || "{}").step ?? 1)) || 1; } catch {}
    { const r = cooking.goto(step); json(res, r, r.ok ? 200 : 409); return; }
  }
  if (url === "/cooking/timer" && req.method === "POST") {
    const body = await readBody(req); let label: string | undefined, seconds: number | undefined;
    try { const p = JSON.parse(body || "{}"); label = p.label; if (p.seconds) seconds = Number(p.seconds); } catch {}
    { const r = cooking.addTimer(label, seconds); json(res, r, r.ok ? 200 : (r.error === "no_session" ? 409 : 400)); return; }
  }
  if ((url === "/cooking/complete" || url === "/cooking/abandon") && req.method === "POST") {
    const r = url.endsWith("complete") ? cooking.complete() : cooking.abandon();
    if (!r.ok) { json(res, { error: "no_session" }, 409); return; }
    bus.publish({ type: url.endsWith("complete") ? "cooking.complete" : "cooking.abandon", ts: Date.now() });
    json(res, r); return;
  }

  // ---- Speaker service / music ----
  if (url.startsWith("/checkins")) {
    if (url === "/checkins/run" && req.method === "POST") {
      // Force one now, ignoring the presence and quiet-hours gates. This is
      // the only way to exercise the path without waiting three hours, and
      // the report it writes records that it was forced.
      let forceRun = true;
      try {
        const raw = await readBody(req);
        if (raw) { const b = JSON.parse(raw); if (b && b.force === false) forceRun = false; }
      } catch {}
      // Use the SAME gatherer the scheduled run uses. This route used to build
      // its own facts from home.summary(), so the two paths drifted: fixing the
      // light counts for the timer left the manual run reporting none, and the
      // manual run is what gets used to verify the feature. Testing a path
      // production never takes is worse than not testing.
      const r = await checkin.runOnce(
        await checkin.facts(),
        checkin.composer(),
        // force defaults TRUE (a human pressed Run now), but can be sent
        // false to exercise the presence and quiet-hours gates on demand -
        // which is the only way to see them reject anything.
        { force: forceRun },
      );
      json(res, { ok: r.outcome === "spoke", report: r });
      return;
    }
    if (req.method === "GET") {
      const limit = Number(new URL(req.url ?? "/", "http://x").searchParams.get("limit") ?? 20);
      json(res, {
        everyMs: checkin.EVERY_MS,
        nextRunAtMs: checkin.nextRunAtMs(),
        last: checkin.lastRun() ?? null,
        reports: checkin.log(limit),
      });
      return;
    }
  }
  if (url === "/speakers") { json(res, { speakers: audio.listSpeakers(), zones: audio.listZones() }); return; }
  if (url === "/audio/state") { json(res, audio.state()); return; }
  // PipeWire output router — openhome's own audio routing (no Spotify device-picker).
  if (url === "/audio/outputs") { json(res, await pwRouter.status()); return; }
  if (url === "/audio/spotify/search") {
    const q = new URL(req.url ?? "/", "http://x").searchParams.get("q") ?? "";
    // Searching for something IS asking for it, and it is the only record of
    // taste that is current - Spotify's top tracks run six months deep.
    curator.noteRequest(q);
    if (spotify.connected()) { try { json(res, { tracks: await spotify.search(q, 20) }); return; } catch (e) { console.log("[spotify] search error:", (e as Error).message); } }
    json(res, { tracks: audio.spotifySearch(q) }); return;
  }
  // --- Spotify OAuth + account ---
  if (url === "/audio/spotify/login") {
    if (!spotify.configured()) { json(res, { error: "not_configured", need: ["SPOTIFY_CLIENT_ID", "SPOTIFY_CLIENT_SECRET", "SPOTIFY_REDIRECT_URI"], redirectUri: spotify.redirectUri() }, 503); return; }
    res.statusCode = 302; res.setHeader("Location", spotify.authUrl("openhome")); res.end(); return;
  }
  if (url === "/audio/spotify/callback") {
    const code = new URL(req.url ?? "/", "http://x").searchParams.get("code") ?? "";
    const ok = code ? await spotify.exchangeCode(code).catch(() => false) : false;
    bus.publish({ type: "audio.spotify-signin", ts: Date.now(), payload: { ok } });
    res.statusCode = 302; res.setHeader("Location", ok ? "/music?spotify=ok" : "/music?spotify=fail"); res.end(); return;
  }
  if (url === "/audio/spotify/me") { try { json(res, { profile: await spotify.me() }); } catch { json(res, { profile: null }, 401); } return; }
  if (url === "/audio/spotify/playlists") { try { json(res, { playlists: await spotify.playlists() }); } catch { json(res, { playlists: [] }, 401); } return; }
  if (url === "/audio/spotify/liked") { try { json(res, { tracks: await spotify.liked() }); } catch { json(res, { tracks: [] }, 401); } return; }
  if (url === "/audio/spotify/top") { try { json(res, { tracks: await spotify.topTracks() }); } catch { json(res, { tracks: [] }, 401); } return; }
  if (url === "/audio/spotify/playlist") {
    const id = new URL(req.url ?? "/", "http://x").searchParams.get("id") ?? "";
    try { json(res, { tracks: await spotify.playlistTracks(id) }); } catch { json(res, { tracks: [] }, 401); } return;
  }
  if (url === "/audio/spotify/devices") { try { json(res, { devices: await spotify.devices() }); } catch { json(res, { devices: [] }, 401); } return; }
  if (url === "/audio/spotify/token") { try { json(res, await spotify.webToken()); } catch { json(res, { error: "not_connected" }, 401); } return; }
  if (url === "/audio/curator") {
    const qs = new URL(req.url ?? "/", "http://x").searchParams;
    const mood = qs.get("mood") ?? "";
    const force = qs.get("force") === "1" || qs.get("refresh") === "1";
    try { json(res, { picks: await curator.curate(mood, force), ai: curator.enabled(), cachedAt: curator.cachedAt(mood) }); } catch { json(res, { picks: [] }, 500); }
    return;
  }
  if (url === "/audio/spotify/home") {
    try {
      const [pl, liked, top] = await Promise.all([spotify.playlists(), spotify.liked(), spotify.topTracks()]);
      const isSpotify = (p: any) => String(p.ownerId || p.owner || "").toLowerCase() === "spotify";
      json(res, { mixes: pl.filter(isSpotify), playlists: pl.filter((p: any) => !isSpotify(p)), liked, top });
    } catch { json(res, { mixes: [], playlists: [], liked: [], top: [] }, 401); }
    return;
  }
  if (url === "/audio/spotify/disconnect" && req.method === "POST") { spotify.disconnect(); json(res, { ok: true }); return; }
  if (url === "/audio/discover") {
    const kind = (new URL(req.url ?? "/", "http://x").searchParams.get("kind") ?? "wifi") as "wifi" | "bluetooth";
    if (kind === "bluetooth") {
      const r = await localAudio.scanBluetooth();
      json(res, { found: r.devices, available: r.available, note: r.available ? undefined : r.reason }); return;
    }
    const found = await localAudio.scanWifi();
    json(res, { found, note: found.length ? undefined : "No speakers answered on this network. Run the hub on the same LAN as your speakers to find them." }); return;
  }

  // ---- Hub onboarding / status ----
  if (url === "/hub/status") { json(res, await hub.status(agent.modelLabel)); return; }
  if (url === "/hub/command" && req.method === "POST") {
    const body = await readBody(req);
    let p: any = {}; try { p = JSON.parse(body || "{}"); } catch {}
    const cmd = String(p.cmd ?? "");
    let hint: string | undefined, cfg = hub.config();
    switch (cmd) {
      case "name-home": { cfg = hub.setHomeName(String(p.name ?? "")); hint = `Home named “${cfg.homeName}”`; break; }
      case "complete-setup": { cfg = hub.completeSetup(); hint = "Setup complete"; break; }
      case "reset-setup": { cfg = hub.resetSetup(); hint = "Setup reset"; break; }
      default: hint = "Unknown command";
    }
    json(res, { ok: true, hint, config: cfg }); return;
  }

  // ---- Climate / thermostat service ----
  if (url === "/climate/state") { json(res, { ...climate.state(), capabilities: await climate.capabilities(), dev: DEV }); return; }
  if (url.startsWith("/climate/discover")) {
    const backend = (new URL(req.url ?? "/", "http://x").searchParams.get("backend") ?? "esphome") as "esphome" | "matter";
    const found = await localClimate.scan(backend);
    const caps = await climate.capabilities();
    const available = backend === "matter" ? caps.matter : true;
    json(res, { found, available, note: found.length ? undefined : (backend === "matter" && !caps.matter ? "No Matter controller on the hub yet — pairing needs chip-tool/matter-server (see Setup). Run the hub on your Pi." : "No thermostats answered on this network. Run the hub on the same LAN as your thermostat.") }); return;
  }
  if (url === "/climate/command" && req.method === "POST") {
    const body = await readBody(req);
    let p: any = {}; try { p = JSON.parse(body || "{}"); } catch {}
    const cmd = String(p.cmd ?? "");
    let hint: string | undefined;
    switch (cmd) {
      case "set-temp": { const r = await climate.control(String(p.id), { targetF: Number(p.targetF) }); if (!r.ok) hint = r.reason; break; }
      case "set-mode": { const r = await climate.control(String(p.id), { mode: p.mode }); if (!r.ok) hint = r.reason; break; }
      case "climate-room": { climate.setRoom(String(p.id), String(p.room ?? "—")); break; }
      case "rename-thermostat": { climate.rename(String(p.id), String(p.name ?? "")); hint = "Renamed"; break; }
      case "onboard-thermostat": { const t = localClimate.onboard(p.device || {}, String(p.room ?? "Hallway")); hint = `Added ${t.name} to ${t.room}`; break; }
      case "reconnect-thermostat": { const t = await localClimate.reconnect(String(p.id)); hint = t ? `${t.name}: ${t.status}` : "not found"; break; }
      case "remove-thermostat": { localClimate.remove(String(p.id)); break; }
      case "add-demo-thermostat": {
        if (!DEV) { hint = "Dev mode is off (set OPEN_HOME_DEV=1)"; break; }
        const em = await devEmulator.ensure();
        const n = localClimate.list().filter((t) => (t.entity || "").startsWith("demo")).length + 1;
        const entity = "demo" + n;
        devEmulator.addEntity(entity, n - 1);
        const rooms = ["Living Room", "Bedroom", "Kitchen", "Office"];
        const room = rooms[(n - 1) % rooms.length];
        const t = localClimate.onboard({ name: "Test Thermostat " + n, backend: "esphome", address: em.host, port: em.port, entity }, room);
        hint = `Added ${t.name} (emulated) to ${room}`;
        break;
      }
      case "clear-demo-thermostats": {
        if (!DEV) { hint = "Dev mode is off"; break; }
        let k = 0;
        for (const t of localClimate.list()) if ((t.entity || "").startsWith("demo")) { localClimate.remove(t.id); devEmulator.removeEntity(t.entity!); k++; }
        hint = `Removed ${k} test thermostat${k === 1 ? "" : "s"}`;
        break;
      }
      default: hint = "Unknown command";
    }
    json(res, { ok: true, hint, state: climate.state() }); return;
  }

  // ---- Lights service ----
  /* `party` rides along with the light state because it IS light state, and
     because nothing else can tell you whether it is running. A client that
     tracks its own party flag is wrong within seconds: see the handler below,
     where ANY other light command stops the party. The toggle would then sit
     there lit, describing a party that was cancelled by someone turning on a
     lamp. One source of truth, read from the thing actually doing it. */
  if (url === "/lights/state") { json(res, { ...lights.state(), party: party.isOn(), capabilities: await lights.capabilities() }); return; }
  if (url.startsWith("/lights/discover")) {
    const backend = (new URL(req.url ?? "/", "http://x").searchParams.get("backend") ?? "esphome") as "esphome" | "matter";
    if (backend === "matter") {
      const cap = await lights.capabilities();
      const found = await localLights.scanMatter();
      json(res, { found, available: cap.matter, note: found.length ? undefined : (cap.matter ? "No Matter nodes answered. Commission a device first, or check it's on this LAN." : "No Matter controller on the hub yet — discovery works on the LAN, but control needs chip-tool/matter-server (see Setup). Run the hub on your Pi.") }); return;
    }
    const found = await localLights.scanEsphome();
    json(res, { found, available: true, note: found.length ? undefined : "No ESPHome lights answered on this network. Run the hub on the same LAN as your lights to find them." }); return;
  }
  if (url === "/lights/command" && req.method === "POST") {
    const body = await readBody(req);
    let p: any = {}; try { p = JSON.parse(body || "{}"); } catch {}
    const cmd = String(p.cmd ?? "");
    let hint: string | undefined;
    let commandOk = true;
    // Any real light change ends the party first (so "set the lights green" takes over),
    // except brightness (which can ride along) and the party command itself.
    if (party.isOn() && cmd !== "party" && cmd !== "brightness") party.stop(false, `light command "${cmd}"`);
    // Log every light command. There was no record of these at all, so a
    // running party being killed by one left nothing in the journal to find.
    console.log(`[lights] command ${cmd}${p.id ? ` id=${p.id}` : ""}${p.on != null ? ` on=${p.on}` : ""}${p.rgb ? ` rgb=${p.rgb.r},${p.rgb.g},${p.rgb.b}` : ""}`);
    switch (cmd) {
      case "toggle": { const r = await lights.control(String(p.id), { on: !!p.on }); commandOk = r.ok; if (!r.ok) hint = r.reason; break; }
      case "brightness": { const r = await lights.control(String(p.id), { brightness: Number(p.brightness) }); commandOk = r.ok; if (!r.ok) hint = r.reason; break; }
      case "color": { const r = await lights.control(String(p.id), { rgb: p.rgb }); commandOk = r.ok; if (!r.ok) hint = r.reason; break; }
      case "temp": { const r = await lights.control(String(p.id), { colorTempK: Number(p.colorTempK) }); commandOk = r.ok; if (!r.ok) hint = r.reason; break; }
      case "light-room": { lights.setRoom(String(p.id), String(p.room ?? "—")); break; }
      case "room-power": { const n = await lights.setRoomPower(String(p.room ?? ""), !!p.on); commandOk = n > 0; hint = `${p.on ? "On" : "Off"} · ${n} light${n === 1 ? "" : "s"}`; break; }
      case "party": {
        if (p.on === false) { party.stop(); hint = "Party over"; }
        else { const r = await party.start(); commandOk = r.ok && r.lights > 0; hint = `Party on · ${r.lights} light${r.lights === 1 ? "" : "s"} @ ${Math.round(60000 / r.intervalMs)} fpm`; }
        break;
      }
      case "scene": { const s = home.activateScene(String(p.id)); hint = (s as any).name ? `${(s as any).name} scene` : undefined; break; }
      case "onboard-light": { const l = localLights.onboard(p.device || {}, String(p.room ?? "Living Room")); hint = `Added ${l.name} to ${l.room}`; break; }
      case "reconnect-light": { const l = await localLights.reconnect(String(p.id)); hint = l ? `${l.name}: ${l.status}` : "not found"; break; }
      case "remove-light": { localLights.remove(String(p.id)); break; }
      case "rename-light": { lights.rename(String(p.id), String(p.name ?? "")); hint = "Renamed"; break; }
      case "identify-light": { const r = await lights.identify(String(p.id)); hint = r.ok ? "Blinking…" : r.reason; break; }
      case "commission-light": { const r = await localLights.commission({ code: String(p.code ?? ""), name: p.name, room: p.room }); hint = r.ok ? `Paired ${r.light?.name}` : r.reason; break; }
      default: hint = "Unknown command";
    }
    json(res, { ok: commandOk, hint, state: lights.state() }); return;
  }
  if (url === "/audio/command" && req.method === "POST") {
    const body = await readBody(req);
    let p: any = {};
    try { p = JSON.parse(body || "{}"); } catch {}
    const cmd = String(p.cmd ?? "");
    let result: unknown = null;
    let hint: string | undefined;
    switch (cmd) {
      case "transport": {
        if (spotify.connected()) {
          try {
            if (p.action === "seek") await spotify.seek(Number(p.ms) || 0);
            else await spotify.transportRemote(p.action === "prev" ? "previous" : p.action);
          } catch (e) { const m = (e as Error).message || ""; if (m.includes("no_device") || m.includes("404")) hint = "no_device"; else if (m.includes("rate_limited")) hint = "Spotify is busy — give it a moment."; }
        }
        result = audio.transport(p.action, p.ms); break;
      }
      case "volume": {
        const id = String(p.id);
        const live = speakerService.deviceForSpeaker(id);
        if (live) { const ok = await speakerService.setVolume(live.deviceId, Number(p.volume)); if (!ok) hint = "This device doesn't allow remote volume."; result = audio.state().nowPlaying; }
        else result = audio.setVolume(id, Number(p.volume));
        break;
      }
      case "speaker-room": { speakerService.setRoom(String(p.deviceId), String(p.room ?? "—")); result = audio.state(); break; }
      case "play-room": {
        const name = await speakerService.playRoom(String(p.room));
        hint = name ? `Playing in ${p.room} (${name})` : `No live speaker in ${p.room} yet`;
        result = audio.state().nowPlaying; break;
      }
      case "onboard-speaker": {
        const sp = localAudio.onboard(p.device || {}, String(p.room ?? "Living Room"));
        hint = `Added ${sp.name} to ${sp.room}`; result = audio.state(); break;
      }
      case "reconnect-speaker": { const sp = await localAudio.reconnect(String(p.id)); hint = sp ? `${sp.name}: ${sp.status}` : "not found"; result = audio.state(); break; }
      case "remove-local": { localAudio.remove(String(p.id)); result = audio.state(); break; }
      case "local-room": { localAudio.setRoom(String(p.id), String(p.room ?? "—")); result = audio.state(); break; }
      case "calibrate-room": {
        const room = String(p.room || "");
        const inputs = Array.isArray(p.speakers) ? p.speakers.map((x: any) => ({ id: String(x.id), name: x.name, role: x.role, distanceM: Number(x.distanceM) })) : [];
        const profile = calibration.saveProfile(calibration.computeProfile(room, inputs, { mode: p.mode, tempC: Number(p.tempC) }));
        hint = `Calibrated ${room} — spatial audio active`;
        // push the delays/trims to Snapcast clients if a server is running
        const ap = await snapcast.applyCalibration(profile).catch(() => null);
        if (ap && ap.applied) hint += ` · Snapcast ${ap.applied}/${ap.total}`;
        result = { profile, state: audio.state() }; break;
      }
      case "clear-calibration": { calibration.clearProfile(String(p.room || "")); result = audio.state(); break; }
      case "sync-room": {
        const room = String(p.room || "");
        const names = (audio.state().speakers as any[]).filter((s) => s.room === room).map((s) => s.name);
        const r = await snapcast.syncRoom(names);
        hint = r.ok ? `Synced ${r.grouped} speakers in ${room}` : (r.reason || "Snapcast not available");
        result = audio.state(); break;
      }
      case "mute": result = audio.setMuted(String(p.id), !!p.muted); break;
      case "add-speaker": result = audio.addSpeaker(String(p.name ?? ""), String(p.room ?? "—"), p.kind); break;
      case "remove-speaker": result = audio.removeSpeaker(String(p.id)); break;
      case "create-zone": result = audio.createZone(String(p.name ?? ""), Array.isArray(p.speakerIds) ? p.speakerIds : []); break;
      case "add-to-zone": result = audio.addToZone(String(p.zoneId), String(p.speakerId)); break;
      case "remove-from-zone": result = audio.removeFromZone(String(p.zoneId), String(p.speakerId)); break;
      case "dissolve-zone": result = audio.dissolveZone(String(p.zoneId)); break;
      case "set-role": result = audio.setRole(String(p.id), p.role); break;
      case "calibrate": result = audio.calibrate(String(p.zoneId)); break;
      case "spotify-play": {
        const uris = Array.isArray(p.uris) ? p.uris.map(String) : (p.uri ? [String(p.uri)] : undefined);
        if (spotify.connected() && (uris || p.contextUri)) {
          // route to the selected room's server-side endpoint (librespot) when given a room
          let deviceId = p.deviceId;
          if (!deviceId && p.room) { const d = await spotify.deviceForRoom(String(p.room)); if (d) deviceId = d.id; }
          try { const r = await spotify.play({ uris, contextUri: p.contextUri, offset: p.offset, deviceId }); hint = r.device ? `Playing in ${p.room || r.device}` : undefined; }
          catch (e) { const m = (e as Error).message || ""; hint = spotifyHint(m); console.log("[spotify] play:", m); }
          result = p.meta ? audio.setTrack(p.meta, p.zoneId) : audio.state().nowPlaying;
        } else {
          result = audio.spotifyPlay(String(p.trackId), p.zoneId);
        }
        break;
      }
      case "spotify-transfer": {
        if (spotify.connected() && p.deviceId) {
          try { await spotify.transfer(String(p.deviceId), p.play !== false); hint = "Moved playback"; }
          catch (e) { const m = (e as Error).message || ""; hint = m.includes("404") ? "no_device" : m; }
        }
        result = audio.state().nowPlaying; break;
      }
      // Pick a room → move Spotify playback to that room's server endpoint (librespot → room speaker).
      case "play-in-room": {
        const room = String(p.room || "");
        if (!spotify.connected()) { hint = "Connect Spotify first."; result = audio.state().nowPlaying; break; }
        const d = await spotify.deviceForRoom(room);
        if (!d) { hint = `No endpoint for ${room} yet — open Spotify → Connect → "openhome · ${room}" → play once (only needed one time).`; result = audio.state().nowPlaying; break; }
        try { await spotify.transfer(d.id, true); hint = `Playing in ${room}`; }
        catch (e) { const m = (e as Error).message || ""; hint = m.includes("404") ? "no_device" : m; }
        result = audio.state().nowPlaying; break;
      }
      case "play-in-zone": result = audio.playInZone(String(p.zoneId)); break;
      // ---- PipeWire output router (internal audio routing) ----
      case "route-output": {
        // Route audio to a sink by node name or id. openhome owns the output —
        // no "go pick a device in Spotify" needed.
        let ok = false;
        if (p.nodeName) ok = await pwRouter.routeByNode(String(p.nodeName));
        else if (p.sinkId != null) ok = await pwRouter.route(Number(p.sinkId));
        hint = ok ? `Output → ${p.label || p.nodeName || p.sinkId}` : "Couldn't switch output (PipeWire unavailable?)";
        result = await pwRouter.status(); break;
      }
      case "test-output": {
        const node = String(p.nodeName || "");
        const ok = node ? await pwRouter.testTone(node) : false;
        hint = ok ? "Playing test tone 🔊" : "Couldn't play test tone";
        result = await pwRouter.status(); break;
      }
      case "output-volume": {
        const ok = await pwRouter.setVolume(Number(p.sinkId), Number(p.volume));
        hint = ok ? undefined : "Volume change failed"; result = await pwRouter.status(); break;
      }
      default: json(res, { ok: false, error: "unknown_cmd", cmd }, 400); return;
    }
    bus.publish({ type: `audio.${cmd}`, ts: Date.now(), payload: { via: "music-app" } });
    json(res, { ok: true, cmd, result, hint, state: audio.state() });
    return;
  }

  json(res, { error: "not_found", tryThese: ["/", "/health", "/devices", "/events/recent"] }, 404);
};

createServer(handler).listen(PORT, () => {
  connectivity.startHeartbeat();
  console.log(`🏠 open-home hub listening on http://localhost:${PORT}`);
  console.log(`   agent     → ${ai.aiEnabled() ? ai.provider() + " (cloud opt-in)" : agent.modelLabel}`);
});

// HTTPS with a self-signed cert so browsers grant microphone access for real voice.
try {
  const key = readFileSync(new URL("../../../certs/key.pem", import.meta.url));
  const cert = readFileSync(new URL("../../../certs/cert.pem", import.meta.url));
  createHttpsServer({ key, cert }, handler).listen(HTTPS_PORT, () => {
    console.log(`   https     → https://localhost:${HTTPS_PORT}/ (voice-enabled)`);
  });
} catch {
  console.log("   https     → disabled (no certs/)");
}
