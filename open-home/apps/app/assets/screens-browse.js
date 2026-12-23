/* Spotify browse and search, ported from /v2/music.
 *
 * This was the largest functional hole in the redesign: the new Music screen
 * could control what was already playing but gave you no way to START
 * anything. v2 had search, your playlists, top tracks and recently liked.
 *
 *   GET  /audio/spotify/home   -> { mixes, playlists[50], liked[50], top[20] }
 *   GET  /audio/spotify/search?q=
 *   POST /audio/command { cmd:"spotify-play", uri|uris|contextUri, room? }
 *
 * Playback is routed to the SELECTED ROOM when one is chosen, using the same
 * global room selector as every other screen, so "play this" means "play this
 * where I am" rather than wherever Spotify was last used.
 */
import {
  el, register, Store, toast, audioCmd, ICON, svg, header, cicon,
  roomBar, knownRooms,
} from "./app.js";

const dash = "—";

async function getJSON(path) {
  const r = await fetch(path, { credentials: "same-origin" });
  if (!r.ok) { const e = new Error("HTTP " + r.status); e.status = r.status; throw e; }
  return r.json();
}

const play = async (payload) => {
  const body = Object.assign({ cmd: "spotify-play" }, payload);
  if (Store.room) body.room = Store.room;
  const j = await audioCmd("spotify-play", body);
  if (j && j.hint === "no_device") {
    toast("Spotify has no active device — start playback once on a speaker.");
  }
  setTimeout(() => Store.refresh(["audio"]), 600);
};

function trackRow(t, onPlay) {
  return el("div", { class: "card lg browserow", onclick: onPlay },
    el("div", { class: "vrow" },
      t.image
        ? el("img", { class: "thumb", src: t.image, alt: "", loading: "lazy" })
        : cicon(ICON.speaker),
      el("div", { class: "nm" },
        el("b", { text: t.title || t.name || dash }),
        el("span", { text: [t.artist, t.album].filter(Boolean).join(" · ") || dash })),
      el("span", { class: "playmini", html: '<svg viewBox="0 0 24 24"><path d="M7 4l13 8-13 8z"/></svg>' })));
}

function shelf(title, nodes) {
  if (!nodes.length) return null;
  return el("div", {},
    el("div", { class: "rowlbl", style: { textAlign: "left" }, text: title }),
    ...nodes);
}

register("/browse", {
  title: "Browse",
  needs: [],
  state: { home: null, results: null, q: "", loading: false, authed: null },

  render({ root }) {
    const S = this.state;

    const input = el("input", {
      class: "searchbox", type: "search", placeholder: "Search Spotify…",
      "aria-label": "Search Spotify",
    });
    this._input = input;

    let debounce = null;
    const runSearch = async (q) => {
      S.q = q;
      if (!q.trim()) { S.results = null; this.paint({ root }); return; }
      try {
        const j = await getJSON("/audio/spotify/search?q=" + encodeURIComponent(q));
        S.results = j.tracks || [];
      } catch (e) {
        S.results = [];
        if (e.status === 401) S.authed = false;
      }
      this.paint({ root });
    };
    // debounced: a keystroke per request would rate-limit Spotify within a word
    input.addEventListener("input", () => {
      clearTimeout(debounce);
      debounce = setTimeout(() => runSearch(input.value), 320);
    });
    input.addEventListener("search", () => runSearch(input.value));

    root.append(
      header("Browse", "", { classic: "/v2/music" }),
      el("div", { class: "card lg", style: { marginTop: "16px" } }, input),
      roomBar(knownRooms),
      el("div", { "data-id": "body" }),
      el("div", { class: "note", "data-id": "note", text: "loading your library…" }),
    );
  },

  paint({ root }) {
    const S = this.state;
    const body = root.querySelector('[data-id="body"]');
    const note = root.querySelector('[data-id="note"]');
    if (!body) return;

    if (S.authed === false) {
      body.replaceChildren(el("div", { class: "card lg" },
        el("div", { class: "cname", text: "Spotify is not connected" }),
        el("div", { class: "croom", style: { marginTop: "6px" },
          text: "Browsing and search need a linked Spotify account." }),
        el("div", { class: "acts" },
          el("a", { class: "chip", href: "/audio/spotify/login", text: "Connect Spotify" }))));
      note.textContent = "spotify not linked";
      return;
    }

    if (S.results) {
      body.replaceChildren(
        shelf(S.results.length ? `Results for “${S.q}”` : `Nothing for “${S.q}”`,
          S.results.slice(0, 25).map((t) => trackRow(t, () => play({ uri: t.uri })))) ||
        el("div", { class: "note", text: "no matches" }));
      note.textContent = S.results.length + " result" + (S.results.length === 1 ? "" : "s") +
        (Store.room ? " · plays in " + Store.room : "");
      return;
    }

    const H = S.home;
    if (!H) { note.textContent = S.loading ? "loading your library…" : "nothing loaded"; return; }

    const pl = (H.playlists || []).slice(0, 10).map((p) =>
      el("div", { class: "card lg browserow",
        onclick: () => play({ contextUri: p.uri }) },
        el("div", { class: "vrow" }, cicon(ICON.speaker),
          el("div", { class: "nm" },
            el("b", { text: p.name || dash }),
            el("span", { text: (p.tracks != null ? p.tracks + " tracks" : "") +
                               (p.owner ? " · " + p.owner : "") })),
          el("span", { class: "playmini", html: '<svg viewBox="0 0 24 24"><path d="M7 4l13 8-13 8z"/></svg>' }))));

    body.replaceChildren(...[
      shelf("Top tracks", (H.top || []).slice(0, 8).map((t) => trackRow(t, () => play({ uri: t.uri })))),
      shelf("Recently liked", (H.liked || []).slice(0, 8).map((t) => trackRow(t, () => play({ uri: t.uri })))),
      shelf("Your playlists", pl),
    ].filter(Boolean));

    const n = (H.top || []).length + (H.liked || []).length + (H.playlists || []).length;
    note.textContent = "live · " + n + " items" +
      (Store.room ? " · plays in " + Store.room : " · plays on the active device");
  },

  async mount({ root }) {
    const S = this.state;
    if (S.home || S.loading) { this.paint({ root }); return; }
    S.loading = true;
    try {
      S.home = await getJSON("/audio/spotify/home");
      S.authed = true;
    } catch (e) {
      if (e.status === 401) S.authed = false;
      else toast("Could not load Spotify: " + e.message);
    }
    S.loading = false;
    this.paint({ root });
  },

  update({ root }) { this.paint({ root }); },
});
