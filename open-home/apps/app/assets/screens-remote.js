/* The TV remote.
 *
 * The old page drew a directional cross with lines between the buttons. This
 * replaces it with a TRACKPAD: swipe to move, tap to select, and a comet trail
 * that follows the finger and fades behind it. The trail is the feedback - you
 * can see exactly what gesture the TV was sent, which a cross of static arrows
 * never tells you.
 *
 * Gesture rules, chosen so a careless thumb does not fire a direction:
 *   - a flick longer than SWIPE_MIN px sends up/down/left/right, by dominant axis
 *   - a touch shorter than TAP_MS that barely moved sends OK
 *   - long-press sends BACK
 *   - repeated flicks in the same direction while held keep stepping
 *
 * Transport uses the hub's /tv/api proxy. That router currently answers 401
 * even when called directly, so the screen says so instead of pretending the
 * buttons landed: a remote that silently does nothing is worse than one that
 * admits it is not connected.
 */
import { el, register, Store, toast, header, cicon, ICON, svg } from "./app.js";

const dash = "—";
const SWIPE_MIN = 34;      // px before a drag counts as a direction
const TAP_MS = 260;        // touch shorter than this, with little travel, is OK
const HOLD_MS = 520;       // press longer than this is BACK
const TRAIL_MS = 420;      // how long a trail point survives

async function tvApi(path, opts) {
  const r = await fetch("/tv/api" + path, {
    credentials: "same-origin",
    headers: { "Content-Type": "application/json", Accept: "application/json" },
    ...opts,
  });
  const text = await r.text();
  let body = null;
  try { body = JSON.parse(text); } catch {}
  return { ok: r.ok, status: r.status, body, text };
}

register("/tvremote", {
  title: "Remote",
  needs: [],
  state: { connected: null, sticks: [], stick: null, lastKey: null },

  render({ root }) {
    const S = this.state;

    /* ---- the trackpad ------------------------------------------------- */
    const canvas = el("canvas", { class: "padcanvas" });
    const hint = el("div", { class: "padhint", text: "swipe to move · tap to select · hold for back" });
    const echo = el("div", { class: "padecho", text: "" });
    const pad = el("div", { class: "trackpad lg" }, canvas, hint, echo);

    const ctx2d = canvas.getContext("2d");
    let points = [];                 // {x, y, t}
    let raf = null;

    const sizeCanvas = () => {
      const r = pad.getBoundingClientRect();
      const dpr = Math.min(window.devicePixelRatio || 1, 3);
      canvas.width = Math.max(1, Math.round(r.width * dpr));
      canvas.height = Math.max(1, Math.round(r.height * dpr));
      ctx2d.setTransform(dpr, 0, 0, dpr, 0, 0);
    };
    this._sizeCanvas = sizeCanvas;

    /* The trail is drawn as a tapering, fading polyline. Each point carries a
       timestamp; age drives both alpha and width, so the stroke thins and
       dissolves behind the finger rather than vanishing all at once. */
    const draw = () => {
      const now = performance.now();
      points = points.filter((p) => now - p.t < TRAIL_MS);
      const w = canvas.clientWidth, h = canvas.clientHeight;
      ctx2d.clearRect(0, 0, w, h);

      if (points.length > 1) {
        for (let i = 1; i < points.length; i++) {
          const a = points[i - 1], b = points[i];
          const age = (now - b.t) / TRAIL_MS;          // 0 = fresh, 1 = gone
          const life = 1 - age;
          ctx2d.beginPath();
          ctx2d.moveTo(a.x, a.y);
          ctx2d.lineTo(b.x, b.y);
          ctx2d.lineWidth = 2 + 16 * life * life;
          ctx2d.lineCap = "round";
          ctx2d.strokeStyle = `rgba(246,164,79,${0.08 + 0.5 * life})`;
          ctx2d.stroke();
        }
        // the head: a warm glow where the finger actually is
        const head = points[points.length - 1];
        const g = ctx2d.createRadialGradient(head.x, head.y, 0, head.x, head.y, 42);
        g.addColorStop(0, "rgba(255,226,180,.40)");
        g.addColorStop(1, "rgba(255,200,120,0)");
        ctx2d.fillStyle = g;
        ctx2d.beginPath();
        ctx2d.arc(head.x, head.y, 42, 0, Math.PI * 2);
        ctx2d.fill();
      }
      raf = points.length ? requestAnimationFrame(draw) : null;
    };
    const addPoint = (x, y) => {
      points.push({ x, y, t: performance.now() });
      if (points.length > 90) points.shift();
      if (!raf) raf = requestAnimationFrame(draw);
    };
    this._stopDraw = () => { if (raf) cancelAnimationFrame(raf); raf = null; points = []; };

    /* ---- gesture recognition ------------------------------------------ */
    let start = null, held = null, sentThisDrag = false;

    const flash = (label) => {
      echo.textContent = label;
      echo.classList.add("show");
      clearTimeout(this._echoT);
      this._echoT = setTimeout(() => echo.classList.remove("show"), 700);
    };

    const send = async (key) => {
      flash(key.toUpperCase());
      S.lastKey = key;
      if (navigator.vibrate) { try { navigator.vibrate(8); } catch {} }
      const r = await tvApi("/route", {
        method: "POST",
        body: JSON.stringify({ key, stick: S.stick }),
      });
      if (!r.ok) {
        // Say it once, not on every swipe - a remote that toasts on each
        // gesture becomes unusable the moment the router is down.
        if (S.connected !== false) {
          S.connected = false;
          toast(`TV router refused the key (HTTP ${r.status}) — not paired`);
          this.renderStatus({ root });
        }
      } else if (S.connected !== true) {
        S.connected = true;
        this.renderStatus({ root });
      }
    };
    this._send = send;

    const onDown = (ev) => {
      pad.setPointerCapture && pad.setPointerCapture(ev.pointerId);
      const r = pad.getBoundingClientRect();
      start = { x: ev.clientX - r.left, y: ev.clientY - r.top, t: performance.now() };
      sentThisDrag = false;
      points = [];
      addPoint(start.x, start.y);
      clearTimeout(held);
      held = setTimeout(() => { if (!sentThisDrag) { sentThisDrag = true; send("back"); } }, HOLD_MS);
    };
    const onMove = (ev) => {
      if (!start) return;
      const r = pad.getBoundingClientRect();
      const x = ev.clientX - r.left, y = ev.clientY - r.top;
      addPoint(x, y);
      if (sentThisDrag) return;
      const dx = x - start.x, dy = y - start.y;
      if (Math.hypot(dx, dy) < SWIPE_MIN) return;
      clearTimeout(held);
      sentThisDrag = true;
      const key = Math.abs(dx) > Math.abs(dy)
        ? (dx > 0 ? "right" : "left")
        : (dy > 0 ? "down" : "up");
      send(key);
      // allow continued stepping: re-anchor so another flick in the same drag
      // sends another step instead of requiring a lift
      start = { x, y, t: performance.now() };
      setTimeout(() => { sentThisDrag = false; }, 120);
    };
    const onUp = (ev) => {
      clearTimeout(held);
      if (!start) return;
      const r = pad.getBoundingClientRect();
      const x = ev.clientX - r.left, y = ev.clientY - r.top;
      const moved = Math.hypot(x - start.x, y - start.y);
      const dt = performance.now() - start.t;
      if (!sentThisDrag && moved < 12 && dt < TAP_MS) send("ok");
      start = null;
      // let the trail finish fading rather than clearing it on lift
      setTimeout(() => { if (!start) this._stopDraw(); }, TRAIL_MS + 60);
    };

    pad.addEventListener("pointerdown", onDown);
    pad.addEventListener("pointermove", onMove);
    pad.addEventListener("pointerup", onUp);
    pad.addEventListener("pointercancel", onUp);
    pad.addEventListener("contextmenu", (e) => e.preventDefault());

    /* ---- hard keys ----------------------------------------------------- */
    const key = (label, k, cls = "") =>
      el("button", { class: "rkey lg pill " + cls, text: label,
                     onclick: () => send(k), "aria-label": k });

    root.append(
      header("Remote", "", { classic: "/tv" }),
      el("div", { class: "card lg", style: { marginTop: "16px" } },
        el("div", { class: "chead" }, cicon(ICON.cam),
          el("div", { style: { minWidth: "0" } },
            el("div", { class: "cname", "data-id": "tvname", text: "No TV paired" }),
            el("div", { class: "croom", "data-id": "tvstate", text: "checking…" }))),
        el("div", { class: "sticks", "data-id": "sticks" })),
      pad,
      el("div", { class: "rkeys" },
        key("⏮", "prev"), key("▶⏸", "playpause", "wide"), key("⏭", "next")),
      el("div", { class: "rkeys" },
        key("←", "back"), key("⌂", "home"), key("☰", "menu")),
      el("div", { class: "rkeys" },
        key("−", "voldown"), key("⌽", "mute"), key("+", "volup")),
      el("div", { class: "note", "data-id": "note", text: "checking the TV router…" }),
    );
  },

  renderStatus({ root }) {
    const q = (id) => root.querySelector(`[data-id="${id}"]`);
    const S = this.state;
    if (!q("note")) return;
    if (S.connected === true) {
      q("tvstate").textContent = S.stick ? "connected · " + S.stick : "connected";
      q("note").textContent = "live · tv router reachable";
    } else if (S.connected === false) {
      q("tvstate").textContent = "router refused the request";
      q("note").textContent =
        "the TV router is answering 401 — keys are not being delivered";
    }
  },

  async mount({ root }) {
    const q = (id) => root.querySelector(`[data-id="${id}"]`);
    const S = this.state;
    // canvas has no size until the pane is visible: size it on show, not on build
    requestAnimationFrame(() => this._sizeCanvas && this._sizeCanvas());
    window.addEventListener("resize", this._sizeCanvas);

    const r = await tvApi("/sticks");
    if (r.ok && r.body && Array.isArray(r.body.sticks)) {
      S.connected = true;
      S.sticks = r.body.sticks;
      S.stick = S.sticks[0] && (S.sticks[0].id || S.sticks[0].name);
      q("tvname").textContent = S.sticks.length
        ? (S.sticks[0].name || "TV") : "No TV paired";
      q("sticks").replaceChildren(...S.sticks.map((st) =>
        el("button", {
          class: "chip" + ((st.id || st.name) === S.stick ? " on" : ""),
          text: st.name || st.id,
          onclick: () => { S.stick = st.id || st.name; this.mount({ root }); },
        })));
    } else {
      S.connected = false;
      q("tvname").textContent = "TV router unreachable";
      q("sticks").replaceChildren(
        el("div", { class: "croom",
          text: "The remote proxies a separate TV router service. It is " +
                "returning HTTP " + r.status + ", so keys would go nowhere. " +
                "The trackpad still works and shows what it would send." }));
    }
    this.renderStatus({ root });
  },

  unmount() {
    window.removeEventListener("resize", this._sizeCanvas);
    this._stopDraw && this._stopDraw();
  },
});
