/* openhome - the five screens.
 *
 * Each screen is { title, needs, render, update, mount?, unmount? }:
 *   needs   - which Store keys to poll while it is on screen
 *   render  - build the DOM once, with placeholders
 *   update  - called on every Store tick AND immediately from cache, so a tab
 *             that was visited before is populated on the first frame
 *   unmount - drop anything that would outlive the screen
 *
 * update() must be idempotent and must never rebuild nodes a user is touching:
 * rebuilding a slider mid-drag is how a control starts fighting back.
 */
import {
  $, el, register, Store, toast, cmd, lightCmd, climateCmd, audioCmd,
  ICON, svg, header, card, cicon, slider, clamp01, mmss, ago, TABS,
  roomBar, knownRooms, inSelectedRoom,
} from "./app.js";

const num = (v) => (typeof v === "number" ? v : null);
function hsv2rgb(h, s, v) {
  const c = v * s, x = c * (1 - Math.abs(((h / 60) % 2) - 1)), m = v - c;
  const seg = Math.floor(h / 60) % 6;
  const [r, g, b] = [[c,x,0],[x,c,0],[0,c,x],[0,x,c],[x,0,c],[c,0,x]][seg];
  return [Math.round((r + m) * 255), Math.round((g + m) * 255), Math.round((b + m) * 255)];
}
const dash = "—";

/* =============================================================== HOME ==== */
register("/control", {
  title: "Home",
  needs: ["home", "lights", "climate", "audio", "checkins"],

  render({ root }) {
    const hh = new Date().getHours();
    const greet = hh < 5 ? "Still up" : hh < 12 ? "Good morning"
      : hh < 18 ? "Good afternoon" : "Good evening";

    const tile = (href, name, valId, subId, icon) =>
      el("a", { class: "tile lg", href },
        el("div", { class: "ttop" }, cicon(icon), el("span", { class: "tname", text: name })),
        el("div", { class: "tval", id: valId, text: dash }),
        el("div", { class: "tsub", id: subId, text: dash }));

    root.append(
      header("openhome", "", { classic: "/control-classic" }),
      el("div", { class: "greet" },
        el("b", { text: greet }),
        el("span", { id: "greetsub", text: "reading the house…" })),
      el("div", { class: "scenes", id: "scenes" }),
      el("div", { class: "tiles" },
        tile("/lights",   "Lights",   "tlights", "tlightssub", ICON.bulb),
        tile("/climate",  "Climate",  "tclim",   "tclimsub",   ICON.thermo),
        tile("/speakers", "Speakers", "tspk",    "tspksub",    ICON.speaker),
        tile("/glass",    "Rooms",    "trooms",  "troomssub",  ICON.house)),
      el("div", { class: "card lg", id: "nowcard", style: { display: "none" } },
        el("div", { class: "nowrow" },
          el("img", { id: "nowart", alt: "", style: { display: "none" } }),
          el("div", { class: "nm" },
            el("b", { id: "nowtitle", text: dash }),
            el("span", { id: "nowsub", text: dash })),
          el("button", { class: "mini", id: "nowplay", "aria-label": "Play or pause",
                         html: '<svg viewBox="0 0 24 24"><path d="M7 4l13 8-13 8z"/></svg>' }))),
      el("div", { class: "card lg", id: "ckcard", style: { display: "none" } },
        el("div", { class: "chead" }, cicon(ICON.clock),
          el("span", { class: "cname", text: "Check-ins" }),
          el("span", { class: "cval" },
            el("b", { id: "cknext", text: dash }), el("span", { text: "next" }))),
        el("div", { id: "cklist" })),
      el("div", { class: "note", id: "note", text: "reading the hub…" }),
    );
  },

  update({ root }, d, failed) {
    const q = (id) => root.querySelector(`[data-id="${id}"]`);

    // Lights come from /lights/state. /home used to report zero while a real
    // bulb was on; that is fixed in the hub now, but this remains the authority.
    const L = (d.lights && d.lights.lights) || [];
    if (L.length) {
      const on = L.filter((x) => x.on).length;
      q("tlights").innerHTML = on + "<small>/" + L.length + "</small>";
      q("tlightssub").textContent = on
        ? [...new Set(L.filter((x) => x.on).map((x) => x.room))].join(", ")
        : "all off";
    } else if (d.lights) {
      q("tlights").textContent = dash;
      q("tlightssub").textContent = "none onboarded";
    }

    const t = d.climate && (d.climate.thermostats || [])[0];
    if (t) {
      q("tclim").innerHTML = t.currentF + "<small>°F</small>";
      q("tclimsub").textContent =
        (t.action === "heating" ? "heating to " : t.action === "cooling" ? "cooling to " : "target ")
        + t.targetF + "° · " + (t.room || "");
    } else if (d.climate) {
      q("tclim").textContent = dash;
      q("tclimsub").textContent = "no thermostat";
    }

    if (d.audio) {
      const sp = d.audio.speakers || [];
      const online = sp.filter((x) => x.online !== false).length;
      q("tspk").innerHTML = online + "<small>/" + sp.length + "</small>";
      // only the onboarded (bt_) speakers are permanent; dev_ are Spotify
      const off = sp.filter((x) => !String(x.id || "").startsWith("dev_") && x.online === false);
      q("tspksub").textContent = off.length
        ? off.map((x) => x.name).join(", ") + " offline"
        : (online ? "all online" : "none online");

      const np = d.audio.nowPlaying || {};
      if (np.title) {
        q("nowcard").style.display = "";
        q("nowtitle").textContent = np.title;
        q("nowsub").textContent = [np.artist, np.playing ? "playing" : "paused"]
          .filter(Boolean).join(" · ");
        if (np.art && q("nowart").getAttribute("src") !== np.art) {
          q("nowart").src = np.art; q("nowart").style.display = "";
        }
        q("nowplay").innerHTML = '<svg viewBox="0 0 24 24"><path d="' +
          (np.playing ? "M7 4h4v16H7zM13 4h4v16h-4z" : "M7 4l13 8-13 8z") + '"/></svg>';
        q("nowplay").onclick = async (e) => {
          e.preventDefault();
          await audioCmd("transport", { action: np.playing ? "pause" : "play" });
          setTimeout(() => Store.refresh(["audio"]), 450);
        };
      }
    }

    if (d.home) {
      const devs = d.home.devices || [];
      const rooms = d.home.rooms || [];
      const live = rooms.filter((r) => devs.some((x) => x.room === r));
      q("trooms").textContent = String(live.length || rooms.length);
      q("troomssub").textContent = devs.length + " devices";
      const s = d.home.summary || {};
      q("greetsub").textContent = devs.length + " devices across " +
        (live.length || rooms.length) + " rooms" + (s.allLocked ? " · all locked" : " · unlocked");

      const scenes = (d.home.scenes || []).slice(0, 8);
      if (q("scenes").childElementCount !== scenes.length) {
        q("scenes").replaceChildren(...scenes.map((sc) => {
          const name = typeof sc === "string" ? sc : (sc.name || sc.id);
          const id = typeof sc === "string" ? sc : sc.id;
          return el("button", { class: "chip", text: name, onclick: async () => {
            await lightCmd("scene", { scene: id });
            setTimeout(() => Store.refresh(), 600);
          } });
        }));
      }
    }

    const ck = d.checkins;
    if (ck && (ck.reports || []).length) {
      q("ckcard").style.display = "";
      const nxt = ck.nextRunAtMs;
      q("cknext").textContent = nxt
        ? (nxt - Date.now() <= 0 ? "due"
           : (nxt - Date.now() < 3600e3 ? Math.round((nxt - Date.now()) / 60e3) + "m"
              : Math.round((nxt - Date.now()) / 3600e3) + "h"))
        : dash;
      q("cklist").replaceChildren(...ck.reports.slice(0, 4).map((r) => {
        // The reason lives in r.text, not r.error - reading the wrong field
        // rendered every failure as a blank word "failed".
        const label = r.outcome === "spoke"
          ? (r.degraded ? "spoke (local)" : "spoke") + (r.room ? " · " + r.room : "")
          : r.outcome === "failed"
            ? String(r.text || "failed").replace(/^Check-in failed:\s*/, "").slice(0, 46)
            : String(r.outcome || "").replace("skipped-", "skipped: ");
        const cls = r.outcome === "spoke" ? (r.degraded ? "skip" : "ok")
          : r.outcome === "failed" ? "bad" : "skip";
        const row = el("div", { class: "ckrow" },
          el("span", { class: cls, text: label, title: r.text || "" }),
          el("span", { class: "when", text: ago(r.at) }));
        return row;
      }));
    }

    const dead = Object.keys(failed || {});
    q("hsub").textContent = new Date().toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
    q("note").textContent = dead.length
      ? "live · " + dead.join(", ") + " unavailable"
      : "live · all systems reporting";
  },
});

/* ============================================================= LIGHTS ==== */
const SWATCHES = [
  [255,147,41],[255,94,58],[233,60,110],[150,72,220],
  [56,120,235],[40,190,180],[86,200,80],[255,214,120],
];
const TEMPS = [2200, 2700, 3200, 4000, 5000, 6500];
const kelvinRGB = (k) => {
  const t = k / 100;
  const r = t <= 66 ? 255 : Math.min(255, 329.7 * Math.pow(t - 60, -0.1332));
  const g = t <= 66 ? Math.min(255, 99.47 * Math.log(t) - 161.1)
                    : Math.min(255, 288.1 * Math.pow(t - 60, -0.0755));
  const b = t >= 66 ? 255 : (t <= 19 ? 0 : Math.min(255, 138.5 * Math.log(t - 10) - 305));
  return [r, g, b].map((v) => Math.max(0, Math.round(v)));
};
const near = (a, c) => a && Math.abs(a.r - c[0]) < 26 && Math.abs(a.g - c[1]) < 26 &&
                       Math.abs(a.b - c[2]) < 26;

register("/lights", {
  title: "Lights",
  needs: ["lights"],
  state: { sel: null, room: null },

  render({ root }) {
    const S = this.state;
    const sl = slider({
      value: 50, min: 1, label: "Brightness",
      onPreview: (v) => { const b = root.querySelector('[data-id="bri"]'); if (b) b.innerHTML = v + "<small>%</small>"; },
      onCommit: async (v) => {
        const l = this.current();
        if (l) { await lightCmd("brightness", { id: l.id, brightness: v }); Store.refresh(["lights"]); }
      },
    });
    this.slider = sl;

    root.append(
      header("Lights", "", { classic: "/lights-classic" }),
      el("div", { class: "hero" },
        el("div", { class: "halo lg pill", id: "halo", onclick: async () => {
          const l = this.current();
          if (!l) return;
          await lightCmd("toggle", { id: l.id, on: !l.on });
          Store.refresh(["lights"]);
        } },
          el("div", { class: "hinner" },
            el("div", { class: "big", id: "bri", text: dash }),
            el("div", { class: "sub", id: "brilbl", text: "Brightness" }))),
        el("div", { class: "card lg", style: { marginTop: "18px" } },
          sl,
          el("div", { class: "swatches", id: "swatches" }),
          el("button", { class: "chip wheelbtn", "data-id": "wheelbtn", text: "Colour wheel",
            onclick: () => {
              const w = root.querySelector('[data-id="wheelwrap"]');
              w.hidden = !w.hidden;
              if (!w.hidden) this.drawWheel(root);
            } }),
          el("div", { class: "wheelwrap", "data-id": "wheelwrap", hidden: "" },
            el("canvas", { class: "wheel", "data-id": "wheel", width: "220", height: "220" })),
          el("div", { class: "rowlbl", id: "cwlbl", style: { display: "none" }, text: "White" }),
          el("div", { class: "swatches", id: "temps" }))),
      roomBar(knownRooms),
      el("div", { class: "roomrow", id: "rooms" }),
      el("div", { id: "list" }),
      el("div", { class: "note", id: "note", text: "reading the hub…" }),
    );
  },

  /* Full HSV wheel, as /v2/lights had. The 8 swatches cover the common cases;
     the wheel is for everything between them. Drawn once per open into a
     canvas - a CSS conic-gradient cannot be sampled for the picked colour,
     and sampling the pixel the finger is on is the whole point. */
  drawWheel(root) {
    const c = root.querySelector('[data-id="wheel"]');
    if (!c) return;
    const ctx = c.getContext("2d");
    const R = c.width / 2;
    const img = ctx.createImageData(c.width, c.height);
    for (let y = 0; y < c.height; y++) {
      for (let x = 0; x < c.width; x++) {
        const dx = x - R, dy = y - R;
        const d = Math.hypot(dx, dy);
        const i = (y * c.width + x) * 4;
        if (d > R) { img.data[i + 3] = 0; continue; }
        const hue = ((Math.atan2(dy, dx) * 180 / Math.PI) + 360) % 360;
        const sat = Math.min(1, d / R);
        const [r, g, b] = hsv2rgb(hue, sat, 1);
        img.data[i] = r; img.data[i + 1] = g; img.data[i + 2] = b;
        img.data[i + 3] = 255;
      }
    }
    ctx.putImageData(img, 0, 0);

    if (c.__wired) return;
    c.__wired = true;
    const pick = async (ev) => {
      const r = c.getBoundingClientRect();
      const x = Math.round((ev.clientX - r.left) * c.width / r.width);
      const y = Math.round((ev.clientY - r.top) * c.height / r.height);
      if (x < 0 || y < 0 || x >= c.width || y >= c.height) return;
      const d = ctx.getImageData(x, y, 1, 1).data;
      if (!d[3]) return;                       // outside the disc
      const l = this.current();
      if (!l) return;
      await lightCmd("color", { id: l.id, rgb: { r: d[0], g: d[1], b: d[2] } });
      Store.refresh(["lights"]);
    };
    let down = false;
    c.addEventListener("pointerdown", (e) => { down = true; c.setPointerCapture?.(e.pointerId); pick(e); });
    c.addEventListener("pointermove", (e) => { if (down) pick(e); });
    c.addEventListener("pointerup", () => { down = false; });
    c.addEventListener("pointercancel", () => { down = false; });
  },

  all() { return (Store.data.lights && Store.data.lights.lights) || []; },
  // Room scope comes from the GLOBAL selector, so Lights, Devices and the
  // Room view can never be looking at different rooms at the same time.
  inRoom() { return inSelectedRoom(this.all()); },
  current() {
    const S = this.state, ls = this.inRoom();
    return ls.find((l) => l.id === S.sel) || ls[0] || null;
  },

  update({ root }, d) {
    const q = (id) => root.querySelector(`[data-id="${id}"]`);
    const S = this.state;
    const all = this.all();
    if (!all.length) {
      q("note").textContent = d.lights ? "no lights onboarded" : "reading the hub…";
      q("hsub").textContent = "0 lights";
      return;
    }
    const rooms = [...new Set(all.map((x) => x.room || dash))];
    const l = this.current();
    if (!l) return;
    S.sel = l.id;

    const on = !!l.on, b = num(l.brightness) ?? 0;
    const rgb = l.rgb || { r: 255, g: 200, b: 140 };
    q("bri").innerHTML = on ? b + "<small>%</small>" : "Off";
    q("bri").classList.toggle("plain", !on);
    q("brilbl").textContent = on ? "Brightness"
      : (l.online === false ? "Offline" : "Tap to turn on");
    const halo = q("halo");
    halo.style.setProperty("--glow", `rgba(${rgb.r},${rgb.g},${rgb.b},.55)`);
    halo.style.setProperty("--glowop", on ? String(0.35 + 0.65 * (b / 100)) : "0");

    // never move a slider the user is holding
    if (!this.slider.isLive) {
      this.slider.value = String(Math.max(1, b));
      this.slider.disabled = !l.dimmable;
    }

    const sw = q("swatches");
    if (sw.childElementCount !== (l.color ? SWATCHES.length : 0)) {
      sw.replaceChildren(...(l.color ? SWATCHES : []).map((c) =>
        el("button", { class: "sw", style: { "--c": c.join(",") },
          title: "rgb(" + c.join(",") + ")",
          onclick: async () => {
            await lightCmd("color", { id: this.current().id, rgb: { r: c[0], g: c[1], b: c[2] } });
            Store.refresh(["lights"]);
          } })));
    }
    [...sw.children].forEach((btn, i) =>
      btn.classList.toggle("on", on && near(rgb, SWATCHES[i])));

    q("cwlbl").style.display = l.tunable ? "" : "none";
    const tp = q("temps");
    if (tp.childElementCount !== (l.tunable ? TEMPS.length : 0)) {
      tp.replaceChildren(...(l.tunable ? TEMPS : []).map((k) =>
        el("button", { class: "sw", style: { "--c": kelvinRGB(k).join(",") }, title: k + "K",
          onclick: async () => {
            await lightCmd("temp", { id: this.current().id, colorTempK: k });
            Store.refresh(["lights"]);
          } })));
    }

    // The selector above chooses the room; this row is the room ACTION.
    q("rooms").replaceChildren(...(Store.room ? [Store.room] : rooms).map((r) => {
      const n = all.filter((x) => (x.room || dash) === r);
      const anyOn = n.some((x) => x.on);
      return el("button", {
        class: "chip",
        text: (anyOn ? "Turn off " : "Turn on ") + r + " \u00b7 " +
              n.filter((x) => x.on).length + "/" + n.length,
        onclick: async () => {
          await lightCmd("room-power", { room: r, on: !anyOn });
          Store.refresh(["lights"]);
        },
      });
    }));

    q("list").replaceChildren(...this.inRoom().map((x) =>
      el("div", { class: "card lg" + (x.id === S.sel ? " sel" : ""),
        onclick: () => { S.sel = x.id; this.update({ root }, Store.data); } },
        el("div", { class: "chead" }, cicon(ICON.bulb),
          el("div", { style: { minWidth: "0" } },
            el("div", { class: "cname", text: x.name }),
            el("div", { class: "croom",
              text: (x.room || dash) + " · " + (x.backend || "") + (x.real ? "" : " · simulated") })),
          el("button", { class: "pow" + (x.on ? " on" : ""),
            onclick: async (ev) => {
              ev.stopPropagation();
              await lightCmd("toggle", { id: x.id, on: !x.on });
              Store.refresh(["lights"]);
            } },
            el("i", { html: svg(ICON.power) }),
            el("span", { text: x.online === false ? "offline" : (x.on ? x.brightness + "%" : "Off") }))))));

    q("hsub").textContent = all.filter((x) => x.on).length + " of " + all.length + " on";
    q("note").textContent = "live · " + l.name + " · " +
      (l.status || (l.online === false ? "offline" : "connected"));
  },
});

/* ============================================================ CLIMATE ==== */
const RING = 442.9;                                  // 270 degrees of r=94
const arcPoint = (f) => {
  // y points DOWN in SVG, so atan2 angles increase clockwise: the path starts
  // bottom-left at 135 degrees and sweeps 270 degrees clockwise.
  const a = (135 + 270 * clamp01(f)) * Math.PI / 180;
  return [116 + 94 * Math.cos(a), 116 + 94 * Math.sin(a)];
};
const MODES = [
  ["auto", "Auto"], ["heat", "Heat"], ["cool", "Cool"], ["fan_only", "Fan"], ["off", "Off"],
];

register("/climate", {
  title: "Climate",
  needs: ["climate"],
  state: { sel: null, pending: null, timer: null },

  render({ root }) {
    const step = (delta) => {
      const t = this.current();
      if (!t) return;
      const lo = num(t.minF) ?? 50, hi = num(t.maxF) ?? 90;
      const S = this.state;
      const base = S.pending !== null ? S.pending : t.targetF;
      S.pending = Math.max(lo, Math.min(hi, base + delta));
      this.update({ root }, Store.data);
      clearTimeout(S.timer);
      S.timer = setTimeout(async () => {
        const want = S.pending;
        await climateCmd("set-temp", { id: t.id, targetF: want });
        await Store.refresh(["climate"]);
        const now = this.current();
        // only drop the optimistic value once the hub agrees, else the number
        // snaps back and reads as a lost tap
        if (now && now.targetF === want) S.pending = null;
        this.update({ root }, Store.data);
      }, 420);
    };

    root.append(
      header("Climate", "", { classic: "/climate-classic" }),
      el("div", { class: "hero" },
        el("div", { class: "ring lg pill dialring", "data-id": "dial", html: `
          <svg width="232" height="232" viewBox="0 0 232 232">
            <defs>
              <linearGradient id="ga" x1="0" y1="1" x2="1" y2="0">
                <stop offset="0" stop-color="#e08b3c"/><stop offset="1" stop-color="#f6a44f"/></linearGradient>
              <linearGradient id="gc" x1="0" y1="1" x2="1" y2="0">
                <stop offset="0" stop-color="#4f86c6"/><stop offset="1" stop-color="#8dc0f2"/></linearGradient>
            </defs>
            <path d="M49.7 182.3A94 94 0 1 1 182.3 182.3" fill="none"
                  stroke="rgba(255,243,230,.14)" stroke-width="7" stroke-linecap="round"/>
            <path id="arc" d="M49.7 182.3A94 94 0 1 1 182.3 182.3" fill="none"
                  stroke="url(#ga)" stroke-width="7" stroke-linecap="round"
                  stroke-dasharray="442.9" stroke-dashoffset="442.9"/>
            <circle id="tmark" cx="0" cy="0" r="4.5" fill="#fff8ee" opacity="0"/>
          </svg>
          <div class="rinner">
            <div class="big" id="cur">--<small>°F</small></div>
            <div class="sub">Current</div>
            <div class="act idle" id="act">—</div>
          </div>` }),
        el("div", { class: "steps" },
          el("button", { class: "rnd lg pill", id: "dn", text: "−",
                         "aria-label": "Cooler", onclick: () => step(-1) }),
          el("div", { class: "tgt" },
            el("b", { id: "tgt", text: "--°" }), el("span", { text: "Target" })),
          el("button", { class: "rnd lg pill", id: "up", text: "+",
                         "aria-label": "Warmer", onclick: () => step(+1) })),
        el("div", { class: "card lg", style: { marginTop: "16px" } },
          el("div", { class: "ticks", style: { marginTop: "2px" } }),
          el("div", { class: "modes", id: "modes", style: { marginTop: "14px" } }))),
      el("div", { class: "card lg", id: "detail", style: { display: "none" } },
        el("div", { class: "chead" }, cicon(ICON.thermo),
          // el(tag, attrs, ...kids): the second argument MUST be the attribute
          // object. Passing an element there made it the attrs, so that child
          // was silently DROPPED - #dname never existed and update() threw on
          // null, which aborted go() before pushState and left the tab tap
          // looking like it did nothing.
          el("div", {}, el("div", { class: "cname", id: "dname", text: dash }),
                        el("div", { class: "croom", id: "droom", text: dash })),
          el("div", { class: "cval" },
            el("b", { id: "dstate", text: dash }), el("span", { id: "dconn", text: dash }))),
        el("div", { class: "drow" }, el("span", { text: "Mode" }), el("b", { id: "dmode", text: dash })),
        el("div", { class: "drow" }, el("span", { text: "Range" }), el("b", { id: "drange", text: dash })),
        el("div", { class: "drow" }, el("span", { text: "Source" }), el("b", { id: "dsrc", text: dash }))),
      el("div", { class: "note", id: "note", text: "reading the hub…" }),
    );
  },

  list() { return (Store.data.climate && Store.data.climate.thermostats) || []; },
  current() {
    const S = this.state, ts = this.list();
    return ts.find((t) => t.id === S.sel) || ts[0] || null;
  },

  update({ root }, d) {
    const q = (id) => root.querySelector(`[data-id="${id}"]`);
    const t = this.current();
    if (!t) {
      q("note").textContent = d.climate ? "no thermostats onboarded" : "reading the hub…";
      q("hsub").textContent = "0 devices";
      return;
    }
    const S = this.state;
    S.sel = t.id;
    const lo = num(t.minF) ?? 50, hi = num(t.maxF) ?? 90, span = Math.max(1, hi - lo);
    const cur = num(t.currentF), tgt = S.pending !== null ? S.pending : num(t.targetF);

    if (cur !== null) {
      q("cur").innerHTML = cur + "<small>°F</small>";
      q("arc").setAttribute("stroke-dashoffset", String(RING * (1 - clamp01((cur - lo) / span))));
    }
    const cool = t.mode === "cool" || t.action === "cooling";
    q("arc").setAttribute("stroke", cool ? "url(#gc)" : "url(#ga)");

    if (tgt !== null) {
      q("tgt").textContent = tgt + "°";
      const p = arcPoint((tgt - lo) / span);
      const m = q("tmark");
      m.setAttribute("cx", p[0]); m.setAttribute("cy", p[1]); m.setAttribute("opacity", "1");
      q("dn").disabled = tgt <= lo;
      q("up").disabled = tgt >= hi;
    }

    const act = String(t.action || "idle");
    q("act").textContent = t.online === false ? "offline"
      : act === "heating" ? "Heating to " + t.targetF + "°"
      : act === "cooling" ? "Cooling to " + t.targetF + "°" : "Idle";
    q("act").className = "act " + (act === "heating" ? "heating" : act === "cooling" ? "cooling" : "idle");

    q("modes").replaceChildren(...MODES.map(([id, label]) =>
      el("button", {
        class: "chip" + (t.mode === id ? " on " + (id === "heat" ? "warm" : id === "cool" ? "cold" : "") : ""),
        text: label,
        onclick: async () => { await climateCmd("set-mode", { id: t.id, mode: id }); Store.refresh(["climate"]); },
      })));

    q("detail").style.display = "";
    q("dname").textContent = t.name;
    q("droom").textContent = t.room || dash;
    q("dstate").textContent = cur !== null ? cur + "°" : dash;
    q("dconn").textContent = t.online === false ? "offline" : "online";
    q("dmode").textContent = (MODES.find(([id]) => id === t.mode) || [null, t.mode || dash])[1];
    q("drange").textContent = lo + "° – " + hi + "°";
    q("dsrc").textContent = t.real ? "hardware" : "simulated";

    const c = (d.climate && d.climate.counts) || {};
    const n = c.total ?? this.list().length;
    q("hsub").textContent = n + " thermostat" + (n === 1 ? "" : "s") +
      (c.real === 0 ? " · simulated" : "");
    q("note").textContent = "live · " + t.name + " in " + (t.room || dash);
  },

  /* Drag the ring to set the target, as /v2/climate allowed.
     Angle is measured from the ring centre and mapped onto the same 270-degree
     sweep the arc uses, starting bottom-left. Steppers remain for precision -
     a dial alone makes a single degree hard to hit. */
  mount({ root }) {
    const ring = root.querySelector('[data-id="dial"]');
    if (!ring || ring.__wired) return;
    ring.__wired = true;

    const send = (tgt) => {
      const t = this.current();
      if (!t) return;
      const S = this.state;
      S.pending = tgt;
      this.update({ root }, Store.data);
      clearTimeout(S.timer);
      S.timer = setTimeout(async () => {
        const want = S.pending;
        await climateCmd("set-temp", { id: t.id, targetF: want });
        await Store.refresh(["climate"]);
        const now = this.current();
        if (now && now.targetF === want) S.pending = null;
        this.update({ root }, Store.data);
      }, 380);
    };

    const fromEvent = (ev) => {
      const t = this.current();
      if (!t) return null;
      const r = ring.getBoundingClientRect();
      const cx = r.left + r.width / 2, cy = r.top + r.height / 2;
      const dx = ev.clientX - cx, dy = ev.clientY - cy;
      if (Math.hypot(dx, dy) < r.width * 0.22) return null;   // ignore the centre
      // screen-space angle, 0 = right, increasing clockwise
      let deg = Math.atan2(dy, dx) * 180 / Math.PI;
      if (deg < 0) deg += 360;
      // the sweep runs 135 -> 405; anything in the dead zone below the dial
      // clamps to the nearer end rather than jumping across the gap
      let f = (deg - 135) / 270;
      if (deg < 135) f = (deg + 360 - 135) / 270;
      if (f < 0 || f > 1) f = f > 1.5 ? 0 : 1;
      const lo = num(t.minF) ?? 50, hi = num(t.maxF) ?? 90;
      return Math.round(lo + f * (hi - lo));
    };

    let dragging = false;
    ring.addEventListener("pointerdown", (ev) => {
      const v = fromEvent(ev);
      if (v === null) return;
      dragging = true;
      ring.setPointerCapture && ring.setPointerCapture(ev.pointerId);
      send(v);
    });
    ring.addEventListener("pointermove", (ev) => {
      if (!dragging) return;
      const v = fromEvent(ev);
      if (v !== null) send(v);
    });
    const end = () => { dragging = false; };
    ring.addEventListener("pointerup", end);
    ring.addEventListener("pointercancel", end);
  },

  unmount() { clearTimeout(this.state.timer); this.state.pending = null; },
});

/* ============================================================== MUSIC ==== */
register("/music", {
  title: "Music",
  needs: ["audio"],
  state: { dragging: null },

  render({ root }) {
    const act = async (action) => {
      const j = await audioCmd("transport", { action });
      if (j.hint === "no_device") toast("Spotify has no active device — start playback once on a speaker.");
      setTimeout(() => Store.refresh(["audio"]), 450);
    };
    root.append(
      header("Music", "", { classic: "/music-classic" }),
      el("div", { class: "art lg", id: "art" },
        el("img", { id: "cover", alt: "", style: { display: "none" } }),
        el("div", { class: "ph", id: "ph", html:
          '<svg viewBox="0 0 24 24"><path d="M9 18V5l10-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="16" cy="16" r="3"/></svg>' })),
      el("div", { class: "meta" },
        el("b", { id: "title", text: dash }),
        el("span", { id: "artist", text: "nothing playing" }),
        el("br"),
        el("span", { class: "srcchip", id: "src", text: dash })),
      el("div", { class: "card lg", style: { marginTop: "18px" } },
        el("div", { class: "seek" },
          el("span", { id: "pos", text: "0:00" }),
          el("div", { class: "bar" }, el("i", { id: "prog", style: { width: "0%" } })),
          el("span", { id: "dur", text: "0:00" })),
        el("div", { class: "transport" },
          el("button", { class: "tp", "aria-label": "Previous", onclick: () => act("prev"),
            html: '<svg viewBox="0 0 24 24"><path d="M7 5v14H5V5h2zm12 0v14l-10-7 10-7z"/></svg>' }),
          el("button", { class: "play", id: "play", "aria-label": "Play or pause",
            onclick: () => act((Store.data.audio?.nowPlaying?.playing) ? "pause" : "play"),
            html: '<svg viewBox="0 0 24 24"><path d="M7 4l13 8-13 8z"/></svg>' }),
          el("button", { class: "tp", "aria-label": "Next", onclick: () => act("next"),
            html: '<svg viewBox="0 0 24 24"><path d="M17 5v14h2V5h-2zM5 5v14l10-7L5 5z"/></svg>' }))),
      el("div", { class: "rowlbl", text: "Play in" }),
      el("div", { class: "roomrow", id: "rooms" }),
      el("div", { id: "speakers" }),
      el("div", { class: "note", id: "note", text: "reading the hub…" }),
    );
  },

  update({ root }, d) {
    const q = (id) => root.querySelector(`[data-id="${id}"]`);
    const A = d.audio;
    if (!A) return;
    const np = A.nowPlaying || {};
    const has = !!np.title;

    q("title").textContent = has ? np.title : "Nothing playing";
    q("artist").textContent = has ? [np.artist, np.album].filter(Boolean).join(" · ") : dash;
    q("src").textContent = np.source || dash;

    const cover = q("cover");
    if (np.art) {
      if (cover.getAttribute("src") !== np.art) {
        cover.src = np.art;
        // the art becomes the backdrop: the surface a control rests on should
        // be the thing it controls
        const bg = document.querySelector(".page-bg img");
        if (bg) bg.src = np.art;
      }
      cover.style.display = ""; q("ph").style.display = "none";
    } else { cover.style.display = "none"; q("ph").style.display = ""; }

    q("play").innerHTML = '<svg viewBox="0 0 24 24"><path d="' +
      (np.playing ? "M7 4h4v16H7zM13 4h4v16h-4z" : "M7 4l13 8-13 8z") + '"/></svg>';

    const dur = np.durationMs || 0, pos = np.positionMs || 0;
    q("pos").textContent = mmss(pos);
    q("dur").textContent = mmss(dur);
    q("prog").style.width = (dur ? Math.min(100, pos / dur * 100) : 0) + "%";

    q("rooms").replaceChildren(...(A.rooms || []).map((r) =>
      el("button", { class: "chip", text: r.name + " · " + (r.speakers || []).length,
        onclick: async () => { await audioCmd("play-room", { room: r.name }); Store.refresh(["audio"]); } })));

    const sp = A.speakers || [];
    if (!this.state.dragging) {
      q("speakers").replaceChildren(...sp.map((x) => {
        const pct = el("span", { class: "pct", text: (num(x.volume) ?? dash) + "%" });
        const sl = slider({
          value: num(x.volume) ?? 0, disabled: x.online === false, label: "Volume for " + x.name,
          onPreview: (v) => { this.state.dragging = x.id; pct.textContent = v + "%"; },
          onCommit: async (v) => {
            this.state.dragging = null;
            await audioCmd("volume", { id: x.id, volume: v });
            Store.refresh(["audio"]);
          },
        });
        const sub = (x.room || dash) + " · " + (x.kind || "") +
          (x.online === false ? " · offline" : "") +
          (String(x.id || "").startsWith("dev_") ? " · via spotify" : "");
        return el("div", { class: "card lg" },
          el("div", { class: "vrow" }, cicon(ICON.speaker),
            el("div", { class: "nm" }, el("b", { text: x.name }), el("span", { text: sub })), pct),
          sl);
      }));
    }

    const online = sp.filter((x) => x.online !== false).length;
    q("hsub").textContent = online + " of " + sp.length + " speakers online";
    q("note").textContent = has
      ? "live · " + (np.playing ? "playing" : "paused") + " · " + (np.source || "")
      : "live · idle";
  },

  unmount() {
    // put the room back when leaving the music tab, or every other screen
    // inherits the album art as its backdrop
    const bg = document.querySelector(".page-bg img");
    if (bg && bg.dataset.room) bg.src = bg.dataset.room;
    this.state.dragging = null;
  },
});

/* =========================================================== SPEAKERS ==== */
register("/speakers", {
  title: "Speakers",
  needs: ["audio"],
  state: { dragging: null },

  render({ root }) {
    root.append(
      header("Speakers", "", { classic: "/speakers-classic" }),
      el("div", { class: "card lg", style: { marginTop: "18px" } },
        el("div", { class: "chead" }, cicon(ICON.speaker),
          el("div", { style: { minWidth: "0" } },
            el("div", { class: "cname", id: "np", text: "Nothing playing" }),
            el("div", { class: "croom", id: "npsub", text: dash })))),
      el("div", { class: "rowlbl", text: "Play in" }),
      el("div", { class: "roomrow", id: "rooms" }),
      el("div", { id: "list" }),
      el("div", { class: "note", id: "note", text: "reading the hub…" }),
    );
  },

  update({ root }, d) {
    const q = (id) => root.querySelector(`[data-id="${id}"]`);
    const A = d.audio;
    if (!A) return;
    const np = A.nowPlaying || {};
    q("np").textContent = np.title || "Nothing playing";
    q("npsub").textContent = np.title
      ? [np.artist, np.playing ? "playing" : "paused"].filter(Boolean).join(" · ") : dash;

    q("rooms").replaceChildren(...(A.rooms || []).map((r) =>
      el("button", { class: "chip", text: r.name + " · " + (r.speakers || []).length,
        onclick: async () => { await audioCmd("play-room", { room: r.name }); Store.refresh(["audio"]); } })));

    const sp = A.speakers || [];
    if (!this.state.dragging) {
      q("list").replaceChildren(...sp.map((x) => {
        const pct = el("span", { class: "pct", text: (num(x.volume) ?? dash) + "%" });
        const sl = slider({
          value: num(x.volume) ?? 0, disabled: x.online === false, label: "Volume for " + x.name,
          onPreview: (v) => { this.state.dragging = x.id; pct.textContent = v + "%"; },
          onCommit: async (v) => {
            this.state.dragging = null;
            await audioCmd("volume", { id: x.id, volume: v });
            Store.refresh(["audio"]);
          },
        });
        const tags = el("span", { class: "croom", text: x.room || "unassigned" },
          el("span", { class: "kind", text: x.kind || "" }),
          // dev_ ids are LIVE Spotify Connect devices: they vanish when Spotify
          // idles, which otherwise looks like speakers disappearing
          String(x.id || "").startsWith("dev_")
            ? el("span", { class: "kind", text: "via spotify",
                           title: "Appears only while Spotify is active" }) : null,
          x.online === false ? el("span", { class: "kind offline", text: "offline" }) : null,
          x.muted ? el("span", { class: "kind", text: "muted" }) : null);

        const acts = el("div", { class: "acts" },
          x.online === false
            ? el("button", { class: "chip", text: "Reconnect", onclick: async (ev) => {
                ev.target.textContent = "Reconnecting…";
                await audioCmd("reconnect-speaker", { id: x.id });
                setTimeout(() => Store.refresh(["audio"]), 1500);
              } }) : null,
          x.room ? el("button", { class: "chip", text: "Play here", onclick: async () => {
              await audioCmd("play-room", { room: x.room }); Store.refresh(["audio"]);
            } }) : null);

        return el("div", { class: "card lg" },
          el("div", { class: "vrow" },
            cicon(x.kind === "bluetooth" ? ICON.bt : ICON.speaker),
            el("div", { class: "nm" }, el("b", { text: x.name }), tags), pct),
          sl,
          acts.childElementCount ? acts : null);
      }));
    }

    const online = sp.filter((x) => x.online !== false).length;
    const ephemeral = sp.filter((x) => String(x.id || "").startsWith("dev_")).length;
    q("hsub").textContent = online + " of " + sp.length + " online";
    q("note").textContent = "live · " + sp.length + " speakers · " +
      (A.rooms || []).length + " rooms" +
      (ephemeral ? " · " + ephemeral + " via Spotify (only while it is playing)" : "");
  },

  unmount() { this.state.dragging = null; },
});

/* =============================================================== ROOM ==== */
const CONTROLLABLE = ["light", "plug", "shade", "speaker", "vacuum", "garage", "lock"];
const GLYPH = {
  light: ICON.bulb, plug: ICON.plug, shade: ICON.shade, speaker: ICON.speaker,
  vacuum: ICON.vacuum, garage: ICON.garage, lock: ICON.lock, camera: ICON.cam,
  sensor: ICON.sensor, doorbell: ICON.door, thermostat: ICON.thermo,
};
const PIN_SPOTS = [[22,74],[82,60],[41,88],[64,80]];
const ARC = 170;
const arcPt = (t) => {
  const p0 = [6,32], p1 = [80,2], p2 = [154,32], u = 1 - t;
  return [u*u*p0[0] + 2*u*t*p1[0] + t*t*p2[0], u*u*p0[1] + 2*u*t*p1[1] + t*t*p2[1]];
};
const RING2 = 113.1;

register("/glass", {
  title: "Room",
  needs: ["home", "lights", "climate", "audio"],
  state: { room: null },

  render({ root }) {
    root.append(
      el("div", { class: "hero roomhero" },
        el("div", { class: "topbar" },
          el("a", { class: "gbtn lg pill", href: "/control", "aria-label": "Home", html: svg(ICON.back) }),
          el("a", { class: "gbtn lg pill", href: "/control-classic", "aria-label": "Add", html: svg(ICON.plus) })),
        el("div", { class: "title" },
          el("div", { class: "rname", id: "rname", text: " " }),
          el("div", { class: "rsub", id: "rsub", text: "loading" })),
        el("div", { class: "gauges", html: `
          <div class="gauge"><div class="ring lg pill">
            <svg width="62" height="62" viewBox="0 0 62 62">
              <defs><linearGradient id="ga2" x1="0" y1="1" x2="1" y2="0">
                <stop offset="0" stop-color="#e08b3c"/><stop offset="1" stop-color="#f6a44f"/></linearGradient></defs>
              <path d="M14.2 47.8A24 24 0 1 1 47.8 47.8" fill="none" stroke="rgba(255,243,230,.16)"
                    stroke-width="3.5" stroke-linecap="round"/>
              <path id="g1" d="M14.2 47.8A24 24 0 1 1 47.8 47.8" fill="none" stroke="rgba(255,248,238,.82)"
                    stroke-width="3.5" stroke-linecap="round" stroke-dasharray="113.1" stroke-dashoffset="113.1"/>
            </svg><div class="gv" id="g1v">—</div></div>
            <div class="gl">Indoor Temp</div></div>
          <div class="gauge"><div class="ring lg pill">
            <svg width="62" height="62" viewBox="0 0 62 62">
              <path d="M14.2 47.8A24 24 0 1 1 47.8 47.8" fill="none" stroke="rgba(255,243,230,.16)"
                    stroke-width="3.5" stroke-linecap="round"/>
              <path id="g2" d="M14.2 47.8A24 24 0 1 1 47.8 47.8" fill="none" stroke="url(#ga2)"
                    stroke-width="3.5" stroke-linecap="round" stroke-dasharray="113.1" stroke-dashoffset="113.1"/>
            </svg><div class="gv" id="g2v">—</div></div>
            <div class="gl" id="g2l">Devices Active</div></div>` }),
        el("div", { id: "pins" })),
      el("div", { class: "roomrow", id: "rooms" }),
      el("div", { class: "card lg" },
        el("div", { class: "chead" }, cicon(ICON.thermo),
          el("span", { class: "ctitle", id: "climname", text: "Thermostat" }),
          el("a", { class: "pow", href: "/climate" },
            el("i", { html: svg(ICON.power) }), el("span", { id: "climpow", text: "Off" }))),
        el("div", { class: "step" },
          el("a", { class: "rnd", href: "/climate", text: "−", "aria-label": "Climate" }),
          el("div", { class: "mid" },
            el("div", { class: "big", id: "temp", html: "--<small>°F</small>" }),
            el("div", { class: "lbl", text: "Temperature" })),
          el("a", { class: "rnd", href: "/climate", text: "+", "aria-label": "Climate" }))),
      el("div", { class: "grid2" },
        el("a", { class: "card lg", href: "/lights" },
          el("div", { class: "chead" }, cicon(ICON.bulb),
            el("span", { class: "pow", id: "litpow" },
              el("i", { html: svg(ICON.power) }), el("span", { text: "Off" }))),
          el("div", { class: "big", id: "litn", style: { fontSize: "38px", marginTop: "12px" }, text: dash }),
          el("div", { class: "lbl", id: "litlbl", text: "Devices On" }),
          el("div", { class: "arc", html: `
            <svg viewBox="0 0 160 40" preserveAspectRatio="none">
              <path d="M6 32 Q80 2 154 32" fill="none" stroke="rgba(255,243,230,.14)"
                    stroke-width="2.5" stroke-linecap="round"/>
              <path id="litarc" d="M6 32 Q80 2 154 32" fill="none" stroke="url(#ga2)"
                    stroke-width="2.5" stroke-linecap="round" stroke-dasharray="170" stroke-dashoffset="170"/>
            </svg>
            <svg viewBox="0 0 160 40" preserveAspectRatio="none" style="position:absolute;inset:0">
              <g id="litmark"><polygon class="mark" points="-5,-9 5,-9 0,-1"/></g></svg>` })),
        el("a", { class: "card lg", href: "/music" },
          el("div", { class: "chead" }, cicon(ICON.speaker),
            el("span", { class: "ctitle", id: "spkname", style: { fontSize: "12.5px" }, text: "Speaker" })),
          el("div", { style: { display: "flex", alignItems: "flex-start", gap: "8px", marginTop: "10px" } },
            el("div", { style: { flex: "1", minWidth: "0" } },
              el("div", { class: "big", id: "spk", style: { fontSize: "36px" }, text: dash }),
              el("div", { class: "lbl", id: "spkl", text: "Playback" })),
            el("div", { class: "dial" })))),
      el("div", { class: "note", id: "note", text: "reading the hub…" }),
    );
  },

  update({ root }, d) {
    const q = (id) => root.querySelector(`[data-id="${id}"]`);
    const H = d.home;
    if (!H) return;
    const S = this.state;

    const all = (H.devices || []).slice();
    const rooms = (H.rooms || []).map((r) => (typeof r === "string" ? r : r.name));
    const count = (r) => all.filter((x) => x.room === r).length;
    const live = rooms.filter((r) => count(r) > 0);
    const list = live.length ? live : rooms;
    // Follow the global room if one is chosen; otherwise open on the richest
    // room rather than alphabetically first (Entry has a lock and nothing else).
    if (Store.room && list.indexOf(Store.room) >= 0) S.room = Store.room;
    else if (!S.room || list.indexOf(S.room) < 0) {
      S.room = list.slice().sort((a, b) => count(b) - count(a))[0] || null;
    }

    const devs = all.filter((x) => !S.room || x.room === S.room);
    const act = devs.filter((x) => CONTROLLABLE.indexOf(x.type) >= 0);
    const on = act.filter((x) => x.on).length;
    const lights = act.filter((x) => x.type === "light");
    const locks = devs.filter((x) => x.type === "lock");
    const spks = devs.filter((x) => x.type === "speaker");

    q("rname").textContent = S.room || "Home";
    q("rsub").textContent = on + "/" + devs.length + " Active Devices";

    q("litlbl").textContent = lights.length ? "Lights On" : "Devices On";
    q("litn").textContent = act.length ? String(on) : dash;
    q("litpow").classList.toggle("on", on > 0);
    q("litpow").lastElementChild.textContent = act.length ? (on ? "On" : "Off") : "None";
    const lf = act.length ? on / act.length : 0;
    q("litarc").setAttribute("stroke-dashoffset", String(ARC * (1 - clamp01(lf))));
    const pt = arcPt(clamp01(lf));
    q("litmark").setAttribute("transform", "translate(" + pt[0] + "," + pt[1] + ")");
    q("g2v").textContent = act.length ? on + "/" + act.length : dash;
    q("g2l").textContent = act.length ? "Devices Active" : "No Controls";
    q("g2").setAttribute("stroke-dashoffset", String(RING2 * (1 - clamp01(lf))));

    const sp = spks[0];
    q("spkname").textContent = sp ? sp.name : "Speaker";
    q("spk").textContent = sp ? (sp.on ? "On" : "Idle") : dash;
    q("spkl").textContent = sp ? (sp.state || "idle") : "No speaker";

    const th = devs.find((x) => x.type === "thermostat") ||
               all.find((x) => x.id === "thermostat_main");
    const t = th && th.raw ? num(th.raw.temp) : null;
    if (t !== null) {
      q("climname").textContent = th.room === S.room ? th.name : th.name + " · " + th.room;
      q("temp").innerHTML = t + "<small>°F</small>";
      q("g1v").textContent = t + "°";
      q("g1").setAttribute("stroke-dashoffset", String(RING2 * (1 - clamp01((t - 50) / 40))));
      q("climpow").textContent = num(th.raw.target) !== null ? th.raw.target + "°" : (th.raw.mode || "Off");
    }

    q("pins").replaceChildren(...act.slice(0, 4).map((x, i) =>
      el("button", { class: "pin lg pill" + (x.on ? " lit" : ""),
        style: { left: PIN_SPOTS[i][0] + "%", top: PIN_SPOTS[i][1] + "%" },
        title: x.name + " — " + x.state, html: svg(GLYPH[x.type] || ICON.sensor) })));

    q("rooms").replaceChildren(...list.map((r) =>
      el("button", { class: "chip" + (r === S.room ? " on" : ""), text: r,
        onclick: () => { S.room = r; Store.setRoom(r); } })));

    const lk = locks.length ? (locks.every((l) => l.on) ? "locked" : "unlocked") : null;
    // This screen draws its own header, so there is no #hsub here - the shared
    // one belongs to header(). Writing to it threw and killed navigation.
    q("note").textContent = "live · " + devs.length + " devices in " +
      (S.room || "home") + (lk ? " · " + lk : "");
  },
});
