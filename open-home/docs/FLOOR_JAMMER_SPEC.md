# OpenHome Floor Jammer — Rising-Bollard Barricade

A motorized, floor-recessed hardened-steel **rising bollard** that blocks an
inward-swinging door and locks rigid, raised and locked from OpenHome (scene,
radial control, or voice) — with a hardware life-safety override that can always
drop it.

> **Design #1 of 3** (rising bollard). The others considered: swing-up barricade
> arm (shallowest install) and rising wedge-under-door (lowest profile). The
> bollard is the strongest / most "vault" option and is detailed here.

![Rising-bollard floor jammer — cutaway showing steel post, lead-screw, gear motor, solenoid lock pin, control board inside a recessed floor housing](../../ora-health/door_jammer_render.png)

---

## 1. How it works

When down, a steel post sits inside a recessed floor housing, its lid flush with
the floor (you walk over it). On **raise**, a gear motor drives an ACME
lead-screw that pushes the post up ~450 mm into the door's inward swing path; at
full extension a solenoid pin locks it rigid. The door physically cannot open.
**Lower** unlocks and retracts it flush.

```
RAISE  →  motor drives lead-screw  →  post extends ~450mm  →  up-limit hit
       →  solenoid lock pin shoots into post cross-hole  →  LOCKED (rigid)

LOWER  →  solenoid unlocks  →  motor reverses  →  post retracts flush  →  DOWN
```

## 2. Mechanical stack (floor cavity ~160 mm deep)

| Part | Spec | Role |
|---|---|---|
| **Post** | Ø50–60 mm hardened steel cylinder, ~450 mm travel, capped | The barricade — blocks the door edge / handle zone |
| **Drive** | 12 V DC gear motor → **ACME lead-screw** (self-locking thread) | Raises/lowers; self-locking means the door can't back-drive it down |
| **Guide** | linear ball-spline sleeve | Anti-rotation, takes the side load when the door pushes |
| **Lock pin** | solenoid dead-bolt into a post cross-hole at full extension | Positive mechanical lock independent of the motor |
| **Housing** | welded steel floor box, hinged **flush lid** | Recessed; lid is pushed open by the rising post, closes flat when down |
| **Strike** *(optional)* | shallow frame/ceiling catch the post top seats into | Maximum rigidity against a battering force |

## 3. Electronics

- **Controller:** ESP32 (WiFi; joins the OpenHome Matter/MQTT mesh).
- **Motor driver:** BTS7960 H-bridge with **current sense** → obstruction cutoff
  (stops instead of crushing a foot/pet).
- **Limit switches:** fully-down + fully-up (travel bounds + lock trigger).
- **Lock driver:** MOSFET for the solenoid pin.
- **Power:** 12 V mains PSU + **LiFePO4 backup** → holds the lock through a power
  cut (**fail-secure**).
- **Overrides:** physical **key-clutch release** (manual drop) + a **fire-alarm
  input** that force-lowers and unlocks (**fail-safe to egress**).

## 4. Safety contract (non-negotiable)

A powered device that blocks a door is a fire-egress and entrapment hazard. The
controller enforces, in hardware and in `barricade.ts`:

1. **Obstruction cutoff** — current spike / beam break halts a raise instantly.
2. **Fire-alarm override** — a smoke/fire signal **force-lowers + unlocks** and
   blocks any raise/lock until cleared.
3. **Never sole-egress** — a barricade flagged `isEgressOnly` refuses to raise.
4. **Manual release** — a physical key-clutch always drops the post, power or no.
5. **`lower`/`unlock` always allowed**; only `raise`/`lock` are gated.

> Not legal/code advice. A real install must meet local fire-egress and building
> code; this is a design + prototype spec.

## 5. OpenHome integration

New normalized device type **`barricade`** on the hub bus
(`services/hub/src/barricade.ts`):

```ts
{
  id: "barricade_front", type: "barricade", room: "Entry", icon: "⛔",
  state: {
    position: "down" | "raising" | "up" | "lowering" | "fault",
    locked: boolean, obstructed: boolean, fireAlarm: boolean,
    batteryBackup: boolean, isEgressOnly: boolean,
  }
}
```

**Commands** (all routed through `BarricadeController`, which enforces §4):
`raise` · `lower` · `lock` · `unlock`.

**Scene hooks:**
- **Good Night / Away** → `arm("barricade_front")` (raise; lock on up-limit).
- Any scene / the radial **Lock** action can arm it alongside the door locks.
- A **fire-alarm event** calls `onFireAlarm(true)` → every barricade drops.

The default transport is a **simulator** (models travel time + lock, honors
obstruction) so the dashboard works before hardware; swap it for an MQTT/Matter
transport to drive the real ESP32 unit — same `BarricadeTransport` interface.

## 6. Build phases

1. **Sim** — `barricade.ts` on the hub, device shows on the dashboard, scenes
   raise/lower it (done).
2. **Bench rig** — ESP32 + motor + lead-screw + limit switches + solenoid on a
   breadboard; prove raise/lock/lower + obstruction cutoff + fire-alarm drop.
3. **Housing** — welded steel floor box, hinged lid, real post + guide.
4. **Install** — recessed in floor inside the door swing, OTA firmware, OpenHome
   onboarding over the mesh.
