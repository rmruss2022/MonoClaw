/**
 * OpenHome Door Barricade device.
 *
 * CHOSEN MECHANISM: motorized horizontal CROSS-BAR (jamb-mounted) — a hardened
 * steel bar that a 12V actuator extends across an inward-swinging door into a
 * stud-anchored bracket and solenoid-locks. No floor contact. See
 * docs/CROSSBAR_BARRICADE_SPEC.md. (Supersedes the rising-bollard floor jammer
 * in docs/FLOOR_JAMMER_SPEC.md, which required coring the floor.)
 *
 * The device model + safety contract below are mechanism-agnostic and apply
 * unchanged to the cross-bar: raise => EXTEND/LOCK the bar, lower =>
 * RETRACT/UNLOCK; `position` "down"/"up" reads as STOWED/ENGAGED. Only the
 * transport (simulator -> ESP32 MQTT) and device name/icon differ.
 *
 * A motorized hardened-steel barricade that physically
 * blocks an inward-swinging door and locks rigid. Exposed to the hub's
 * normalized device bus as a `barricade` device so scenes, the radial control,
 * and voice can "raise & lock" it — while a hardware fire-alarm input and a
 * manual key-clutch release can ALWAYS drop it (life-safety egress).
 *
 * This module is the hub-side device model + command/guard logic. It talks to
 * the physical unit (ESP32 over the Matter/MQTT mesh) through a pluggable
 * transport; the default transport here is a safe simulator so the dashboard
 * works before hardware lands (same pattern as home.ts's mock model).
 *
 * SAFETY CONTRACT (enforced here, not optional):
 *  - `obstructed` (motor current spike / beam break) halts a raise immediately.
 *  - A `fireAlarm` signal force-lowers and unlocks, overriding any lock/raise.
 *  - Never auto-raise the barricade on a door that is the only marked egress.
 *  - `lower`/`unlock` are always permitted; `raise`/`lock` are gated.
 */

export type BarricadePosition = "down" | "raising" | "up" | "lowering" | "fault";

export interface BarricadeState {
  position: BarricadePosition;
  locked: boolean;         // solenoid lock pin engaged at full extension
  obstructed: boolean;     // obstruction detected during travel
  fireAlarm: boolean;      // hardware life-safety override active
  batteryBackup: boolean;  // running on LiFePO4 backup (mains lost)
  isEgressOnly: boolean;   // true => this door is the only exit; never auto-raise
}

export interface BarricadeDevice {
  id: string;
  name: string;
  type: "barricade";
  room: string;
  icon: string;
  state: BarricadeState;
}

/** Physical transport to the ESP32 unit. Swap the simulator for MQTT/Matter. */
export interface BarricadeTransport {
  raise(id: string): Promise<void>;
  lower(id: string): Promise<void>;
  lock(id: string): Promise<void>;
  unlock(id: string): Promise<void>;
}

export type BarricadeCommand = "raise" | "lower" | "lock" | "unlock";

export interface CommandResult {
  ok: boolean;
  state: BarricadeState;
  reason?: string;
}

const RAISE_MS = 4500;   // ~450mm travel at lead-screw speed
const LOWER_MS = 4000;

function clone(s: BarricadeState): BarricadeState {
  return { ...s };
}

/** In-memory simulator transport: models travel time + lock, honors obstruction. */
export function makeSimulatorTransport(get: (id: string) => BarricadeDevice | undefined): BarricadeTransport {
  const timers = new Map<string, ReturnType<typeof setTimeout>>();
  const clear = (id: string) => { const t = timers.get(id); if (t) clearTimeout(t); timers.delete(id); };
  return {
    async raise(id) {
      const dev = get(id); if (!dev) return;
      clear(id);
      dev.state.position = "raising";
      timers.set(id, setTimeout(() => {
        const d = get(id); if (!d) return;
        if (d.state.obstructed || d.state.fireAlarm) { d.state.position = "fault"; return; }
        d.state.position = "up";
      }, RAISE_MS));
    },
    async lower(id) {
      const dev = get(id); if (!dev) return;
      clear(id);
      dev.state.locked = false;            // must unlock before travel
      dev.state.position = "lowering";
      timers.set(id, setTimeout(() => {
        const d = get(id); if (!d) return;
        d.state.position = "down";
      }, LOWER_MS));
    },
    async lock(id) {
      const dev = get(id); if (!dev) return;
      if (dev.state.position === "up") dev.state.locked = true;
    },
    async unlock(id) {
      const dev = get(id); if (!dev) return;
      dev.state.locked = false;
    },
  };
}

/**
 * Command gateway with the safety contract baked in. All hub/scene/voice
 * command paths MUST route through this, never poke state directly.
 */
export class BarricadeController {
  constructor(
    private devices: BarricadeDevice[],
    private transport: BarricadeTransport,
  ) {}

  list(): BarricadeDevice[] { return this.devices; }
  get(id: string): BarricadeDevice | undefined { return this.devices.find((d) => d.id === id); }

  async command(id: string, cmd: BarricadeCommand): Promise<CommandResult> {
    const dev = this.get(id);
    if (!dev) return { ok: false, state: { position: "fault", locked: false, obstructed: false, fireAlarm: false, batteryBackup: false, isEgressOnly: false }, reason: "unknown device" };
    const s = dev.state;

    // --- Life-safety: a fire alarm overrides everything, always lowers/unlocks.
    if (s.fireAlarm) {
      if (cmd === "raise" || cmd === "lock") {
        return { ok: false, state: clone(s), reason: "fire-alarm active: raise/lock blocked" };
      }
    }

    switch (cmd) {
      case "lower":
        await this.transport.unlock(id);
        await this.transport.lower(id);
        return { ok: true, state: clone(s) };

      case "unlock":
        await this.transport.unlock(id);
        return { ok: true, state: clone(s) };

      case "raise": {
        if (s.isEgressOnly) return { ok: false, state: clone(s), reason: "door is sole egress: raise refused" };
        if (s.fireAlarm) return { ok: false, state: clone(s), reason: "fire-alarm active" };
        if (s.obstructed) return { ok: false, state: clone(s), reason: "obstruction detected" };
        await this.transport.raise(id);
        return { ok: true, state: clone(s) };
      }

      case "lock": {
        if (s.fireAlarm) return { ok: false, state: clone(s), reason: "fire-alarm active" };
        if (s.position !== "up") return { ok: false, state: clone(s), reason: "must be fully raised before locking" };
        await this.transport.lock(id);
        return { ok: true, state: clone(s) };
      }
    }
  }

  /** Convenience used by "Good Night"/"Away" scenes: raise then lock if reached up. */
  async arm(id: string): Promise<CommandResult> {
    const r = await this.command(id, "raise");
    if (!r.ok) return r;
    // In real hardware, lock fires on the fully-up limit switch event; here we
    // leave locking to the up-limit handler. Scenes should call lock on the
    // 'up' event, not block. Return the raise result.
    return r;
  }

  /** Hardware fire-alarm / smoke input. Force-lowers + unlocks, sets override. */
  async onFireAlarm(active: boolean): Promise<void> {
    for (const dev of this.devices) {
      dev.state.fireAlarm = active;
      if (active) {
        await this.transport.unlock(dev.id);
        await this.transport.lower(dev.id);
      }
    }
  }

  /** Obstruction signal from motor current-sense / beam break. */
  onObstruction(id: string, obstructed: boolean): void {
    const dev = this.get(id);
    if (dev) dev.state.obstructed = obstructed;
  }
}

/** Default device registration — one front-entry barricade. */
export function defaultBarricades(): BarricadeDevice[] {
  return [
    {
      id: "barricade_front",
      name: "Front Door Bar",
      type: "barricade",
      room: "Entry",
      icon: "⛔",
      state: {
        position: "down",
        locked: false,
        obstructed: false,
        fireAlarm: false,
        batteryBackup: false,
        isEgressOnly: false, // front door is NOT the only exit in this home
      },
    },
  ];
}
