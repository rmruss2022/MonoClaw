/**
 * Music curator agent — generates a handful of "what to play right now" picks.
 *
 * Uses Gemini to propose 4 varied listening options (seeded by the user's Spotify
 * top tracks + optional mood), then resolves each to real, playable tracks via
 * Spotify search (playlist-track reads are restricted, but search is not). Each pick
 * comes back with track URIs you can fire straight into playback — ideal for a
 * 4-option remote gesture.
 */
import { readFileSync, writeFileSync, mkdirSync } from "node:fs";
import { homedir } from "node:os";
import * as spotify from "./spotify.ts";

const MODEL = "gemini-flash-latest";
function key(): string {
  try { return process.env.GEMINI_API_KEY || readFileSync(`${homedir()}/.gemini/imagekey`, "utf8").trim(); } catch { return ""; }
}
export function enabled(): boolean { return !!key(); }

// ---- Persistent cache: keep generated mixes and only refresh every few hours ----
const DATA_DIR = new URL("../.data/", import.meta.url);
const CACHE_FILE = new URL("../.data/curator-cache.json", import.meta.url);
const TTL_MS = 6 * 60 * 60 * 1000; // regenerate at most every 6 hours
type CacheEntry = { at: number; picks: any[] };
function loadCache(): Record<string, CacheEntry> {
  try { return JSON.parse(readFileSync(CACHE_FILE, "utf8")); } catch { return {}; }
}
function saveCache(c: Record<string, CacheEntry>) {
  try { mkdirSync(DATA_DIR, { recursive: true }); writeFileSync(CACHE_FILE, JSON.stringify(c)); } catch (e) { console.log("[curator] cache save:", (e as Error).message); }
}

interface Pick { label: string; vibe: string; query: string; }

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

/* ---- What he has actually been asking for ---------------------------------
 *
 * Spotify's /me/top/tracks is medium_term - roughly six months - so it
 * describes a listening HABIT, not a mood. Someone who has played indie all
 * year but spent this week asking for dark techno was being curated for the
 * year. Nothing in the hub remembered the asking itself, so the one signal
 * that is actually current was the one signal nobody kept.
 *
 * This is a deliberately small, boring file: the last few things he searched
 * for or asked to play, newest first, de-duplicated. No listening counts, no
 * scores, no profile - just the words he used, which is what a language model
 * can actually make use of.
 */
const REQ_FILE = new URL("../.data/curator-requests.json", import.meta.url);
const REQ_KEEP = 40;
interface Req { q: string; at: number }

function loadRequests(): Req[] {
  try {
    const v = JSON.parse(readFileSync(REQ_FILE, "utf8"));
    return Array.isArray(v) ? v.filter((r) => r && typeof r.q === "string") : [];
  } catch { return []; }
}

/** Record a music request. Safe to call from anywhere; never throws. */
export function noteRequest(q: string): void {
  const text = String(q || "").trim().slice(0, 120);
  // One or two characters is a keystroke from a search-as-you-type box, not a
  // request. Recording those would bury the real asks in prefixes.
  if (text.length < 3) return;
  try {
    const list = loadRequests();
    const key = text.toLowerCase();
    const next: Req[] = [{ q: text, at: Date.now() }];
    for (const r of list) {
      if (r.q.toLowerCase() === key) continue;          // keep only the newest
      // Drop a request that is merely a prefix of this one: typing "dark",
      // "dark te", "dark techno" is one intention, not three.
      if (key.startsWith(r.q.toLowerCase()) && Date.now() - r.at < 120000) continue;
      next.push(r);
      if (next.length >= REQ_KEEP) break;
    }
    mkdirSync(DATA_DIR, { recursive: true });
    writeFileSync(REQ_FILE, JSON.stringify(next));
  } catch { /* a dropped request must never break playback */ }
}

/** The last few things he asked for, newest first. */
export function recentRequests(n = 12): string[] {
  return loadRequests().slice(0, n).map((r) => r.q);
}

function fallback(): Pick[] {
  return [
    { label: "Focus Flow", vibe: "calm instrumentals to lock in", query: "focus instrumental beats" },
    { label: "Golden Hour", vibe: "warm mellow indie", query: "chill sunset indie" },
    { label: "Kitchen Dance", vibe: "upbeat feel-good", query: "feel good pop dance hits" },
    { label: "Late Night", vibe: "moody after-hours", query: "late night r&b lofi" },
  ];
}

async function propose(mood: string): Promise<Pick[]> {
  const k = key();
  let seed = "";
  try { if (spotify.connected()) { const top = await spotify.topTracks(); seed = top.slice(0, 12).map((t: any) => `${t.title} — ${t.artist}`).join("; "); } } catch {}
  const asked = recentRequests(12);
  if (!k) return fallback();
  /* Two different signals, labelled as two different things so the model does
     not average them into mush. Top tracks are a six-month habit; the recent
     asks are this week. When they disagree, what he has been ASKING for is
     the better guide to what he wants now - the habit is why he might like
     the result, not what he is in the mood for. */
  const prompt = `You are openhome's music curator. Suggest exactly 4 distinct listening options ${mood ? `for this vibe: "${mood}"` : "for right now"}.
${seed ? `Long-term listening habit (last ~6 months of top tracks): ${seed}` : ""}
${asked.length ? `What he has actually been asking for lately, newest first: ${asked.join("; ")}. Lean on these - they are current, the habit above is not.` : ""}
Make the 4 genuinely varied (different energy/genre). Return ONLY JSON:
{"picks":[{"label":"<3-5 word name>","vibe":"<one short line why>","query":"<a Spotify search query that finds this vibe>"}]}`;
  try {
    const r = await fetch(`https://generativelanguage.googleapis.com/v1beta/models/${MODEL}:generateContent`, {
      method: "POST", headers: { "x-goog-api-key": k, "Content-Type": "application/json" },
      body: JSON.stringify({ contents: [{ parts: [{ text: prompt }] }], generationConfig: { responseMimeType: "application/json", temperature: 1.0 } }),
    });
    const j: any = await r.json();
    const txt = j?.candidates?.[0]?.content?.parts?.map((p: any) => p.text).join("") || "{}";
    const picks = (JSON.parse(txt).picks || []).filter((p: any) => p.label && p.query).slice(0, 4);
    return picks.length ? picks : fallback();
  } catch (e) { console.log("[curator]", (e as Error).message); return fallback(); }
}

async function generate(mood: string) {
  const picks = await propose(mood);
  const out = [];
  for (const p of picks) {
    let tracks: any[] = [];
    // resolve tracks with a couple of retries — a too-narrow query can miss, so
    // fall back to the mix label as a broader query. Bail out immediately if
    // Spotify is rate-limiting us (retrying would only make the 429 worse).
    for (const q of [p.query, p.label, p.query]) {
      if (tracks.length >= 5 || spotify.rateLimited()) break;
      try { if (spotify.connected()) tracks = (await spotify.search(q, 25)).slice(0, 25); } catch { if (spotify.rateLimited()) break; }
      if (tracks.length < 5) await sleep(400);
    }
    out.push({
      label: p.label, vibe: p.vibe, query: p.query,
      image: tracks[0]?.image || "", count: tracks.length,
      uris: tracks.map((t) => t.uri).filter(Boolean),
      tracks: tracks.map((t) => ({ title: t.title, artist: t.artist, image: t.image, uri: t.uri, durationMs: t.durationMs })),
      sample: tracks.slice(0, 3).map((t) => `${t.title} — ${t.artist}`),
    });
  }
  return out;
}

/** Return curated mixes. Cached on disk per mood; regenerated only every ~6h
 *  (or immediately when `force` is set, e.g. the user hits Refresh). */
export async function curate(mood = "", force = false) {
  /* The cache key has to include what he has been asking for, or the feature
     is invisible: mixes are kept for six hours, so a mood that is "the same
     string as last time" would keep serving a set generated before this
     week's requests existed. A short fingerprint of the recent asks means new
     requests produce a new key, and therefore a fresh mix, while repeated
     identical state still hits the cache. */
  const fp = recentRequests(12).join("|").toLowerCase();
  let h = 0;
  for (let i = 0; i < fp.length; i++) h = (Math.imul(31, h) + fp.charCodeAt(i)) | 0;
  const cacheKey = `${mood.trim().toLowerCase() || "__default"}#${(h >>> 0).toString(36)}`;
  const cache = loadCache();
  const hit = cache[cacheKey];
  if (!force && hit && (Date.now() - hit.at) < TTL_MS && hit.picks?.length) {
    return hit.picks;
  }
  const out = await generate(mood);
  // only cache a full, good set — every mix must have songs (avoids caching a
  // partial result when Spotify rate-limits mid-generation)
  if (out.length && out.every((p) => p.uris?.length)) {
    cache[cacheKey] = { at: Date.now(), picks: out };
    saveCache(cache);
    return out;
  }
  // partial/empty generation — prefer the last good cache, else return what we got
  return hit?.picks?.length ? hit.picks : out;
}

/** When the cache for a mood was last generated (ms epoch), or 0 if never. */
export function cachedAt(mood = ""): number {
  const c = loadCache();
  return c[(mood.trim().toLowerCase() || "__default")]?.at || 0;
}
