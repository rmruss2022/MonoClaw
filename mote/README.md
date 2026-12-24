# Mote

**Concealed micro-drones you wear. Armed by Arc, flown by OpenHome.**

Mote is a body-carried nano-drone system: a hard, concealable case that rides a backpack
strap, thigh panel or back strap, keeps a nano quadcopter charged on a wireless pad, and
pops it into the air on a gesture from the Arc wrist strip. Flight intent is resolved by
the OpenHome cloud agent, not by a stick jockey.

Status: **prototype / design**. Nothing is bought yet.

---

## 1. System shape

Three subsystems, deliberately decoupled so each can be tested alone.

| Subsystem | What it is | First milestone |
|---|---|---|
| **Air** | the nano quad itself | hover + land on command from a script |
| **Nest** | concealable case, Qi charger, carry mounts | drone charges in-case, lid opens, drone leaves |
| **Nerve** | Arc gesture → OpenHome agent → flight intent | one gesture produces one verified LAUNCH |

---

## 2. Air — platform choice

Three candidate tracks. Recommendation: run **A** and **C** in parallel, skip B unless we
want outdoor range early.

### Track A — Crazyflie 2.1+ (autonomy first) — *recommended primary*

Verified specs (bitcraze.io, 2026-12-24):

- **29 g** takeoff weight, **92 × 92 × 29 mm**, fully open source (firmware + `cflib`), built
  for swarms.
- **Flight time 7 min. Charge time 40 min. Max recommended payload 15 g.**
- Has a first-party **Qi 1.2 wireless charging deck** — $38, **5.0 g**, 30 × 30 × 5 mm, up to
  1 A at 5 V, **mounts underneath the Crazyflie**.
- Positioning via Flow deck v2 (optical flow + ToF) for indoor hold; Multi-ranger for
  obstacle sensing.
- Weak points: 7 min flight, fragile in wind, indoor-biased, $240 to crash.

#### Two hard numbers that change the design

**1. The charge ratio is 5.7 : 1, not 1 : 1.**
Black Hornet gets away with carrying two aircraft because its charge time roughly equals its
flight time — one flies while one charges, forever. Crazyflie charges for **40 minutes** to
buy **7 minutes** of air. Copying the two-aircraft trick gives 14 minutes of flight per
40-minute cycle; matching Black Hornet's continuous coverage would take ~6 aircraft and
$1,440.

→ **Swap batteries, not aircraft.** The 250 mAh LiPo is $6.50 and takes seconds to change.
The Nest should carry a **magazine of 4-6 cells plus a multi-charger**, not one drone on one
pad. Roughly 30-40 minutes of usable air for about $40 of batteries instead of $1,200 of
spare airframes.

**2. The Qi deck and the magnetic cradle want the same real estate.**
The Qi deck mounts *under* the aircraft and eats **5 g of the 15 g payload budget (33%)** —
before the Flow deck or Multi-ranger get a look in. The cradle design also puts pogo-pin
contacts on the belly. They are mutually exclusive as drawn.

→ Pick one: **Qi** (contactless, forgiving alignment, costs 5 g and the whole underside) or
**pogo pins** (near-zero weight, but needs custom belly contacts and precise seating). For a
battery-magazine Nest, neither is strictly required — you charge *cells*, not the aircraft.

### Track B — BetaFPV Air65 II brushless whoop (range/ruggedness)

- ~$105, 65 mm brushless, ELRS link, Betaflight. Tough, cheap props, flies outdoors.
- No autonomy stack out of the box; needs a companion computer or manual piloting.
- Keep as a fallback if Crazyflie's wind performance kills the outdoor use case.

### Track C — ESP-Drone (crash-test article)

- Espressif's open-source ESP32-S3 nano drone, protocol-compatible with the Crazyflie
  family. ~$30 of parts.
- Purpose: destroy *this* one while we iterate on lid mechanics, launch-off-the-pad
  behavior and dock alignment. Do not risk the $240 bird on mechanical experiments.

---

## 3. Nest — the concealable case

### Charging

Qi 5 W coil bonded into the case floor, drone sits on it, fed from a 10,000 mAh power
bank in the same shell. Contactless means the drone can be *thrown* back in roughly and
still charge.

### Carry experiments (build all three, one common interface)

Design one case with a **single dovetail/clip plate** on the back, then three cheap
adapters so the case itself never changes:

1. **Backpack strap / carabiner pouch** — MOLLE pouch or carabiner loop, rides the sternum
   strap. Fastest draw, most visible.
2. **Thigh strap** — leg panel with two elastic straps. Best concealment under a jacket,
   slowest draw, worst for lid clearance (leg movement).
3. **Back strap** — horizontal on the pack's back panel. Best concealment, needs the
   drone to clear the pack on launch — likely requires the lid to hinge *up and away*.

Ranking guess before testing: strap-mount wins on draw speed, thigh wins on concealment,
back wins on nothing except being invisible. Test, don't guess.

### Deployment mechanics

- **v0 (manual):** flip lid by hand, drone spins up on the pad. Proves flight-from-pad.
- **v1 (powered):** magnet-retained lid + micro servo latch, ESP32 in the case, BLE.
  Gesture → latch releases → spring lifts lid → drone arms.
- **v2 (return):** the hard half. Landing back on a 90 mm pad needs a beacon — IR LED ring
  or AprilTag on the inner lid plus a camera deck. Treat return-to-case as its own project
  phase, not a v1 promise.

### Opening mechanisms — four candidates

The constraint everyone forgets: the opening has to clear a **92 mm diagonal** aircraft, and
the drone has to climb out of a recess without the walls recirculating its own prop wash. A
nano quad in ground effect inside a box is an unstable quad.

| # | Mechanism | How it opens | Verdict |
|---|---|---|---|
| 1 | **Twin-petal spring lid** | top splits down the middle, both halves flip outward on torsion hinges, leaving the whole top clear | **recommended.** Simplest, fully clears the aperture, one latch, fails open-able by hand |
| 2 | **Iris aperture** | camera-style aluminium blades retract into a ring gear | looks incredible, **wrong engineering.** The clear bore must exceed 92 mm, so the ring, gear and blade stack make the case nearly twice as wide; blades jam on grit and add rotating mass for zero functional gain |
| 3 | **Ejecting ramp tray** | tray slides out on rails and tilts up ~20°, presenting the drone outside the shell | **best for launch stability.** The quad leaves from an open ramp, not a well — no recirculation. Costs depth and a second actuator |
| 4 | **Open cradle, no case** | drone rides exposed on a magnetic pogo-pin plate | **fastest by far.** No opening to actuate at all. Trades weather sealing and prop protection for zero deploy latency |

### The cradle (option 4) — worth taking seriously

If the goal is "deployable in under a second", a lid is the enemy. The cradle is a plate on
the strap with:

- **four countersunk neodymium pads** under the motor arms — retention without a latch,
- **two spring pogo pins** onto belly contacts — charging without alignment or a coil,
- **a thumb-slide lock bar** — mechanical safety for running, bikes and subway crowds,
- **a rubber weather lip** — token protection, not a seal.

Costs: the aircraft is exposed to rain, grit and door frames, and it broadcasts exactly what
it is to everyone who looks at you. Honest summary: the cradle is the right answer for speed
and the wrong answer for concealment — which is the whole tension in this project. Build the
cradle and the petal case on the same dovetail plate and swap by context.

**Magnet caution:** keep neodymium pads away from the IMU and magnetometer. Mount them under
the motor arms, not under the centre board, and expect to recalibrate the compass.

---

## 4. Nerve — Arc → OpenHome → flight

Arc already names this in its own description ("arm the AI drones"), so the contract
should be defined from the Arc side:

```
Arc strip (sEMG taps)
   → BLE → phone/hub
      → OpenHome cloud agent (intent resolution, policy, logging)
         → Nest ESP32 (lid, power)  +  Air link (Crazyradio / ELRS)
```

Intent vocabulary (keep it tiny and unambiguous):

`ARM` · `LAUNCH` · `FOLLOW` · `ORBIT` · `LIGHT` · `RETURN` · `KILL`

### Safety rules — non-negotiable

- **Two-gesture arm.** No single tap ever spins a rotor.
- **Dead-man:** link loss > 2 s → auto-land, not hover.
- **Geofence:** hard ceiling and radius enforced on the drone, not in the cloud.
- **KILL is local:** a dedicated gesture *and* a physical control on the case. Never
  dependent on the cloud agent being reachable.
- Cloud agent proposes; the onboard firmware disposes. The network is never in the
  critical loop for stopping.

---

## 5. Legal reality check (Brooklyn)

Two separate rulebooks. Weight only answers one of them.

### Federal (FAA)

- **Under 250 g = no registration.** That is the only thing the 250 g line buys.
  A 27 g Crazyflie is unregistered, full stop.
- Still required for recreational flight under 49 USC 44809: **TRUST certificate**
  (free, online, carry proof), **visual line of sight at all times**, and **airspace
  authorization** in controlled airspace. Most of NYC sits under Class B shelves for
  JFK/LGA/EWR, so uncontrolled-airspace assumptions do not hold here.
- The moment the flight is not purely recreational, Part 107 applies instead.

### City (NYC)

- **NYC Admin Code § 10-126(c)** makes it unlawful to **take off or land** an aircraft
  anywhere in the city except at places designated by DOT or the Port Authority, outside
  an emergency. NYPD treats unmanned aircraft as aircraft here. § 10-126(i) classifies a
  violation as a **misdemeanor**. There is no weight threshold in this section — 27 g and
  27 kg are treated the same.
- The rule names the **ground**, not the air. Presence in the airspace is not what
  § 10-126(c) prohibits; putting the aircraft up from, or down onto, an undesignated spot
  is. That is exactly the action a wearable launcher performs.
- **There is a legal path:** 38 RCNY Chapter 24 (effective 21 Jul 2023) created a public
  permit. § 24-02(a) requires that permit to take off or land in the city, with carve-outs
  in § 24-02(b) including Parks model-aircraft fields designated under Admin Code
  § 18-146(c), government operations, and emergencies.
- The permit is heavy: apply ≥30 days ahead, **$150** non-refundable fee, documentation of
  **Part 107** authorization for every proposed operator (recreational TRUST alone does not
  satisfy it), and **$2 M per occurrence / $4 M aggregate** liability insurance naming the
  City as additional insured. Camera/audio capture adds community-board and on-site notice
  duties 48 h ahead.
- Penalties, § 24-07: **$250 / $500 / $1,000** civil for first, second, third violation in a
  year — *and* § 24-07(b) preserves the § 10-126 misdemeanor charge on top.

### What this means for Mote

1. **Indoors is the clean path.** Private property, inside, is where this gets built and
   demoed without touching either rulebook in a meaningful way.
2. **Parks model-aircraft fields** are the legal outdoor option without a Chapter 24 permit;
   confirm the current field list with NYC Parks directly (their site blocks scripted
   fetches, so this has not been verified from source here).
3. **Out of city** — anywhere in uncontrolled airspace with VLOS — is the realistic place
   to test the carry-and-launch loop.
4. The "walk down Troutman and launch off your strap" version is the one that is actually
   illegal, and it is illegal because of the takeoff and landing, not the aircraft's mass.
   Build the system; choose the ground deliberately.

*Sources: 49 USC 44809 / FAA recreational flyer rules; NYC Admin Code § 10-126; 38 RCNY
Ch. 24. Checked 2026-12-23. Not legal advice.*

---

## 6. BOM — Track A starter (prices checked 2026-12-23)

| Part | Why | Qty | Price |
|---|---|---|---|
| Crazyflie 2.1+ | the aircraft | 1 | $240 |
| Qi 1.2 wireless charging deck | contactless dock in the case | 1 | $38 |
| Flow deck v2 | optical-flow position hold | 1 | $55 *(OOS)* |
| Multi-ranger deck | obstacle sensing | 1 | $95 |
| Crazyradio 2.0 | ground link | 1 | $43 *(OOS)* |
| 250 mAh LiPo + USB charger | spares | 2–3 | $10.50 ea |
| Qi 5 W transmitter pad + 10,000 mAh bank | case power | 1 | ~$35 |
| ESP32-S3 + micro servo + magnets | powered lid | 1 | ~$20 |
| Case shell (Pelican 1030 or printed TPU/PETG) | the Nest | 1 | ~$25–40 |
| ESP-Drone parts | crash-test article | 1 | ~$30 |

**Starter total: ~$600** with the autonomy decks, **~$340** if we start with just the
aircraft + Qi deck + radio and add sensing later.

Cheap-path alternative: Air65 II ($105) + ELRS RX ($9) + printed case ≈ **$160**, no autonomy.

---

## 7. Phases

1. **P0 — Flight from a pad.** Crazyflie hovers and lands on command from `cflib`. No case.
2. **P1 — Nest static.** Case charges the drone via Qi; drone launches from inside with the
   lid held open by hand. Measure: does prop wash off a flat pad destabilize launch?
3. **P2 — Carry.** Three mounts built, worn, timed. Draw-to-hover stopwatch, plus honest
   notes on how stupid each one looks.
4. **P3 — Powered lid.** Servo latch + ESP32 + BLE trigger.
5. **P4 — Nerve.** Arc gesture → OpenHome intent → LAUNCH, with the full safety interlock.
6. **P5 — Return.** Beacon-guided landing back onto the pad. Separate, hard, later.

---

## 8. Open questions

- Prop wash in a shallow case: does the drone need to clear the lip before full throttle,
  or does a vented floor fix it?
- ~~Does the Qi deck's weight penalty hurt flight time enough to prefer contact pads?~~
  **Answered 2026-12-24:** 5.0 g of a 15 g payload budget, and it occupies the belly the
  cradle needs. With a battery-magazine Nest, skip onboard charging hardware entirely.
- Is the thigh mount survivable while walking, or does it rattle the aircraft loose?
- How much of the intent stack lives on the phone vs. the OpenHome cloud agent when the
  phone has no signal?
