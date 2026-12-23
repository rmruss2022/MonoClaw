/* The Devices screen - everything the house has that was not a light,
 * a thermostat or a speaker.
 *
 * The hub reports 22 devices across ten types (4 cameras, 4 sensors, 3 locks,
 * 3 speakers, 2 plugs, 2 shades, a doorbell, a thermostat, a garage door and a
 * vacuum). The redesigned tabs covered three of those types, so most of the
 * house had no surface at all - this is the screen that closes that gap.
 *
 * Control is the hub's generic endpoint:
 *     POST /device { id, patch }
 * where patch is the subset of the device's own state to change. Each type
 * declares its own patch below rather than the screen assuming every device
 * has an `on` field, because they do not: a lock has `locked`, a shade has
 * `position`, a vacuum has `docked`.
 */
import {
  el, register, Store, cmd, ICON, svg, header, cicon,
  roomBar, knownRooms, inSelectedRoom, slider,
} from "./app.js";

const dash = "—";
const deviceCmd = (id, patch) => cmd("/device", { id, patch });

/* What each type can do. `toggle` returns the patch for the opposite state;
   null means read-only, which is stated plainly instead of rendering a
   control that does nothing. */
const TYPES = {
  lock:      { icon: ICON.lock,    label: (d) => (d.on ? "Locked" : "Unlocked"),
               toggle: (d) => ({ locked: !d.on }) },
  plug:      { icon: ICON.plug,    label: (d) => (d.on ? "On" : "Off"),
               toggle: (d) => ({ on: !d.on }) },
  shade:     { icon: ICON.shade,   label: (d) => (d.on ? "Open" : "Closed"),
               toggle: (d) => ({ open: !d.on }) },
  garage:    { icon: ICON.garage,  label: (d) => (d.on ? "Open" : "Closed"),
               toggle: (d) => ({ open: !d.on }) },
  vacuum:    { icon: ICON.vacuum,  label: (d) => (d.on ? "Cleaning" : "Docked"),
               toggle: (d) => ({ running: !d.on }) },
  light:     { icon: ICON.bulb,    label: (d) => (d.on ? "On" : "Off"),
               toggle: (d) => ({ on: !d.on }) },
  speaker:   { icon: ICON.speaker, label: (d) => (d.on ? "Playing" : "Idle"), toggle: null },
  camera:    { icon: ICON.cam,     label: () => "Live", toggle: null },
  sensor:    { icon: ICON.sensor,  label: (d) => d.state || dash, toggle: null },
  doorbell:  { icon: ICON.door,    label: (d) => d.state || "Idle", toggle: null },
  thermostat:{ icon: ICON.thermo,  label: (d) => d.state || dash, toggle: null },
};
const ORDER = ["lock", "garage", "light", "plug", "shade", "vacuum",
               "speaker", "camera", "doorbell", "sensor", "thermostat"];

register("/house", {
  title: "Devices",
  needs: ["home"],
  state: { filter: null },

  render({ root }) {
    root.append(
      header("Devices", "", { classic: "/control-classic" }),
      roomBar(knownRooms),
      el("div", { class: "typerow", id: "types" }),
      el("div", { id: "groups" }),
      el("div", { class: "note", id: "note", text: "reading the hub…" }),
    );
  },

  update({ root }, d) {
    const q = (id) => root.querySelector(`[data-id="${id}"]`);
    const H = d.home;
    if (!H) return;
    const S = this.state;

    const all = H.devices || [];
    const scoped = inSelectedRoom(all);

    // type filter chips, counted from what is actually present
    const present = ORDER.filter((t) => scoped.some((x) => x.type === t));
    q("types").replaceChildren(
      el("button", {
        class: "chip" + (S.filter === null ? " on" : ""), text: "All · " + scoped.length,
        onclick: () => { S.filter = null; this.update({ root }, Store.data); },
      }),
      ...present.map((t) => {
        const n = scoped.filter((x) => x.type === t).length;
        return el("button", {
          class: "chip" + (S.filter === t ? " on" : ""),
          text: t + " · " + n,
          onclick: () => { S.filter = (S.filter === t ? null : t); this.update({ root }, Store.data); },
        });
      }));

    const shown = S.filter ? scoped.filter((x) => x.type === S.filter) : scoped;

    // group by room so the list reads like the house, not like a database
    const rooms = [...new Set(shown.map((x) => x.room || dash))].sort();
    q("groups").replaceChildren(...rooms.map((room) => {
      const items = shown.filter((x) => (x.room || dash) === room)
        .sort((a, b) => ORDER.indexOf(a.type) - ORDER.indexOf(b.type));
      return el("div", {},
        el("div", { class: "rowlbl", style: { textAlign: "left", marginTop: "20px" }, text: room }),
        ...items.map((x) => {
          const spec = TYPES[x.type] || { icon: ICON.sensor, label: () => x.state || dash, toggle: null };
          const controllable = !!spec.toggle;
          const btn = el("button", {
            class: "pow" + (x.on ? " on" : ""),
            disabled: controllable ? null : "",
            title: controllable ? "Toggle" : "Read-only",
            onclick: async (ev) => {
              ev.stopPropagation();
              if (!controllable) return;
              btn.classList.add("busy");
              await deviceCmd(x.id, spec.toggle(x));
              await Store.refresh(["home"]);
            },
          }, el("i", { html: svg(ICON.power) }), el("span", { text: spec.label(x) }));

          return el("div", { class: "card lg devrow" },
            el("div", { class: "chead" },
              cicon(spec.icon),
              el("div", { style: { minWidth: "0" } },
                el("div", { class: "cname", text: x.name }),
                el("div", { class: "croom",
                  text: x.type + (x.state ? " · " + x.state : "") })),
              btn));
        }));
    }));

    const n = shown.length;
    q("hsub").textContent = (Store.room || "Whole home") + " · " + n + " device" + (n === 1 ? "" : "s");
    const ctl = shown.filter((x) => TYPES[x.type] && TYPES[x.type].toggle).length;
    q("note").textContent = "live · " + ctl + " controllable, " + (n - ctl) + " read-only";
  },
});

/* ================================================================= TV ==== */
/* The TV tab proxies a separate router service (TV_ROUTER_URL). It is NOT
 * running here - /tv/api/state answers 401 - so this screen says so plainly
 * rather than rendering a remote whose buttons go nowhere. A control that
 * silently does nothing is worse than an absent one. */
register("/tvremote", {
  title: "TV",
  needs: [],

  render({ root }) {
    root.append(
      header("TV", "", { classic: "/tv" }),
      el("div", { class: "card lg", id: "tvcard", style: { marginTop: "18px" } },
        el("div", { class: "chead" }, cicon(ICON.cam),
          el("div", {},
            el("div", { class: "cname", id: "tvstate", text: "checking…" }),
            el("div", { class: "croom", id: "tvsub", text: dash }))),
        el("div", { class: "acts", id: "tvacts" })),
      el("div", { class: "note", id: "note", text: "" }),
    );
  },

  async mount({ root }) {
    const q = (id) => root.querySelector(`[data-id="${id}"]`);
    try {
      const r = await fetch("/tv/api/state", { credentials: "same-origin" });
      if (!r.ok) throw new Error("HTTP " + r.status);
      const j = await r.json();
      q("tvstate").textContent = j.power ? "On" : "Off";
      q("tvsub").textContent = [j.app, j.input].filter(Boolean).join(" · ") || dash;
      q("tvacts").replaceChildren(
        ...["power", "home", "back", "up", "down", "left", "right", "ok"].map((k) =>
          el("button", { class: "chip", text: k, onclick: async () => {
            await fetch("/tv/api/key", {
              method: "POST", credentials: "same-origin",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ key: k }),
            }).catch(() => {});
          } })));
      q("note").textContent = "live · tv router reachable";
    } catch (e) {
      q("tvstate").textContent = "TV router not reachable";
      q("tvsub").textContent = String(e.message);
      q("tvacts").replaceChildren(
        el("div", { class: "croom", style: { marginTop: "4px" },
          text: "The TV tab proxies a separate router service. It is not " +
                "answering, so no remote is shown rather than buttons that " +
                "would go nowhere." }));
      q("note").textContent = "tv router unavailable";
    }
  },
});
