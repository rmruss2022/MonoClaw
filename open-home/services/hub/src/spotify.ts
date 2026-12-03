/**
 * Real Spotify integration — OAuth 2.0 Authorization Code + Web API.
 *
 * Setup (one time):
 *   1. Create an app at https://developer.spotify.com/dashboard
 *   2. Add a Redirect URI that matches SPOTIFY_REDIRECT_URI below
 *      (e.g. https://<your-tunnel>/audio/spotify/callback)
 *   3. Set env: SPOTIFY_CLIENT_ID, SPOTIFY_CLIENT_SECRET, SPOTIFY_REDIRECT_URI
 *
 * Tokens persist to <data>/spotify-tokens.json so sign-in survives restarts.
 */
import { readFile, writeFile, mkdir } from "node:fs/promises";
import { AsyncLocalStorage } from "node:async_hooks";

// Voice turns propagate cancellation through token refresh and every Spotify call.
const requestSignal = new AsyncLocalStorage<AbortSignal>();
export function withRequestSignal<T>(signal: AbortSignal, operation: () => Promise<T>): Promise<T> {
  return requestSignal.run(signal, operation);
}

const CLIENT_ID = process.env.SPOTIFY_CLIENT_ID || "";
const CLIENT_SECRET = process.env.SPOTIFY_CLIENT_SECRET || "";
const REDIRECT_URI = process.env.SPOTIFY_REDIRECT_URI || "http://127.0.0.1:4700/audio/spotify/callback";
const SCOPES = [
  "user-read-private", "user-read-email",
  "playlist-read-private", "playlist-read-collaborative",
  "user-library-read", "user-library-modify", "user-top-read",
  "user-read-playback-state", "user-modify-playback-state", "streaming",
].join(" ");

const DATA_DIR = new URL("../.data/", import.meta.url);
const TOKEN_FILE = new URL("../.data/spotify-tokens.json", import.meta.url);
const PROFILE_FILE = new URL("../.data/spotify-profile.json", import.meta.url);

interface Tokens { access_token: string; refresh_token: string; expires_at: number; }
let tokens: Tokens | null = null;
let profile: { name: string; email?: string; image?: string; product?: string } | null = null;

export function configured(): boolean { return !!(CLIENT_ID && CLIENT_SECRET); }
export function connected(): boolean { return !!tokens?.refresh_token; }
export function redirectUri(): string { return REDIRECT_URI; }

export function status() {
  return { configured: configured(), connected: connected(), profile, redirectUri: REDIRECT_URI, rateLimited: rateLimited(), retryAfterMs: retryAfterMs() };
}

export async function load(): Promise<void> {
  try { profile = JSON.parse(await readFile(PROFILE_FILE, "utf8")); } catch {}
  try {
    tokens = JSON.parse(await readFile(TOKEN_FILE, "utf8"));
    await me().catch(() => {}); // warm the profile (keeps cached one if this fails)
  } catch { tokens = null; }
}

async function persist(): Promise<void> {
  await mkdir(DATA_DIR, { recursive: true });
  await writeFile(TOKEN_FILE, JSON.stringify(tokens), { mode: 0o600 });
}

export function authUrl(state: string): string {
  const p = new URLSearchParams({
    response_type: "code", client_id: CLIENT_ID, scope: SCOPES,
    redirect_uri: REDIRECT_URI, state, show_dialog: "false",
  });
  return `https://accounts.spotify.com/authorize?${p.toString()}`;
}

function basicAuth(): string { return "Basic " + Buffer.from(`${CLIENT_ID}:${CLIENT_SECRET}`).toString("base64"); }

export async function exchangeCode(code: string): Promise<boolean> {
  const body = new URLSearchParams({ grant_type: "authorization_code", code, redirect_uri: REDIRECT_URI });
  const r = await fetch("https://accounts.spotify.com/api/token", {
    signal: requestSignal.getStore(),
    method: "POST", headers: { Authorization: basicAuth(), "Content-Type": "application/x-www-form-urlencoded" }, body,
  });
  if (!r.ok) { console.log("[spotify] token exchange failed", r.status, await r.text()); return false; }
  const j: any = await r.json();
  tokens = { access_token: j.access_token, refresh_token: j.refresh_token, expires_at: Date.now() + (j.expires_in - 60) * 1000 };
  await persist(); await me().catch(() => {});
  return true;
}

export function disconnect(): void { tokens = null; profile = null; persist().catch(() => {}); }

async function accessToken(): Promise<string | null> {
  if (!tokens) return null;
  if (Date.now() < tokens.expires_at) return tokens.access_token;
  const body = new URLSearchParams({ grant_type: "refresh_token", refresh_token: tokens.refresh_token });
  const r = await fetch("https://accounts.spotify.com/api/token", {
    signal: requestSignal.getStore(),
    method: "POST", headers: { Authorization: basicAuth(), "Content-Type": "application/x-www-form-urlencoded" }, body,
  });
  if (!r.ok) { console.log("[spotify] refresh failed", r.status); return null; }
  const j: any = await r.json();
  tokens.access_token = j.access_token;
  tokens.expires_at = Date.now() + (j.expires_in - 60) * 1000;
  if (j.refresh_token) tokens.refresh_token = j.refresh_token;
  await persist();
  return tokens.access_token;
}

// Global rate-limit gate: when Spotify returns 429 we back off for Retry-After
// and short-circuit every call until then, so we stop hammering the API.
let rateLimitedUntil = 0;
export function rateLimited(): boolean { return Date.now() < rateLimitedUntil; }
export function retryAfterMs(): number { return Math.max(0, rateLimitedUntil - Date.now()); }

async function api(path: string, init?: RequestInit): Promise<any> {
  requestSignal.getStore()?.throwIfAborted();
  if (Date.now() < rateLimitedUntil) throw new Error("rate_limited");
  const tok = await accessToken();
  if (!tok) throw new Error("not_connected");
  const r = await fetch(`https://api.spotify.com/v1${path}`, {
    signal: requestSignal.getStore(),
    ...init, headers: { ...(init?.headers || {}), Authorization: `Bearer ${tok}` },
  });
  if (r.status === 429) {
    const ra = Number(r.headers.get("retry-after") || "10");
    // honor Spotify's Retry-After but cap our self-gate at 10 min so a long
    // penalty only darkens us in short probe cycles instead of for over an hour
    rateLimitedUntil = Date.now() + (Math.min(ra, 600) + 1) * 1000;
    console.log(`[spotify] 429 — server asked ${ra}s, backing off ${Math.min(ra, 600)}s`);
    throw new Error("rate_limited");
  }
  if (r.status === 204) return {};
  const txt = await r.text();
  if (!r.ok) throw new Error(`spotify_${r.status}: ${txt.slice(0, 200)}`);
  return txt ? JSON.parse(txt) : {};
}

/** Short-lived access token for the browser Web Playback SDK (plays in the page). */
export async function webToken() {
  const t = await accessToken();
  if (!t || !tokens) throw new Error("not_connected");
  return { access_token: t, expires_in: Math.max(30, Math.floor((tokens.expires_at - Date.now()) / 1000)) };
}

export async function me() {
  // during a rate-limit window, keep showing the last-known profile instead of
  // re-fetching (which would just fail and flip the UI to "not connected")
  if (profile && rateLimited()) return profile;
  try {
    const j = await api("/me");
    profile = { name: j.display_name || j.id, email: j.email, image: j.images?.[0]?.url, product: j.product };
    writeFile(PROFILE_FILE, JSON.stringify(profile), { mode: 0o600 }).catch(() => {});
    return profile;
  } catch (e) { if (profile) return profile; throw e; }
}

export async function playlists(limit = 50) {
  const j = await api(`/me/playlists?limit=${limit}`);
  return (j.items || []).map((p: any) => ({
    // Spotify's newer shape carries the track count under `items.total`; keep
    // the legacy `tracks.total` as a fallback.
    id: p.id, uri: p.uri, name: p.name, tracks: p.items?.total ?? p.tracks?.total ?? 0,
    image: p.images?.[0]?.url, owner: p.owner?.display_name, ownerId: p.owner?.id,
  }));
}

export async function liked(limit = 50) {
  const j = await api(`/me/tracks?limit=${limit}`);
  return (j.items || []).map((it: any) => trackOf(it.track));
}

export async function topTracks(limit = 20) {
  const j = await api(`/me/top/tracks?limit=${limit}&time_range=medium_term`);
  return (j.items || []).map(trackOf);
}

export async function playlistTracks(id: string) {
  // The dedicated /playlists/{id}/tracks endpoint 403s for new apps. The base
  // playlist endpoint works, but Spotify's newer response shape renamed the
  // paging wrapper (`tracks` -> `items`) and each entry's payload
  // (`track` -> `item`). Read the new shape, falling back to the legacy one.
  const j = await api(`/playlists/${id}?limit=100`);
  const page = j.items ?? j.tracks ?? {};
  const rows = page.items ?? [];
  return rows.map((it: any) => trackOf(it.item ?? it.track)).filter((t: any) => t.id);
}

// Development-mode Spotify apps cap the search `limit` at 10 (higher values
// 400 with "Invalid limit"), so page with offset to gather more when asked.
export async function search(q: string, want = 10) {
  const PAGE = 10;
  const out: any[] = [];
  for (let offset = 0; out.length < want && offset < 60; offset += PAGE) {
    const j = await api(`/search?type=track&limit=${PAGE}&offset=${offset}&q=${encodeURIComponent(q)}`);
    const items = j.tracks?.items || [];
    out.push(...items.map(trackOf));
    if (items.length < PAGE) break;
  }
  return out.slice(0, want);
}

// Search artists by name, best match first (so "play <artist>" resolves to the
// artist, not a fuzzy track-title match like "Five Little Monkeys by Hap Palmer").
export async function searchArtist(q: string, want = 5) {
  const j = await api(`/search?type=artist&limit=${want}&q=${encodeURIComponent(q)}`);
  const items = j.artists?.items || [];
  return items.filter(Boolean).map((a: any) => ({
    id: a.id, name: a.name, uri: a.uri,
    popularity: a.popularity || 0, followers: a.followers?.total || 0,
  }));
}

// An artist's current top tracks (for "play <artist>"). market=from_token uses the
// token's country so we get a playable, region-correct set.
export async function artistTopTracks(artistId: string) {
  const j = await api(`/artists/${artistId}/top-tracks?market=from_token`);
  return (j.tracks || []).map(trackOf).filter((t: any) => t.uri);
}

// Search Spotify's PUBLIC/editorial playlists (e.g. "Today's Top Hits", "RapCaviar",
// genre/mood mixes) — the catalog the user doesn't personally own.
export async function searchPlaylists(q: string, want = 5) {
  const j = await api(`/search?type=playlist&limit=${want}&q=${encodeURIComponent(q)}`);
  const items = j.playlists?.items || [];
  return items.filter(Boolean).map((p: any) => ({
    id: p.id, name: p.name, uri: p.uri,
    owner: p.owner?.display_name || "",
    tracks: p.tracks?.total || 0,
  }));
}

export async function devices() {
  const j = await api("/me/player/devices");
  return (j.devices || []).map((d: any) => ({
    id: d.id, name: d.name, type: d.type, active: d.is_active, volume: d.volume_percent,
    // a "room" is a server-side openhome endpoint (librespot Speaker) — never the
    // user's phone / Mac / a browser tab. These are the only things the Music tab
    // offers as rooms: Spotify → this server (librespot) → the room's speaker.
    room: d.type === "Speaker" || /^openhome[\s·:-]/i.test(String(d.name || "")),
  }));
}

/** Resolve an openhome room name to its server-side librespot Connect endpoint.
 *  Returns null when no openhome endpoint is logged in yet (needs one activation). */
export async function deviceForRoom(room: string): Promise<{ id: string; name: string } | null> {
  const ds = await devices();
  const rooms = ds.filter((d: any) => d.room);
  if (!rooms.length) return null;
  const r = (room || "").toLowerCase().trim();
  return rooms.find((d: any) => String(d.name).toLowerCase().includes(r)) || rooms[0];
}

/** Pick a Connect device. "auto" follows whatever is already playing (so the
 *  phone and Mac stay in sync); a named prefer forces that device; falls back
 *  to the Mac web player when nothing is active. */
export async function pickDeviceId(prefer = "auto"): Promise<{ id: string; name: string } | null> {
  const ds = await devices();
  if (!ds.length) return null;
  const p = prefer.toLowerCase();
  const d = (p && p !== "auto" && ds.find((x: any) => (x.name || "").toLowerCase().includes(p)))
    || ds.find((x: any) => x.active)                                                   // follow the active device
    || ds.find((x: any) => (x.name || "").toLowerCase().includes("mac") || (x.name || "").toLowerCase().includes("book"))
    || ds.find((x: any) => x.type === "Computer")
    || ds[0];
  return { id: d.id, name: d.name };
}

/** Move playback to a specific Connect device (the "send to iPhone/Mac" action). */
export async function transfer(deviceId: string, play = true) {
  await api("/me/player", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ device_ids: [deviceId], play }) });
  return { ok: true };
}

/** Set a Connect device's volume (0-100). Not all devices accept it (e.g. iOS caps it). */
export async function setDeviceVolume(deviceId: string, percent: number) {
  const v = Math.max(0, Math.min(100, Math.round(percent)));
  await api(`/me/player/volume?volume_percent=${v}&device_id=${deviceId}`, { method: "PUT" });
  return { ok: true };
}

/** Play a context (playlist uri) or track uris. Defaults output to the MacBook.
 *  `offset` starts a context at a track — a number (position) or a track URI —
 *  so the player has the rest of the playlist queued for next/prev. */
export async function play(opts: { contextUri?: string; uris?: string[]; offset?: number | string; deviceId?: string; prefer?: string }) {
  let deviceId = opts.deviceId, deviceName = "";
  if (!deviceId) { const d = await pickDeviceId(opts.prefer ?? "auto"); if (!d) throw new Error("no_device"); deviceId = d.id; deviceName = d.name; }
  const body: any = {};
  if (opts.contextUri) body.context_uri = opts.contextUri;
  if (opts.uris) body.uris = opts.uris;
  if (opts.offset != null) body.offset = typeof opts.offset === "number" ? { position: opts.offset } : { uri: opts.offset };
  await api(`/me/player/play?device_id=${deviceId}`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  return { ok: true, device: deviceName };
}

export async function seek(ms: number) {
  await api(`/me/player/seek?position_ms=${Math.max(0, Math.round(ms))}`, { method: "PUT" });
  return { ok: true };
}

export async function transportRemote(action: "play" | "pause" | "next" | "previous") {
  const m = action === "play" ? "PUT" : action === "pause" ? "PUT" : "POST";
  const path = action === "play" ? "/me/player/play" : action === "pause" ? "/me/player/pause" : `/me/player/${action}`;
  await api(path, { method: m });
  return { ok: true };
}

/** What Spotify is actually playing right now (drives the Now Playing bar). */
export async function currentlyPlaying() {
  // additional_types is not optional once audiobooks are in play: this endpoint
  // returns nothing at all for anything that is not a track by default, so
  // "what's playing?" answers "nothing" in the middle of a chapter.
  const j = await api("/me/player/currently-playing?additional_types=episode,track");
  if (!j || !j.item) return null;
  const t = j.item;
  const isEpisode = t.type === "episode";
  return {
    source: "spotify" as const, id: t.id,
    title: t.name,
    // A chapter has no artists; the author/publisher lives on the show.
    artist: isEpisode
      ? (t.show?.publisher || t.show?.name || "")
      : (t.artists || []).map((a: any) => a.name).join(", "),
    album: isEpisode ? (t.show?.name ?? "") : (t.album?.name ?? ""),
    art: (isEpisode ? t.images?.[0]?.url : t.album?.images?.[0]?.url) ?? "",
    kind: isEpisode ? "chapter" : "track",
    playing: !!j.is_playing, positionMs: j.progress_ms ?? 0, durationMs: t.duration_ms ?? 0,
    device: j.device?.name ?? "",
  };
}

/**
 * Audiobooks.
 *
 * No new service, no new auth and no DRM to fight: Spotify's catalogue is
 * reachable with the token this house already holds, and the account is
 * entitled — verified against "Atomic Habits", which returns 29 chapters with
 * is_playable: true and no restrictions.
 *
 * An audiobook's own URI is a `spotify:show:...` CONTEXT; its chapters come
 * back as `spotify:episode:...`. Playing the show context resumes where he
 * left off, which is exactly what "put my audiobook back on" should do.
 */
const MARKET = process.env.SPOTIFY_MARKET || "US";

export interface Audiobook { id: string; name: string; authors: string; narrators: string; chapters: number; uri: string }

const bookOf = (b: any): Audiobook => ({
  id: b.id,
  name: b.name,
  authors: (b.authors || []).map((a: any) => a.name).join(", "),
  narrators: (b.narrators || []).map((a: any) => a.name).join(", "),
  chapters: b.total_chapters ?? 0,
  uri: b.uri,
});

export async function searchAudiobooks(q: string, want = 5): Promise<Audiobook[]> {
  const j = await api(`/search?type=audiobook&market=${MARKET}&limit=${want}&q=${encodeURIComponent(q)}`);
  return (j.audiobooks?.items || []).filter(Boolean).map(bookOf);
}

/** The ones he has saved, so "continue my audiobook" needs no title. */
export async function savedAudiobooks(want = 20): Promise<Audiobook[]> {
  const j = await api(`/me/audiobooks?limit=${want}&market=${MARKET}`);
  return (j.items || []).map((x: any) => x.audiobook ?? x).filter(Boolean).map(bookOf);
}

export async function saveAudiobook(id: string) {
  await api(`/me/audiobooks?ids=${encodeURIComponent(id)}`, { method: "PUT" });
  return { ok: true };
}

/**
 * Jump relative to where we are — "skip back thirty seconds".
 *
 * The seek endpoint takes an absolute position, so a relative jump needs the
 * current one first. Clamped to the item's length, because seeking past the
 * end of a chapter silently does nothing on some devices.
 */
export async function skipBy(seconds: number) {
  const np = await currentlyPlaying();
  if (!np) return { ok: false, reason: "nothing is playing" };
  const target = Math.max(0, Math.min(np.durationMs - 2000, np.positionMs + seconds * 1000));
  await seek(target);
  return { ok: true, positionMs: target, title: np.title };
}

/** Current track's tempo (BPM) for beat-matching party mode. null if unavailable
 * (the audio-features endpoint 403s for some newer apps — party mode falls back). */
export async function trackTempo(): Promise<number | null> {
  try {
    const np = await currentlyPlaying();
    if (!np?.id) return null;
    const j = await api(`/audio-features/${np.id}`);
    return typeof j?.tempo === "number" ? j.tempo : null;
  } catch { return null; }
}

/** Shuffle / repeat / save — fuller player control for the voice agent. */
export async function shuffle(on: boolean) { await api(`/me/player/shuffle?state=${on}`, { method: "PUT" }); return { ok: true }; }
export async function repeat(mode: "track" | "context" | "off") { await api(`/me/player/repeat?state=${mode}`, { method: "PUT" }); return { ok: true }; }
export async function saveCurrent() {
  const c = await currentlyPlaying();
  if (!c?.id) return null;
  await api(`/me/tracks?ids=${c.id}`, { method: "PUT" });
  return c;
}

function trackOf(t: any) {
  if (!t) return { id: "" };
  return {
    id: t.id, uri: t.uri, title: t.name,
    artist: (t.artists || []).map((a: any) => a.name).join(", "),
    album: t.album?.name, image: t.album?.images?.[0]?.url,
    durationMs: t.duration_ms,
  };
}
