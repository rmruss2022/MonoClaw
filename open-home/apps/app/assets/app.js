/* openhome - single-page app shell.
 *
 * Before this, every tab was its own HTML document: switching tabs re-parsed
 * the page, re-downloaded the room backdrop, re-fetched every endpoint and
 * flashed. It felt like relaunching the app, because it was.
 *
 * Structure, deliberately like a native tab navigator:
 *   - ONE persistent shell owns the backdrop and the tab bar. They are created
 *     once and never touched again by navigation, which is what removes the
 *     flash - the backdrop image is never re-decoded.
 *   - Screens are objects with render/mount/unmount. Only the <main> contents
 *     are replaced.
 *   - A shared Store polls the hub and notifies the active screen. Screens no
 *     longer each run their own timer, so switching tabs shows data that is
 *     already in memory: the new tab is populated on the first frame.
 *   - Scroll position is remembered per tab, as a tab navigator does.
 */

/* ------------------------------------------------------------------ util -- */
export const $ = (sel, root = document) => root.querySelector(sel);
export const el = (tag, attrs = {}, ...kids) => {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v == null) continue;
    if (k === "class") n.className = v;
    else if (k === "html") n.innerHTML = v;            // only for inline SVG we author
    else if (k === "text") n.textContent = v;          // user data always lands here
    else if (k.startsWith("on") && typeof v === "function") n.addEventListener(k.slice(2), v);
    else if (k === "style" && typeof v === "object") Object.assign(n.style, v);
    else n.setAttribute(k, v);
  }
  for (const c of kids.flat()) if (c != null) n.append(c);
  return n;
};
export const clamp01 = (n) => Math.max(0, Math.min(1, n));
export const mmss = (ms) => {
  const s = Math.max(0, Math.round((ms || 0) / 1000));
  return Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0");
};
export const ago = (ts) => {
  if (!ts) return "";
  const s = Math.max(0, Math.round((Date.now() - ts) / 1000));
  if (s < 60) return s + "s ago";
  if (s < 3600) return Math.round(s / 60) + "m ago";
  if (s < 86400) return Math.round(s / 3600) + "h ago";
  return Math.round(s / 86400) + "d ago";
};

export function toast(msg) {
  const t = el("div", { class: "toast lg pill", text: msg });
  document.body.append(t);
  setTimeout(() => t.remove(), 2800);
}

/* ------------------------------------------------------------------ data -- */
const ENDPOINTS = {
  home:     "/home",
  lights:   "/lights/state",
  climate:  "/climate/state",
  audio:    "/audio/state",
  checkins: "/checkins?limit=4",
};

export const Store = {
  data: {},
  failed: {},
  subs: new Set(),
  needs: new Set(),
  timer: null,
  /* Global room filter, shared by every screen that is room-scoped.
     null means the whole house. Kept here rather than per-screen so that
     picking a room on Lights and then opening Devices shows the SAME room -
     a per-screen selection would silently disagree with itself. */
  room: null,
  roomSubs: new Set(),
  setRoom(r) {
    this.room = r || null;
    try { localStorage.setItem("oh.room", this.room || ""); } catch {}
    for (const fn of this.roomSubs) { try { fn(this.room); } catch (e) { console.error(e); } }
    this.emit();
  },
  loadRoom() {
    try { this.room = localStorage.getItem("oh.room") || null; } catch {}
  },

  async get(path) {
    const r = await fetch(path, { credentials: "same-origin" });
    if (!r.ok) throw new Error(path + " " + r.status);
    return r.json();
  },

  /* Each key is fetched independently and failures are per-key: one dead
     endpoint must degrade one tile, never blank the app. */
  async refresh(keys = [...this.needs]) {
    await Promise.all(keys.map(async (k) => {
      try {
        this.data[k] = await this.get(ENDPOINTS[k]);
        delete this.failed[k];
      } catch (e) {
        this.failed[k] = e.message;
      }
    }));
    this.emit();
  },

  emit() { for (const fn of this.subs) { try { fn(this.data); } catch (e) { console.error(e); } } },
  sub(fn) { this.subs.add(fn); return () => this.subs.delete(fn); },

  /* Everything is polled, not just the visible screen's endpoints.

     Narrowing to the active screen saved five small LAN requests every eight
     seconds and cost the thing that actually matters: a tab you had not opened
     yet had no data, so it rendered empty and then filled in. "Preloaded"
     means the data is already there when you arrive. */
  setNeeds() {
    this.needs = new Set(Object.keys(ENDPOINTS));
    const missing = [...this.needs].filter((k) => !(k in this.data));
    if (missing.length) this.refresh(missing);
  },

  start(ms = 8000) {
    if (this.timer) return;
    this.timer = setInterval(() => { if (!document.hidden && !Store.paused) this.refresh(); }, ms);
    document.addEventListener("visibilitychange", () => {
      if (!document.hidden) this.refresh();      // catch up the moment we return
    });
  },
};

export async function cmd(endpoint, body) {
  const r = await fetch(endpoint, {
    method: "POST", credentials: "same-origin",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const j = await r.json().catch(() => ({}));
  if (j.hint) toast(j.hint);
  return j;
}
export const lightCmd   = (c, p = {}) => cmd("/lights/command",  Object.assign({ cmd: c }, p));
export const climateCmd = (c, p = {}) => cmd("/climate/command", Object.assign({ cmd: c }, p));
export const audioCmd   = (c, p = {}) => cmd("/audio/command",   Object.assign({ cmd: c }, p));

/* ---------------------------------------------------------------- router -- */
const SCREENS = {};
export function register(route, screen) { SCREENS[route] = screen; }

let currentRoute = null;
let currentScreen = null;
const scrollMemory = {};
/* Every screen is BUILT ONCE at boot and kept in the DOM, hidden.
   Navigation toggles visibility instead of constructing and destroying, so a
   tab you return to still has its scroll position, its selected room and its
   expanded rows - and appears with no build cost at all. */
const panes = new Map();      // route -> { el, screen, ctx, unsub }

export const TABS = [
  { route: "/control",  label: "Home" },
  { route: "/glass",    label: "Room" },
  { route: "/lights",   label: "Lights" },
  { route: "/climate",  label: "Climate" },
  { route: "/music",    label: "Music" },
  { route: "/browse",   label: "Browse" },
  { route: "/house",    label: "Devices" },
  { route: "/tvremote", label: "Remote" },
];

function normalise(path) {
  const p = (path || "/").replace(/\.html$/, "").replace(/\/+$/, "") || "/";
  if (p === "/" || p === "/app") return "/control";
  if (p === "/room") return "/glass";
  return p;
}

/** Build every registered screen up front, hidden. Called once. */
function buildPanes() {
  const main = $("#screen");
  for (const [route, screen] of Object.entries(SCREENS)) {
    const pane = el("div", { class: "pane", "data-route": route, hidden: "" });
    const ctx = { root: pane, store: Store, route };
    try {
      screen.render(ctx);
    } catch (e) {
      console.error(`[screen ${route}] render failed`, e);
      pane.append(el("div", { class: "card lg", style: { marginTop: "40px" },
        text: "This screen failed to build: " + e.message }));
    }
    /* IDs must not be duplicated across panes.

       Every screen names its parts the same way (#note, #hsub, #cur), which
       was fine when only one screen existed in the document. Preloading put
       all eight in at once, so document.getElementById("note") started
       returning a HIDDEN pane's node - invalid HTML, and it silently broke
       every global lookup (my own screenshot tool read "reading the hub..."
       from an off-screen pane and declared the page never loaded).

       Each id becomes data-id, scoped by the pane. Screens look parts up
       through their own root, so the lookup stays local by construction. */
    for (const node of pane.querySelectorAll("[id]")) {
      node.setAttribute("data-id", node.id);
      node.removeAttribute("id");
    }
    main.append(pane);

    const safeUpdate = () => {
      // Only the visible pane is repainted. Updating hidden panes would be
      // wasted layout on every poll, and they are refreshed on show anyway.
      if (pane.hidden) return;
      try { screen.update && screen.update(ctx, Store.data, Store.failed); }
      catch (e) {
        console.error(`[screen ${route}] update failed`, e);
        const note = pane.querySelector('[data-id="note"]');
        if (note) note.textContent = "this screen hit an error: " + e.message;
      }
    };
    const unsub = Store.sub(safeUpdate);
    Store.roomSubs.add(() => safeUpdate());
    panes.set(route, { el: pane, screen, ctx, unsub, safeUpdate });
  }
}

export async function go(path, { push = true, replace = false } = {}) {
  const route = normalise(path);
  if (route === currentRoute) return;
  const pane = panes.get(route);
  if (!pane) { window.location.href = path; return; }     // let the server answer

  if (currentRoute) scrollMemory[currentRoute] = window.scrollY;

  const prev = panes.get(currentRoute);
  if (prev) {
    prev.el.hidden = true;
    // unmount still runs: it is where a screen undoes global effects, such as
    // Music borrowing the backdrop for album art
    if (prev.screen.unmount) { try { prev.screen.unmount(prev.ctx); } catch (e) { console.error(e); } }
  }

  currentRoute = route;
  currentScreen = pane.screen;
  pane.el.hidden = false;
  pane.safeUpdate();                       // repaint from cache, already warm
  if (pane.screen.mount) { try { pane.screen.mount(pane.ctx); } catch (e) { console.error(e); } }

  document.title = "openhome · " + (pane.screen.title || "");
  for (const a of document.querySelectorAll(".nav a")) {
    a.classList.toggle("on", normalise(a.getAttribute("href")) === route);
  }

  const url = route;
  if (replace) history.replaceState({ route }, "", url);
  else if (push) history.pushState({ route }, "", url);

  window.scrollTo(0, scrollMemory[route] || 0);
}

export function startRouter() {
  // Intercept in-app links so a tab change never becomes a document load.
  document.addEventListener("click", (ev) => {
    const a = ev.target.closest && ev.target.closest("a[href^='/']");
    if (!a || a.target === "_blank" || ev.metaKey || ev.ctrlKey || ev.shiftKey) return;
    const route = normalise(a.getAttribute("href"));
    if (!panes.has(route)) return;               // -classic pages are real documents
    ev.preventDefault();
    go(route);
  });
  window.addEventListener("popstate", (ev) => {
    const route = (ev.state && ev.state.route) || normalise(location.pathname);
    const target = route;
    if (target === currentRoute) return;
    go(target, { push: false });
  });

  Store.loadRoom();
  buildPanes();
  Store.setNeeds();                 // warm EVERY endpoint, not just this tab's
  Store.start();
  go(location.pathname, { push: false, replace: true });
}

/* --------------------------------------------------------------- widgets -- */
export const ICON = {
  back:    'M15 5l-7 7 7 7',
  plus:    'M12 5v14M5 12h14',
  menu:    'M4 6h16M4 12h16M4 18h16',
  bulb:    'M9 18h6M10 21h4M12 3a6 6 0 0 1 4 10.5V16H8v-2.5A6 6 0 0 1 12 3z',
  thermo:  'M12 3a2 2 0 0 1 2 2v8.3a4 4 0 1 1-4 0V5a2 2 0 0 1 2-2z',
  speaker: 'M5 9v6h4l5 4V5L9 9H5zM17 9a4 4 0 0 1 0 6',
  house:   'M3 10l9-6 9 6v10H3V10z',
  clock:   'M12 7v5l3 2M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18z',
  power:   'M12 4v8M7.5 6.6a7 7 0 1 0 9 0',
  bt:      'M7 7l10 10-5 4V3l5 4L7 17',
  plug:    'M9 3v6M15 3v6M7 9h10v3a5 5 0 0 1-10 0V9zM12 17v4',
  shade:   'M3 4h18M5 4v9a7 7 0 0 0 14 0V4M12 13v7',
  lock:    'M7 11V8a5 5 0 0 1 10 0v3M5 11h14v9H5z',
  cam:     'M3 7h12v10H3zM15 11l6-3v8l-6-3',
  sensor:  'M12 12m-3 0a3 3 0 1 0 6 0a3 3 0 1 0-6 0M5 5a10 10 0 0 0 0 14M19 5a10 10 0 0 1 0 14',
  vacuum:  'M12 4a8 8 0 1 1-8 8h4a4 4 0 1 0 4-4V4z',
  garage:  'M3 10l9-6 9 6v10H3V10zM7 20v-6h10v6',
  door:    'M12 3a6 6 0 0 1 6 6v5l2 3H4l2-3V9a6 6 0 0 1 6-6zM12 20h.01',
};
export const svg = (d, cls = "") =>
  `<svg class="${cls}" viewBox="0 0 24 24"><path d="${d}"/></svg>`;

export function header(title, sub, { backTo = null, classic = null } = {}) {
  return el("div", { class: "topbar" },
    backTo
      ? el("a", { class: "gbtn lg pill", href: backTo, "aria-label": "Back", html: svg(ICON.back) })
      : el("a", { class: "gbtn lg pill", href: "/glass", "aria-label": "Room", html: svg(ICON.house) }),
    el("div", { class: "htitle" },
      el("b", { text: title }),
      el("span", { id: "hsub", text: sub || " " })),
    classic
      ? el("a", { class: "gbtn lg pill", href: classic, title: "Previous version",
                  html: svg(ICON.menu) })
      : el("span", { class: "gbtn" }),
  );
}

export function card(...kids) { return el("div", { class: "card lg" }, ...kids); }

/**
 * The global room selector.
 *
 * One control, shared state (Store.room). Every room-scoped screen renders it
 * and they all move together: choosing Bedroom on Lights and then opening
 * Devices shows Bedroom, because a per-screen selection would quietly
 * disagree with itself and there would be no way to tell which one was
 * "the" room.
 *
 * `rooms` is a function so the row can be rebuilt as the house changes.
 */
export function roomBar(getRooms, { all = true } = {}) {
  const row = el("div", { class: "roomrow roombar" });
  const paint = () => {
    const rooms = getRooms() || [];
    const want = [all ? null : undefined, ...rooms].filter((v) => v !== undefined);
    row.replaceChildren(...want.map((r) => el("button", {
      class: "chip" + ((Store.room || null) === r ? " on" : ""),
      text: r === null ? "Whole home" : r,
      onclick: () => Store.setRoom(r),
    })));
  };
  paint();
  Store.roomSubs.add(paint);
  Store.sub(paint);
  row.__paint = paint;
  return row;
}

/** Rooms that actually contain something, from whichever source is loaded. */
export function knownRooms() {
  const out = new Set();
  const home = Store.data.home;
  if (home) {
    for (const d of home.devices || []) if (d.room) out.add(d.room);
  }
  for (const l of (Store.data.lights && Store.data.lights.lights) || []) if (l.room) out.add(l.room);
  for (const t of (Store.data.climate && Store.data.climate.thermostats) || []) if (t.room) out.add(t.room);
  for (const s of (Store.data.audio && Store.data.audio.speakers) || []) if (s.room) out.add(s.room);
  return [...out].sort();
}

/** Filter any list of {room} by the global selection. */
export function inSelectedRoom(list) {
  const r = Store.room;
  return r ? (list || []).filter((x) => x.room === r) : (list || []);
}

export function cicon(path) { return el("span", { class: "cicon", html: svg(path) }); }

/* A slider that commits on RELEASE, not on every input event. A drag fires
   dozens of events; an ESPHome bulb or a Bluetooth speaker cannot keep up and
   it feels like the control is fighting you. The label tracks the drag so it
   still feels direct. */
export function slider({ value, min = 0, max = 100, disabled = false, label, onPreview, onCommit }) {
  let live = false;
  const s = el("input", {
    type: "range", min, max, class: "slider", value: String(value ?? 0),
    "aria-label": label || "slider",
  });
  if (disabled) s.disabled = true;
  s.addEventListener("input", () => { live = true; onPreview && onPreview(Number(s.value)); });
  const commit = async () => { if (!live) return; live = false; await onCommit(Number(s.value)); };
  s.addEventListener("change", commit);
  s.addEventListener("pointerup", commit);
  s.addEventListener("dragging", () => {});
  Object.defineProperty(s, "isLive", { get: () => live });
  return s;
}
