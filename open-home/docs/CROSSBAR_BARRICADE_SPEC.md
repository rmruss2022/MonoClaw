# OpenHome Door Barricade — Motorized Cross-Bar (jamb-mounted)

A motorized hardened-steel **horizontal cross-bar** that spans an **inward-swinging**
door at mid-height and seats into a steel bracket screwed to the stud on each
side. OpenHome drives a 12 V actuator to **extend-and-lock** the bar across the
door, or **retract-and-unlock** it — with a hardware life-safety override that
can always release it.

> **Chosen design.** Supersedes the rising-bollard floor jammer
> (`FLOOR_JAMMER_SPEC.md`), which required coring the floor. This version
> touches **no flooring** — all fasteners go into the wooden door frame and the
> studs behind it (patchable holes). It is the motorized version of the
> locksmith-favorite "Doorricade" cross-bar, the top-ranked inward-swing
> barricade pattern.

![Motorized cross-bar door barricade — steel bar across an inward-swinging door seated in two jamb brackets, with an actuator/motor housing and OpenHome control board](renders/door_crossbar_render.png)

---

## 1. Why the cross-bar wins (research summary)

For an **inward-swinging** door, the strongest DIY barricade that avoids floor
work is a horizontal bar across the middle of the door, anchored to the framing
on **both** sides:

| Pattern | Anchors to | Floor contact | Rated force (maker) | Fit for this job |
|---|---|---|---|---|
| **Cross-bar (Doorricade)** | both studs, mid-door | **none** | ~2,000 lb | ✅ **chosen** |
| Floor brace (Nightlock) | the floor | screws into floor | ~1,950 lb | ❌ drills floor |
| Floor wedge (BuddyBar) | floor + knob | wedges on floor | ~2,560 lb | ❌ needs floor |
| Under-knob bar (Master Lock) | knob + floor | leans on floor | low / one point | ❌ needs floor, weak |

The cross-bar puts the load **where the kick lands** (door center) and transfers
it into the king studs on each side, bypassing the latch, hinges, and floor
entirely. Sources: AcmeLocksmith, top-home-security, bobvila, emergencygearlab,
safetychic (Dec 2026 reviews).

---

## 2. How it works

```
LOCK    →  actuator drives the bar sideways  →  far end enters fixed bracket
        →  solenoid pin drops into bar notch  →  LOCKED (bar spans door, rigid)

UNLOCK  →  solenoid retracts  →  actuator pulls bar back into drive bracket
        →  door free to open inward
```

The bar lives permanently seated in the **drive bracket** (right jamb). To lock,
a 12 V linear actuator pushes the bar left until its far end is captured by the
**fixed bracket** on the left jamb; a solenoid pin then drops into a notch to
dead-lock it against back-drive. The door physically cannot swing inward past
the bar. Unlock reverses it. When unlocked the bar sits flush along the right
side (or lifts out entirely for a manual variant).

---

## 3. Mechanical stack (all jamb/stud-mounted — no floor)

| Part | Spec | Role |
|---|---|---|
| **Cross-bar** | 1" (25 mm) square or Ø22 mm hardened/mild **steel tube or solid bar**, length = door width + ~120 mm bracket overlap | The barricade — spans mid-door |
| **Fixed bracket** | welded/bent steel U-receiver, 3× holes | Captures the far bar end; load into the left king stud |
| **Drive bracket** | steel housing holding the actuator + bar guide | Home position; drives the bar; load into the right king stud |
| **Actuator** | 12 V **linear actuator** (~50 mm stroke, self-locking gear) *or* 12 V gear-motor + rack | Extends/retracts the bar |
| **Lock pin** | small solenoid dead-pin into a bar notch at full extension | Positive lock, independent of the motor |
| **Fasteners** | **3" (75 mm) #9–#10 wood screws**, pre-drilled, through jamb into the **stud** | The whole point: load goes into framing, not trim |

> **Fastener note (critical):** short strike-plate screws into soft jamb trim
> tear out under a kick. Use 3" screws that pass through the jamb and bite
> ≥2" into the stud behind it. Find the stud (the hinge side is always on one;
> the latch side usually has a stud within a few inches). Pre-drill to avoid
> splitting. This single detail is what makes any of this hold.

## 4. Electronics (reuses the bollard's board design)

| Part | Spec |
|---|---|
| **MCU** | ESP32 (Wi-Fi/BLE, Matter/MQTT to the OpenHome hub) |
| **Driver** | H-bridge (e.g. BTS7960 or a smaller DRV8871) with **current sense** for obstruction detection |
| **Limit** | extend/retract limit switches (or current-spike + hall sensor) |
| **Lock** | small 12 V solenoid + driver FET |
| **Power** | 12 V DC adapter; small LiFePO4 backup → **fail-SECURE or fail-SAFE** per §5 |
| **Status** | RGB LED (green=unlocked/clear, red=locked, amber=moving/fault) |

## 5. Safety contract (same as `barricade.ts` — enforced in code)

Life-safety for an **egress** door is non-negotiable:

- **Fire-alarm / smoke input → force-UNLOCK + retract.** Overrides any lock/raise
  command. On an egress door the backup must be **fail-SAFE** (loses power →
  releases) unless local code and a secondary exit justify fail-secure.
- **Obstruction** (current spike on extend) → halt immediately, no crush.
- **Never auto-lock** a door marked as the only exit (`isEgressOnly`).
- **Unlock/retract always permitted**; lock/extend are gated.
- **Manual override**: a thumb-turn or pull-knob on the bar must release it by
  hand with no power, from the inside, in one motion.

These map 1:1 onto the existing `BarricadeController` in
`services/hub/src/barricade.ts`:
`raise`→**extend/lock**, `lower`→**retract/unlock**. The position vocabulary
(`down`/`up`) reads as **stowed**/**engaged**. No controller rewrite needed; only
the transport (simulator → ESP32 MQTT) and the device `name`/`icon` change.

## 6. OpenHome integration

- Register `barricade_front` (already in `defaultBarricades()`), rename to
  "Front Door Bar", icon `⛔`/`🚪`.
- Scenes: **Good Night** / **Away** call `arm(id)` → extend, then `lock` on the
  extend-limit event. **Fire** / **Unlock** scenes and the hardware alarm call
  `command(id,'lower')` → retract + unlock.
- Radial control + voice: "lock the door bar" / "open the door bar".

## 7. Build phases

1. **Manual proof:** build the bar + two brackets, screw into studs with 3"
   screws, verify it blocks the door and the hole pattern. (This alone is a
   working Doorricade.)
2. **Motorize:** add the actuator + drive bracket + solenoid lock + limit
   switches; bench-test extend/retract/lock.
3. **Smarten:** ESP32 + firmware exposing extend/retract/lock + current-sense
   obstruction + fire-alarm input over MQTT/Matter to the OpenHome hub.
4. **Integrate:** wire into `home.ts` device list + Good Night/Away/Fire scenes;
   test the full safety contract (fire-alarm force-release, obstruction halt).

## 8. Bill of materials (rough)

- Steel bar/tube + 2 steel brackets (weld or bent): ~$25–40 (or buy a Doorricade
  ~$80 and motorize it)
- 12 V linear actuator (50 mm, self-locking): ~$20–40
- 12 V solenoid: ~$8
- ESP32 + H-bridge + current sense + limit switches + LED: ~$20
- 12 V PSU + small LiFePO4 backup: ~$25
- 3" wood screws + anchors: ~$8

**Total ~$110–150 DIY**, no floor work, fully reversible.
