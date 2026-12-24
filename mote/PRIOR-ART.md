# Mote — prior art

**Short answer: yes, and the answer is embarrassing for us.** The military solved the
carry-and-deploy problem in 2012 and has fielded it in 19+ NATO countries. The consumer
industry solved the "no case at all" problem in 2024. What *nobody* has solved is the part
Mote treats as a late phase — a small aircraft returning to a dock **on a moving human**.

Researched 2026-12-23/24. Sources at the bottom; figures are from manufacturer or
encyclopedic sources, not vibes.

---

## 1. The one that is literally this product: Black Hornet PRS

Prox Dynamics (Norway) → acquired by Teledyne FLIR in 2016 for $134M.

- **PD-100 / Black Hornet 1** (fielded 2012-13 with the UK Brigade Reconnaissance Force in
  Afghanistan): **18 g**, 16 × 2.5 cm, ~20 min endurance, 21 km/h.
- **Black Hornet 4** (current): **70 g**, **>30 minutes**, **>3 km** range, operates in
  **25-knot winds and rain**, GPS-denied capable, thermal + low-light EO, obstacle avoidance.
- **Total system weight 1.3 kg** (aircraft + base + controller, configuration dependent),
  MIL-STD-810H, "small enough for a dismounted soldier to carry on a utility belt",
  "minimal training required" — Teledyne FLIR product data, retrieved 2026-12-24.

The parts that matter for Mote:

> *"The Black Hornet is launched from a small box that can be strapped to a utility belt,
> which also stores transmitted data."*

1. **The box is the belt mount, the dock, and the data recorder.** Exactly the Nest concept,
   fielded 14 years ago.
2. **Two aircraft per package.** Charge time (20-25 min to 90%) ≈ flight time, so the
   operator always has one in the air and one charging. They did not engineer a faster
   charger — they engineered around needing one.
3. **No data stored on the aircraft**, deliberately: a captured or lost drone gives up
   nothing. A design decision driven purely by threat model.
4. **20 minutes to train an operator.** The UI target, not the engineering target, is what
   made it deployable.

Scale of adoption: 3,000+ units delivered by 2014; in service with Norway, US, UK, France,
Germany, Australia, Ukraine, India and others. US Army bought 60 Hornet 3 in 2018, 300 in
2022, more in 2023 including units for Ukraine.

**Black Recon (2023)** is the telling sequel: a Black-Hornet-derived vehicle system where the
aircraft are **recovered autonomously**. The catch — the dock is an **80 kg box bolted to a
vehicle chassis** holding three 350 g aircraft. When professionals wanted reliable autonomous
return-to-dock, they gave it 80 kg and a vehicle. That is the honest price of the feature
Mote lists as P5.

## 2. Tube and canister launch

- **AeroVironment Switchblade**: man-portable, backpack-carried, **launched from a tube**,
  spring-loaded wings deploy on exit. The whole "stored folded, deployed by leaving the
  container" pattern.
- **Perdix** (DoD Strategic Capabilities Office): micro-drones ejected from **flare dispensers**
  of F/A-18s; 103-drone autonomous swarm demonstrated at China Lake, January 2017.

Lesson for Mote: a canister launch removes the lid problem entirely — there is no hatch, the
aircraft *is* the lid's replacement. But it demands folding airframes and an ejection charge
or spring, which is a bigger mechanical program than the petal case.

## 3. The consumer industry already killed the case

- **DJI Neo** (Sept 2024): **135 g** — deliberately under the 250 g US registration line —
  **launches and lands from a bare hand**, flies with no remote at all (phone, voice, AI
  subject tracking), 18 min flight. Neo 2 followed in late 2025.
- **HoverAir X1** family: same palm-launch concept, and sells a wrist-worn **Beacon**
  controller — a shipping product in the same conceptual slot as Arc. The Beacon mounts on a
  wrist strap, gives live preview, and holds the link to ~1 km. Arc's differentiator cannot be
  "a thing on your wrist that flies the drone"; it has to be **silent, eyes-free, no-screen
  gesture input**, which the Beacon does not do.

This is the uncomfortable datapoint. **Palm launch makes the entire opening-mechanism
question optional.** If the drone can take off from an open hand, the case does not need a
clever hatch; it needs to hand you the aircraft quickly. That is what the magnetic cradle
already does.

## 4. Drone-in-a-box: the dock problem, solved at the wrong scale

A mature industry: DJI Dock, Percepto, Airobotics, Avy. Airobotics' Optimus-1EX received
**FAA Airworthiness Type Certification in September 2023** — the first drone-in-a-box to get
one. Deployments at power plants (Enel, 2018), mines (Rio Tinto Gudai-Darri, 2024, several
flights daily over Starlink), ports, and a USAF base perimeter (60th Security Forces
Squadron, 2020). Dubai Police run drone-as-first-responder from a network of docks with
sub-2.5-minute response times.

Every one of these boxes is **stationary, mains-powered, and the size of a washing machine**.
They prove autonomous land-charge-relaunch works perfectly — on a slab of concrete that is
not walking down Troutman Avenue.

## 5. The actual research frontier: landing on something that moves

This is where Mote's P5 lives, and it is still producing papers in 2026:

- *Autonomous UAV Landing System Based on Visual Navigation* (2019) — topological landmark
  design for reliable detection. arXiv:1910.13174
- *A Vision-Based Control Method for Autonomous Landing of VTOL Aircraft On a Moving Platform
  Without Using GPS* (2020) — arXiv:2008.05699
- *An Integrated Visual System for UAV Tracking and Landing on Ground Vehicles* (2022) —
  arXiv:2301.00198
- *Towards a Fully Autonomous UAV Controller for Moving Platform Detection and Landing*
  (2022) — arXiv:2210.08120
- *Robust Variable-Horizon MPC for Landing a Multirotor UAV on a Moving Platform* (2026) —
  arXiv:2609.34574. Notes the core difficulty plainly: the desired landing state is a
  **non-equilibrium state** for an underactuated vehicle.

All of these target car-roof-sized platforms moving smoothly. Mote's version is a **90 mm pad
on a human torso that bobs, rotates and stops unpredictably** — strictly harder, with a far
smaller margin. Treat anyone who promises it casually as unserious.

---

## 6. What prior art says Mote should actually do

| Prior-art lesson | Change to Mote |
|---|---|
| Black Hornet carries **two aircraft**, charge ≈ flight time | **Does not transfer.** Crazyflie charges 40 min for 7 min of air (5.7:1), so two airframes buy 14 min per cycle. Carry a **battery magazine** instead — same trick, right layer |
| The box is mount + dock + data store | Keep the Nest as the recorder too; the aircraft should store nothing |
| Aircraft holds no data by design | Adopt it. Threat model, not a feature |
| Palm launch is a shipped consumer feature | **Demote the opening mechanism.** Cradle + hand launch is the v1 |
| Autonomous return needs an 80 kg vehicle box (Black Recon) | Keep return-to-pad as research, not roadmap. Land in the hand |
| 20-minute operator training was the design goal | Arc's gesture vocabulary stays tiny for the same reason |
| Drone-in-a-box is type-certified but stationary | Borrow the beacon/fiducial landing stack later, not the form factor |

**Revised v1 recommendation:** two aircraft, open magnetic cradle, hand launch, hand
recovery, Nest as charger and recorder only. The petal case becomes the weather/concealment
variant, not the hero. Everything mechanical we were about to build is prior-art-proven to be
optional.

---

## Sources

- Teledyne FLIR, *Black Hornet 4 PRS* product page (70 g, >30 min, >3 km, 25-kn wind) —
  teledyneflir.com, retrieved 2026-12-24.
- Wikipedia, *Teledyne FLIR Black Hornet* (18 g PD-100, belt box, two-aircraft package,
  charge times, operator training, Black Recon 80 kg / 350 g / 45 min, user list).
- Wikipedia, *AeroVironment Switchblade* (backpack, tube launch, folding wings).
- Wikipedia, *Perdix (drone)*; *Drone in a box* (Airobotics FAA type cert 2023, Enel 2018,
  Rio Tinto 2024, USAF 2020, Dubai Police, China Lake Jan 2017 swarm).
- Wikipedia, *DJI Neo* (135 g, hand launch/land, no remote, 18 min, Neo 2).
- arXiv papers listed in section 5.
