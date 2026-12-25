# Arc — Hardware + ML Engineering Specification

**Status:** Engineering bible (authoritative). Supersedes the sensing/form-factor
sections of `ARC_WEARABLE_SPEC.md`.
**Last updated:** 2026-12-22
**Scope:** Full hardware, firmware, signal pipeline, ML, testing, and prototyping
plan for the Arc stealth gesture wearable.

> **Fact-verification note (updated 2026-12-22):** Key part figures below have
> been verified against current manufacturer sources via live web search. Audit
> corrections applied this pass: nRF52805 is Cortex-**M4 (no FPU)**, not M4F, and
> WLCSP28 is **2.48 × 2.46 mm** (was 2.48 × 2.48); FSR402 pricing refreshed
> (~$7–$9.50 qty 1, DigiKey PN 30-81794); AFE options pinned to **ADS1292R**
> (2-ch, TQFP/VQFN) and **MAX30003** (1-ch, WLP 2.74 × 2.90 mm). Design change:
> the **nRF54L15** (M33+FPU, 256 KB RAM, physically smaller) is now the
> recommended product SoC over the nRF52805 baseline — the nRF52805's 24 KB RAM
> and missing FPU are too tight for real-time EMG DSP + on-device ML + FOTA.
> Still confirm every figure against the live datasheet before a BOM is committed
> to purchase or a PCB is taped out.
>
> **Architecture rework (2026-12-22):** The sensing modality is no longer split
> MVP-vs-product. Earlier drafts framed **FMG as the MVP** and **sEMG as the
> product** — two different physical signals, so the FMG decode work would not
> transfer. Corrected to **one sEMG modality across two form factors** (bench /
> early high-channel rig → miniaturized low-channel product); **FMG/FSR + IMU
> demoted to an optional fusion/confirmation gate**. Feasibility of wrist-only
> sEMG for per-finger decode was web-verified: **Meta/CTRL-labs (Nature 2024)**
> ~90% zero-shot / 90–93% taps-pinches-swipes with 16 differential channels @
> 2 kHz on 6,000+ participants; **academic wrist sEMG** 88–96% within-subject,
> 78–90% individual-finger, 70–84% zero-shot cross-subject rising to 88–93% with
> fine-tuning. **Ring/little finger are the weakest** (shared tendons +
> juncturae tendinum) → gesture vocabulary scoped to a strong core
> (thumb/index/pinch) + a calibration-gated extended set (§7.1). Wrist-posture
> shifts cause 20–30% drops → mandatory IMU fusion + multi-posture training
> (§7.2). Stale `/atlas/img/*.webp` image links replaced with local `renders/`.

---

## 1. Overview & Product Goal

Arc is a **near-invisible gesture wearable**. The user makes subtle
thumb-to-finger taps — thumb to **index**, **middle**, **ring**, **pinky**, plus
**double-taps** — and Arc detects *which* tap occurred and fires an action:
wake the assistant, trigger an OpenHome scene, send a drone command, or
confirm/cancel.

The product's defining constraint is **stealth**:

- The only visible element is an **almost-invisible clear electronic-skin film**
  on the finger pads and/or the volar (underside) wrist. It carries **no chip and
  no battery** — just passive printed electrodes and traces.
- All active electronics — **one tiny SoC, one battery, one BLE radio** — are
  **integrated into the thin volar-wrist strip itself** (electrodes + flex PCB +
  curved pouch cell in one ~6×28×~1 mm laminate), not a separate under-watch
  module or pod.
- Arc talks to a phone, an ESP32, or an OpenHome hub over **Bluetooth Low Energy
  (BLE)**.

Everything in this document anchors to that goal: **high-accuracy per-finger tap
discrimination with maximum physical invisibility and a tap-to-action latency
low enough to feel instant (< ~150 ms).**

### Two kinds of "split" — don't confuse them (honest engineering reasoning)

**Split #1 — physical (passive skin vs. powered strip). This one is real and
permanent.** A single chip-less skin sticker that *broadcasts BLE by itself* is
**not reality today**. RF transmission requires a power source and an oscillator;
a purely passive printed film cannot generate, modulate, and radiate a 2.4 GHz
BLE carrier on its own. (Battery-free RF *backscatter* exists in research, but it
needs an external powered interrogator and does not produce standards-compliant
BLE advertising from a bare sticker.) So:

- **Passive skin layer** = electrodes + traces only. Truly invisible, nothing to
  see, nothing to power.
- **Powered thin strip** = the one place with silicon and a battery, worn flush
  on the volar wrist (and optionally tucked under a watch band) where a thin
  translucent strip is socially invisible.

This is the same architectural truth every serious player converged on, and it is
the correct, non-hand-wavy answer.

**Split #2 — sensing *modality*. This one was a mistake and is now corrected.**
An earlier draft framed the MVP as **FMG** (force myography via FSRs) and the
product as **sEMG** — i.e. two *different physical signals*. That is an
architectural trap: FMG reads mechanical tendon *bulge* (pressure) while sEMG
reads *electrical* motor-unit activity. **A classifier, feature set, and
electrode layout trained on FMG do not transfer to sEMG** — you would prove the
decode on one signal and then throw it away. We do **not** split the modality.

**The product is a single sEMG modality across two form factors:**

- **Form factor 1 — bench / early wristband (high-channel sEMG + IMU).** Many
  channels, max SNR, USB-tethered or a chunky cuff. Its only job is to
  *characterize per-finger separability* and lock the gesture set, electrode
  placement, feature pipeline, and model — all on the **same signal** the
  product ships.
- **Form factor 2 — miniaturized product (low-channel sEMG + IMU, thin strip).**
  The same signal path shrunk to 2–4 channels in a single thin translucent
  volar-wrist strip (~6×28×~1 mm).

**FMG/FSR is demoted to an *optional fusion* input** — a cheap mechanical
tap-onset/confirmation channel alongside IMU, *not* the primary per-finger
decoder. This keeps every hour of training data and every modeling decision
flowing toward the shipping signal.

---

## 2. System Architecture

```
  ┌──────────────────────────────────────────────────────────────────────┐
  │                         ON-BODY (Arc device)                           │
  │                                                                        │
  │   PASSIVE SKIN LAYER  (clear film, NO electronics)                     │
  │   ┌────────────────────────────────────────────────────────────┐      │
  │   │  Finger-pad contacts (optional capacitive/confirmation)      │      │
  │   │  Volar-wrist sEMG electrode array over flexor tendons        │      │
  │   │  Printed Ag / graphene / EGaIn traces on stretchable TPU/PET │      │
  │   └───────────────┬────────────────────────────────────────────┘      │
  │                   │ short flex traces / anisotropic bond                │
  │                   ▼                                                     │
  │   INTEGRATED THIN STRIP  (volar wrist — the ONLY active module)        │
  │   ┌────────────────────────────────────────────────────────────┐      │
  │   │  Biopotential AFE (ADS129x / integrated EMG AFE)             │      │
  │   │        ▼  digitized multi-channel signal (SPI)               │      │
  │   │  SoC: nRF54L15 / nRF52805 (Cortex-M + BLE) — DSP + classify  │      │
  │   │  IMU (ICM-series) — tap-vibration confirmation / artifact rej│      │
  │   │  Battery: curved LiPo ~15–30 mAh  +  charge/PMIC             │      │
  │   │        ▼                                                     │      │
  │   │  BLE 5 radio (on-SoC)                                        │      │
  │   └───────────────┬────────────────────────────────────────────┘      │
  └───────────────────┼────────────────────────────────────────────────────┘
                      │  BLE GATT  (gesture-ID notifications, ~byte payload)
                      ▼
  ┌──────────────────────────────────────────────────────────────────────┐
  │                            OFF-BODY SINKS                              │
  │   • Phone app  (bonded BLE central → OS intents / assistant wake)      │
  │   • ESP32 bridge (BLE central → Wi-Fi/HTTP → OpenHome hub)             │
  │   • OpenHome hub directly (scene toggle, /lights/command, /agent)      │
  │   • Drone control endpoint (activate / next-mode / cancel)             │
  └──────────────────────────────────────────────────────────────────────┘
```

**Data direction:** the skin layer is strictly a passive sensor interface. All
amplification, filtering, feature extraction, and classification happen in the
thin wrist strip. The strip emits only a tiny semantic result over BLE (a gesture
class + confidence), never raw signal in production — which keeps the BLE duty
cycle (and therefore battery) tiny.

---

## 3. Sensing Approach & Decision

**The product runs one sensing modality — sEMG — end to end.** We do *not* switch
signals between prototype and product. What changes between stages is the **form
factor and channel count**, never the physical signal the model learns. FMG,
acoustic, and capacitive are **fusion/confirmation** inputs, not the per-finger
decoder.

| Role | Method | Physical signal | Separates *which* finger? | Cost / platform | Used for |
|---|---|---|---|---|---|
| **Primary decoder** (all stages) | **sEMG** (surface electromyography) over the volar-wrist flexor tendons | motor-unit electrical activity of each finger's flexor | **Yes** — the per-finger discriminator, pre-/at-contact | ADS1299 bench rig → miniaturized AFE + nRF54L15 | **The one modality the product ships** |
| **Fusion gate** (optional) | **FMG** (FSRs over flexors) + **IMU** tap transient | tendon bulge (pressure) + tap "knock" | *Weakly on its own* — used only to *confirm* a tap happened and reject spurious sEMG spikes | ~$1–2/FSR, any ADC | Tap-onset timing, false-positive rejection, windowing gate |
| **Augment** (optional) | contact **piezo/acoustic** + **capacitive** pad-to-pad coupling | mechanical "knock" + contact event | No (confirmation only) | pennies | Extra fusion: validate tap timing, reject false positives |

### Is wrist-only sEMG actually good enough to train accurate per-finger models?

**Yes — this is the one load-bearing feasibility question, and the literature
answers it affirmatively.** Thumb-to-finger taps are driven by distinct motor
units in the forearm flexor compartment, and those signals are **readable at the
volar wrist before and during contact**.

- **Meta / CTRL-labs (Nature, 2024):** a single wrist band with **dry
  electrodes** hit **~90% discrete-gesture accuracy *zero-shot* (no per-user
  calibration)**, **90–93% on pinches/taps/swipes out of the box**, and 20.9 WPM
  handwriting. Their rig: **16 differential channels @ 2 kHz**, dry gold
  electrodes, a generalizing model trained on **6,000+ participants**. This is
  direct proof the modality separates individual fingers from the wrist.
- **Academic wrist sEMG:** **88–96%** for 5-finger flex vs. rest (within-subject);
  **78–90%** for individual finger flex/extend; cross-subject **70–84% zero-shot**
  rising to **88–93% with per-user fine-tuning**. (NinaPro DB2/DB5/DB8, GrabMyo,
  HD-FW KIN, and related PMC/arXiv studies.)

**The honest caveats that shape our design:**

1. **Per-finger disparity is real.** Thumb and index separate cleanly (>95%);
   **ring and little finger are the hardest** (shared flexor tendons, *juncturae
   tendinum* interconnections, carpal-tunnel crosstalk). The ring finger is the
   single worst case. → We scope the *strong* vocabulary to thumb/index/pinch and
   treat ring/pinky as calibration-gated, lower-confidence classes (see §7.1).
2. **Wrist posture shifts the baseline.** Flex/extend of the wrist can drop
   accuracy **20–30%** if the model only saw a neutral pose. → Mandatory **sEMG +
   6-axis IMU fusion** and **multi-posture training data** (see §7.2).
3. **Electrode shift/rotation** degrades fixed layouts. → **Differential pairs in
   an equidistant ring** + between-session training data (see §3 "Best location"
   and §7.2).

### Honest accuracy expectations

- **sEMG, per-user calibrated:** **88–96% within-subject** is squarely
  literature-supported; **>95% per-finger** is a realistic *target* for the
  strong finger set with good electrode contact and multi-posture calibration.
- **sEMG, zero-shot cross-user (pretrained only):** **~70–90%** depending on how
  much training data backs the base model. Meta hit ~90% zero-shot **only** with
  a 6,000-participant corpus — that scale is the price of calibration-free
  operation. We target a good-but-not-Meta base model, so **short per-user
  calibration remains the honest path to >95%** until our corpus is large.
- **Ring/pinky** sit below the thumb/index numbers in every study; we report
  per-finger confusion (§7.4), not just headline accuracy, so this stays visible.

### Best sensing location — decided

**Volar (underside) wrist, over the flexor tendons.** This is where the finger
flexor signals are strongest and most separable, and it is the location that
hides cleanly under a watch band. Prefer **differential electrode pairs arranged
in an equidistant ring** around the volar wrist (shift/rotation tolerance) rather
than a single fixed strip. (This replaces any earlier "strip lining each finger"
idea for the *sensing* path; finger-pad film survives only as an optional
capacitive-confirmation layer, not the primary discriminator.)

---

## 4. Hardware Design — Form Factor 1: Buildable MVP (8–16-ch sEMG + IMU, tethered bench rig)

**Target:** prove and lock the per-finger sEMG decode on the **same modality the
product ships**. This is a bench rig / chunky wristband — *not* the invisible
product, but it runs the **identical signal path**. Budget ~**$120–200**
(the ADS1299 eval board dominates); optional FSR fusion adds ~$10.

> **Why not a cheap $40 FMG board here?** Because a $40 FSR rig would teach the
> model the *wrong signal*. The whole point of Form Factor 1 is to characterize
> **sEMG** separability so none of that work is thrown away at miniaturization.
> FMG/FSRs appear below only as an **optional fusion gate**, never the decoder.

### 4.1 Bill of Materials (bench / early sEMG rig)

**What we are building:** the Arc volar-wrist thin strip. The parts below assemble into a bench rig that proves the sEMG signal before miniaturizing to this.

![Arc realistic buildable thin strip on the volar wrist — translucent shell, matte hydrogel pads, oval pouch-cell bulge, visible flex PCB](renders/arc-strip-realistic.jpg)

Each part below is its own card: what it is, what it does, and how it works
with the rest of the strip. Approximate bench costs are noted in each card.

```partcards
renders/arc-part-afe-ads1299.jpg | TI ADS1299 — biopotential AFE *(the ears + heart)* | The per-finger sEMG front-end · 1× · ~$80–150 (eval board) | The signal a muscle makes when a finger moves is microvolts, buried in noise. The ADS1299 is a precision analog front-end built for exactly this: 8 channels, each a low-noise programmable-gain amp + 24-bit ADC, plus a built-in bias/right-leg drive that cancels common-mode hum. It turns faint muscle voltages into clean digital numbers over SPI. **It is the only part that sees the signal carrying finger intent** — on the bench we run all 8 channels wide open to learn *how few* the production strip needs (2–4 ch, same signal path).
renders/arc-part-electrodes-hydrogel.jpg | sEMG electrodes — skin contacts *(the fingertips)* | Differential pairs over the flexors · 8–16× · ~$0.50–$2 ea | Hydrogel wet Ag·AgCl pads sit on the volar wrist and bridge skin to the AFE. They work in **differential pairs** — the ADS1299 reads the *difference* between two nearby electrodes, so noise common to both cancels and the local muscle signal survives. Gel keeps contact impedance low and stable; good contact is everything, which is why the strap matters. Dry electrodes come later once the signal is understood.
renders/arc-part-esp32s3.jpg | ESP32-S3 — MCU + BLE + TinyML *(the brain)* | Reads the AFE, runs the classifier · 1× · $8–12 | A microcontroller with Bluetooth and enough compute to run TinyML. It clocks the ADS1299's digital stream in over **SPI**, runs the full filter → window → feature → classifier pipeline, and sends only the **decoded gesture** out over BLE (not raw data — keeps latency low and the radio quiet). On the bench it's a dev board; in the product this role shrinks onto a tiny Nordic SoC (§5).
renders/arc-part-imu-icm42688.jpg | IMU — ICM-42688-P *(the balance organ)* | Mandatory fusion: tap + posture · 1× · $2–6 | A 6-axis accel+gyro doing two jobs: (1) it feels the mechanical **knock** of a tap — a second, independent confirmation a gesture really happened; (2) it reports **wrist orientation**, because sEMG shifts meaningfully as the wrist rotates. Feeding posture into the model is what keeps accuracy from collapsing in real use (§7.2). It never decodes fingers itself — it makes the EMG decode *robust*. This is mandatory fusion, not optional.
renders/arc-part-fsr402.jpg | FSR402 — force-sensitive resistor *(the doorbell)* | Optional tap-onset gate, **not** a decoder · 0–4× · ~$7 ea | Resistance drops when pressed (>10 MΩ → ~1 kΩ, Ø18.3 mm, 0.2–20 N). Used **only** as an optional onset gate to confirm "a real press happened" and reject spurious sEMG spikes — it can't tell *which* finger, only *that* something was pressed. Present on the bench as a fusion experiment; demoted per the locked architecture. Adds a simple "was there a press" bit to the classifier window.
renders/arc-part-battery-lipo.jpg | Battery — LiPo + TP4056 charger *(power)* | Untethered demo runtime · 1× · $4 | A small lithium-polymer cell plus a charge-management chip. The bench rig runs tethered over USB; the battery is only there for the untethered wristband demo. In the product this becomes a long thin **curved pouch cell spread along the strip** under one small oval micro-bulge (§5) — the battery is the size-limiting part.
renders/arc-part-pcb.jpg | Flex PCB + passives *(the plumbing)* | Carries + wires everything · — · ~$2 | The slim flex board routes SPI between the AFE, MCU and IMU, and carries the passives — headers, decoupling, and (if FSR fusion is used) 10 kΩ divider resistors. On the bench it's dev-board wiring; in the product it's a single ~5×26 mm curved flex strip carrying SoC + AFE + IMU + PMIC + an edge antenna trace, conformed to the wrist.
renders/arc-part-strap.jpg | Strap — neoprene/silicone cuff *(the fit)* | Snug, stable electrode contact · 1× · $3 | Mundane but critical: sEMG quality lives and dies on **stable, snug electrode contact**. A loose strap = a noisy, drifting signal and a decode that falls apart. Hook-and-loop so fit is adjustable to the wearer.
```

**Total: ~$120–200** (ADS1299 eval board dominates). The goal here is *signal
quality and separability*, not cost — cost comes down at miniaturization (§5).

### 4.1b How they work together

The whole rig is a short pipeline from skin to decoded intent:

1. **Skin → electrodes.** You move a finger; the flexor muscles in your forearm
   fire; the differential electrode pairs on the volar wrist pick up the tiny
   voltage difference.
2. **Electrodes → ADS1299.** The AFE amplifies each channel, rejects
   common-mode noise via the driven bias, and digitizes at 24-bit resolution,
   streaming all channels out over SPI.
3. **ADS1299 → ESP32-S3.** The MCU clocks the SPI stream in, timestamps it, and
   runs the signal pipeline: band-pass filter → windowing → feature extraction →
   classifier (details in §4.1c and §6).
4. **IMU → ESP32-S3 (in parallel).** The IMU feeds tap-transient + orientation
   data into the same window, so the classifier sees *muscle signal + motion +
   posture* together rather than EMG alone. The optional FSR, if present, adds a
   simple "was there a press" bit.
5. **ESP32-S3 → phone.** The MCU decides "this window = tap / pinch / index /
   nothing" and sends only the **decoded gesture** over BLE — not raw data —
   keeping latency low and the radio quiet.

The key idea: the **ADS1299 is the only part that sees the signal that actually
carries finger intent.** The IMU and FSR are *confirmation and context* — they
make the EMG decode robust against false triggers and wrist movement, but they
never decode fingers themselves. That division is deliberate and is the locked
architecture.

### 4.1c How the sensing actually works (sEMG)

![The translucent sEMG strip (~6 × 28 mm) worn over the volar-wrist flexors — full hand in frame for scale and placement; the chip, flex trace, and gold electrode pads are faintly visible inside the band](renders/arc-strip-on-wrist-full.jpg)

![Two Arc sEMG electrode types side by side — left: a wet Ag/AgCl hydrogel electrode (foam disc, translucent gel dome, chrome snap stud, lead wire) labeled Phase 1; right: a dry gold-on-flex strip with a row of flush polished-gold contact pads and copper traces to a chip, labeled Phase 2; an arrow shows the wet→dry evolution](renders/arc-electrodes-wet-vs-dry.png)

*The two electrode types, and the path between them. **Phase 1 — wet Ag/AgCl
hydrogel** (left): the familiar hospital ECG-style sticky electrode — a
silver/silver-chloride snap on a conductive-gel pad. Cheap (~$0.50–$2 ea), dead
reliable, lowest contact impedance; the gel removes the contact-quality variable
while we characterize the signal on the bench. **Phase 2 — dry gold on flex**
(right): polished gold contact pads printed/plated directly onto the flex PCB's
skin side, traces running to the AFE — no gel, no adhesive, reusable and
invisible. Dry is the product end-goal but noisier, so we only move to it after
the hydrogel rig proves which electrode positions and how few channels we need.*

*Worn placement and scale. The band sits over the volar (inner) wrist, where the
forearm flexor tendons pass — the gold electrode pads on the skin side read the
muscle activity directly. (Render shows the band slightly wider than the real
~6 mm spec for visibility; trust the dimension, not the drawn width.)*

**What we're measuring.** When a motor neuron fires a muscle fiber, it produces
a small electrical depolarization. Many fibers firing together create a
measurable voltage at the skin — **surface electromyography (sEMG)**. The
forearm flexor muscles that curl and move your fingers sit just under the skin
of the volar (inner) wrist, so electrodes there can "overhear" the commands your
brain is already sending to your fingers — *before and during* the movement,
even for very small or near-isometric gestures. **This is bioelectric muscle
activity read through skin contact — not an electromagnetic field, not RF.**

**Why differential pairs + bias drive.** Each electrode alone picks up the
muscle signal *plus* a huge amount of shared noise (50/60 Hz mains, your body
acting as an antenna, motion artifacts). By reading the **difference** between
two close electrodes, anything common to both cancels and the *local* muscle
activity survives. The ADS1299's **right-leg / bias drive** actively pushes the
body's common-mode voltage back to a reference, cutting hum further. This is the
same principle medical ECG/EEG uses.

**Why many channels on the bench.** Different fingers recruit overlapping but
spatially distinct muscle compartments. With **8–16 channels** arrayed in a ring
around the wrist, each finger movement produces a slightly different *spatial
pattern* across channels. The bench rig's job is to map which electrode
positions and how many channels are needed to **separate per-finger intent** —
then the product keeps only the 2–4 that matter.

**From voltage to gesture (the signal pipeline).** Raw sEMG is a noisy ~0–500 Hz
signal. The MCU: (1) **band-pass filters** (~20–450 Hz) to keep muscle energy
and drop drift and mains; (2) **windows** it into short overlapping slices
(tens of ms) because a gesture is a *burst*, not an instant; (3) extracts
**features** per window (time-domain: RMS, zero-crossings, waveform length;
frequency-domain: band power) across all channels; (4) feeds those features to a
small **classifier** that outputs the gesture. The IMU's tap-transient and
orientation join the feature vector so the decision is posture-aware. Full
detail is in §6 (signal pipeline) and §7 (ML + gesture set).

**Honest limits.** Ring and little fingers share tendons (juncturae tendinum),
so they're the hardest to separate — the gesture vocabulary is scoped to a
strong core (thumb / index / pinch) plus a calibration-gated extended set
(§7.1). Wrist-posture shifts cause 20–30% accuracy drops, which is exactly why
the IMU fusion above is mandatory rather than optional (§7.2).

### 4.2 Wiring / wearable form

- **ADS1299** streams multi-channel sEMG to the **ESP32-S3** over **SPI**;
  electrodes wired as **differential pairs** (bias/driven-ground to the AFE's
  right-leg-drive) in an equidistant ring on the inner cuff over the flexors.
- **IMU** on I²C/SPI, mounted rigidly so it sees the tap "knock" *and* reports
  wrist orientation for posture-aware decoding.
- **Optional FSR402** fusion: each forms the lower leg of a voltage divider
  (FSR + 10 kΩ) → a spare ADC channel, used only to confirm tap onset.
- **ESP32-S3** + (later) LiPo + TP4056 in a small 3D-printed pod on the cuff.
- Soft cuff ~2 cm wide; electrodes arrayed on the **inner surface against the
  volar wrist**, spaced across the flexor compartment.

### 4.3 Electrode / FSR placement over the flexor tendons (volar wrist)

```
   Volar wrist, looking down at the inner forearm (distal → proximal):

        radial (thumb) side                         ulnar (pinky) side
   ┌───────────────────────────────────────────────────────────────┐
   │  [E1±]       [E2±]       [E3±]       [E4±]       [E5±]   [REF]   │  ← differential
   │  FPL/FDP     FDP-II      FDP-III     FDP-IV      FDS     bias     │     pairs, ring
   │  (thumb/idx) (index)     (middle)    (ring*)     (pinky*)         │     around volar
   └───────────────────────────────────────────────────────────────┘
   E# = differential sEMG electrode pair; REF = bias/driven-ground (right-leg-drive).
   FDP = flexor digitorum profundus, FDS = flexor digitorum superficialis,
   FPL = flexor pollicis longus.  *ring/pinky are the hardest to isolate (shared
   tendons + juncturae tendinum) — extra channels + per-user cal help most here.
   (Optional FSR fusion pads, if used, co-locate over the same tendon bands.)
```

The point is **spatial coverage**: more differential channels across the flexor
band give the classifier a better electrical "fingerprint" per finger. 8 channels
is a good characterization count; 2–4 is the miniaturized-product floor (§5).

### 4.4 Power budget (bench / early rig)

The bench rig is not the stealth target, so power is relaxed:

- ESP32-S3 active (sampling + BLE advertising): ~**40–80 mA**.
- With a 300 mAh LiPo and naive always-on sampling: **~4–7 h**.
- With light-sleep between tap bursts + connection-oriented BLE: **a full day** is
  achievable, but battery life is *not* an MVP acceptance criterion — the MVP
  exists to prove decode, not runtime.

---

## 5. Hardware Design — Form Factor 2: Shippable Thin-Strip Product (same signal path, 2–4-ch, ~1 mm, self-powered)

**Target:** the **same sEMG signal path** as Form Factor 1, shrunk to 2–4
channels — a single ultra-thin translucent strip worn flush on the volar wrist,
days of battery life, >95% per-finger with calibration. Nothing about the
modality changes from the bench rig; only channel count, packaging, and power do.

> **Geometry decision (2026-12-22): thin strip, NOT a pod.** Earlier drafts of
> this section called the module a "hidden wrist **hub**" and gave it a
> **15 × 20 × 2 mm lozenge / 5-layer stack**. That was a packaging *drift*, not a
> deliberate choice: the word "hub" implied a discrete puck, and the battery was
> assumed to be a compact block concentrated in one spot — together those
> defaulted the design into a chunky pod. The intent was always *flat, hidden,
> invisible on skin*. Corrected here to an **integrated thin strip**: the same
> electronics and the same cell, but the cell is a **long thin curved pouch**
> spread along the strip (one small oval micro-bulge) instead of a concentrated
> block, and the electrodes + flex PCB live **in the strip itself**. The modality
> rework (`9798ba9`) fixed the sensing philosophy but never touched geometry;
> this is the first explicit geometry decision.

### 5.1 The thin strip

Realistic envelope: **~6 mm wide × ~28 mm long × ~1 mm thick** — a compact
flexible lozenge strip that lies flush along the volar wrist and conforms to its
curve. A **translucent smoky PU/silicone over-mold** so the gold flex traces and
components are faintly visible (reads as premium lab-tech, not a black bandage).
Mostly film-thin **except one small oval micro-bulge** (~1 mm tall) over the
pouch cell. **The battery, not the chip, is the size-limiting part — but it is
spread thin along the strip, not concentrated in a block.**

![Arc realistic buildable thin strip on the volar wrist — translucent shell, matte hydrogel pads, oval pouch-cell bulge, visible flex PCB](renders/arc-strip-realistic.jpg)

### Populated-board illustration (representative)

A fuller photoreal render of a *populated* flex board seated inside the frosted
translucent over-mold — showing the component density, fine copper routing, gold
finger connector + edge pads, and the clear silicone wings at both ends. It
reads as the real thing: a bare dark-FR4 board carrying a discrete MCU, AFE/IMU
chips, decoupling passives and connectors, nestled in the smoky silicone strip.

![Representative populated Arc sensor board nestled in the translucent silicone strip — discrete MCU, AFE/IMU chips, SMD passives, gold finger connector and edge pads, under a frosted over-mold with clear wings](renders/arc-populated-board-render.png)

> **Illustration note:** this render uses *representative stand-in* components
> (real scanned chip geometry — QFN/SOIC/SOT/caps — from CC-BY Sketchfab models
> by *PolyDavid* and *101rakibulhasan*, FFC connector built procedurally) to
> convey density and finish. It is **not** the exact production BOM — the
> shipping board uses the Nordic **nRF54L15** SoC + a 2–4 ch biopotential AFE
> (MAX30003 / ADS1292R) + ICM-42688-P IMU on a ~5×26 mm curved flex strip, per
> the BOM table below. Built headless in Blender (EEVEE, AgX) — see
> [`blender/BLENDER_STRIP.md`](./blender/BLENDER_STRIP.md).

### The built model — turn it over

Parametric Blender build of exactly the geometry described above: 28 × 6 mm,
**~1 mm thick** (rising to ~2 mm only at the small oval pouch-cell micro-bulge),
13 parts, conformed to a 55 mm wrist radius. Drag to rotate.

```model
arc_strip.glb | Arc thin strip — conformed to a 55 mm wrist radius
```

```model
arc_strip_exploded.glb | Exploded stack — shell / hydrogel pads / flex PCB / chips / LiPo
```

```video
arc-strip-turntable.mp4 | 360 degrees, 72 frames at 24 fps, EEVEE + studio HDRI
```

Materials are set from the physics rather than picked by eye: the shell is
transmission 0.93 at IOR 1.43 (cast silicone), the hydrogel pads 0.78 at 1.35
(mostly water), the flex PCB **metallic 0** (polyimide is not a conductor) and
the pouch cell **metallic 1** (aluminium laminate). Lit by a CC0 studio HDRI,
because a translucent shell and a metal pouch are both defined by what they
reflect.

The wrist conform is a direct cylindrical map, not a bend modifier — verified
against the closed form: the dip measures **1.77 mm** against a predicted
sagitta of `R(1 - cos(L/2R))` = 1.77 mm. Full build notes and the traps worth
not repeating are in
[`blender/BLENDER_STRIP.md`](./blender/BLENDER_STRIP.md).

**Smallest honest footprint — what sets the floor:**
- **Electrode spacing** is the hard length floor (not the chips): a differential
  sEMG pair needs **~10 mm+ skin separation** for usable signal. Multi-channel
  (2–4 ch) pads spread along the strip want **~28 mm** length minimum.
- **Battery** sets the bulge: smaller cell → smaller oval dome, but less runtime.
- **Chips** (nRF54L15 2.4×2.2, AFE 4×4, IMU 2.5×3) are **not** the constraint.
- **Width ~6 mm** is about as narrow as flex PCB + electrode pads allow.

| Block | Part | Image | Notes |
|---|---|---|---|
| **SoC (baseline)** | **Nordic nRF52805** — Cortex-**M4 (no FPU)** @ 64 MHz, BLE 5.0/5.2/5.3, WLCSP28 **2.48 × 2.46 mm**, 192 KB flash / 24 KB RAM, 10 GPIO | ![nRF52805](renders/arc-part-soc-nrf52805.jpg) | Small, cheap baseline. One die does AFE readout control (SPI), DSP, on-device classification, and BLE. **Caveat:** no hardware FPU and only 24 KB RAM — tight for real-time EMG filtering + classification + dual-bank FOTA. Good for a minimal fixed-feature build, marginal for serious on-device ML. |
| **SoC (recommended for product)** | **Nordic nRF54L15** — Cortex-**M33 @ 128 MHz with FPU/TrustZone** + RISC-V coprocessor, 256 KB RAM / 1.52 MB NVM, BLE 5.4/6.0 (Channel Sounding, LE Audio), WLCSP **2.4 × 2.2 mm**, up to 32 GPIO, ~20 µA/MHz | ![nRF54L15 (placeholder: nRF52805 render)](renders/arc-part-soc-nrf52805.jpg)<br>*placeholder render* | **Now the preferred primary, not just an alternate.** ~3.5× compute (503 vs 144 CoreMark), 10× RAM, hardware FPU for on-device EMG DSP/TinyML, secure-boot for biometric data, and it's *physically smaller* than the nRF52805 while breaking out more I/O. Better fit for a multi-sensor health wearable in every dimension that matters here. |
| SoC alternate | **Renesas/Dialog DA1469x** (Cortex-M33 + large RAM, strong for on-device ML) | — | Fallback if nRF54L15 supply/tooling is a problem; more RAM than the nRF52805 for ML headroom. |
| **Biopotential AFE (wearable)** | **TI ADS1292R** (2-ch, 24-bit, ~335 µW/ch, 32-pin TQFP 5×5 mm or VQFN 4×4 mm) *or* **Analog Devices MAX30003** (1-ch, 24-bit, 30-bump WLP **2.74 × 2.90 mm**) | — | Shrunk-down from the bench rig; 2–4 channels is enough once electrode placement is dialed in. MAX30003 wins on footprint (WLP vs QFN); ADS1292R wins on second channel + respiration-impedance circuit. |
| **AFE (bench/characterization only)** | **TI ADS1299** — 24-bit, 8-ch, low-noise, the research gold standard | — | Used on the P0 rig to prove separability with max channels/SNR; not in the shipping wearable. |
| **IMU** | ICM-42688-P (or similar low-power IMU) | — | Tap-vibration confirmation + motion-artifact gating. |
| **Battery** | **long thin curved LiPo pouch ~15–30 mAh** | ![lipo](renders/arc-part-battery-lipo.jpg) | Spread **along** the strip (not a block), under one small oval micro-bulge. Sized for intermittent tap+BLE duty cycle; deep sleep between taps → days of life. Smaller cell shrinks the bulge at the cost of runtime. |
| **PCB** | **slim flex strip (~5 × 26 mm)** | ![pcb](renders/arc-part-pcb.jpg) | Carries SoC + AFE + IMU + PMIC + an **edge antenna trace**; runs the full length of the strip, curved to conform to the wrist. |
| **Shell** | translucent PU / silicone over-mold | — | Smoky-frosted so internals are faintly visible; medical-grade, skin-safe, ~1 mm. |
| **PMIC / charge** | tiny Li charger + LDO/buck | — | Wireless or pogo-pin charge contacts on the strip (chargeable in place or on a small cradle). |

**Key components (reference imagery):**

**SoC — Nordic nRF52805** (WLCSP28, 2.48 × 2.46 mm). The small-cheap baseline brain: AFE control, DSP, on-device classification, and BLE on one die. Smaller than a grain of rice — but no hardware FPU and only 24 KB RAM. For the shipping product, the **nRF54L15** (2.4 × 2.2 mm, M33+FPU, 256 KB RAM) is the recommended upgrade.

![nRF52805 SoC on a fingertip for scale](renders/arc-part-soc-nrf52805.jpg)

**Battery — long thin curved LiPo pouch ~15–30 mAh.** The *thickness-limiting* part of the strip, not the chip — but it is a **long thin pouch spread along the strip** (one small oval micro-bulge), not a concentrated block. Red/black leads to the PMIC.

![Thin curved LiPo pouch cell with leads](renders/arc-part-battery-lipo.jpg)

**PCB — slim flex strip (~5 × 26 mm).** Runs the full length of the strip; carries the SoC, AFE, IMU, PMIC, passives, and an edge antenna trace; GND/3V3 rails and the in-line electrode pads. Curved to conform to the wrist.

![Miniature flexible PCB with SoC and contact pads](renders/arc-part-pcb.jpg)

**Electrodes — matte hydrogel contact pads (~4 mm), 2–4 channels.** Soft, flat, skin-tone-translucent pads flush to the skin (NOT hard metal domes — dry metal gives noisy, motion-sensitive sEMG). Low-impedance contact over the flexor tendons; spaced ~10 mm+ apart along the strip underside as differential pairs.

![Hydrogel bio-electrode contact pads on clear backing](renders/arc-part-electrodes-hydrogel.jpg)

### 5.2 Printed invisible-skin materials

| Layer | Material | Image | Purpose |
|---|---|---|---|
| Substrate | clear stretchable **TPU** or **PET** film | ![e-skin film](renders/arc-skin-film-traces.jpg) | Conformal, near-invisible, skin-compliant |
| Traces | screen/inkjet-printed **silver**, **graphene**, or **liquid-metal (EGaIn)** | ![traces](renders/arc-skin-film-traces.jpg) | Passive conductors; EGaIn stays conductive under stretch |
| Electrode contact | **hydrogel** (or dry Ag/AgCl) pads | ![electrodes](renders/arc-part-electrodes-hydrogel.jpg) | Low-impedance skin contact for sEMG |
| Adhesive | medical-grade skin adhesive | — | Days of wear, low irritation |

**The invisible skin layer in practice** — a clear conforming film on the volar wrist/palm with hairline printed traces routing into the integrated strip. From any normal distance it reads as skin.

![Transparent e-skin film with hairline traces running to a wrist module](renders/arc-skin-film-traces.jpg)

### 5.3 How it hides on the wrist

- The whole thing is a **single thin translucent strip** worn flush on the volar
  wrist, directly over the flexor tendons — electrodes, flex PCB, and cell all in
  the one strip. No separate film tail and no separate puck.
- It can be worn **on its own** (translucent, reads as a faint smoky strip on
  skin) **or tucked under a watch band / strap** for full concealment.
- From the outside: at most a faint translucent strip; under a band, nothing.
  Optional finger-pad capacitive film is likewise clear and chip-less.

**On the wrist (worn):** a ~6×28×~1 mm translucent lozenge lying flush along the
volar wrist. Mostly film-flat with one small oval micro-bulge over the cell.
Nothing reads as a chunky device.

![Arc translucent thin strip worn on the volar wrist](renders/arc-strip-concept.jpg)

### 5.4 Assembly — how the strip goes together

The strip is a thin layered laminate, built skin-side up (cross-section through
the ~1 mm thickness):

1. **Skin-side face** — translucent over-mold with apertures exposing the matte
   hydrogel electrode pads + charge contacts; sits against the wrist.
2. **Hydrogel electrode pads** — 2–4 matte pads seated in the apertures, as
   differential pairs spaced ~10 mm+ along the strip over the flexor tendons.
3. **Slim flex PCB (~5 × 26 mm)** — runs the full length; carries SoC + AFE + IMU
   + PMIC + edge antenna; electrode pads land in-line on its underside.
4. **Long thin curved LiPo pouch** — laid along the strip beside/under the PCB
   zone; raises the single small oval micro-bulge. The thickness driver.
5. **Top face** — translucent smoky over-mold sealing the laminate, faintly
   showing the gold traces and chips; faces away from the skin.

No discrete shells and no 5-layer puck stack — it's a sealed flexible laminate.

![Arc thin-strip realistic buildable detail — flex PCB, chips, pouch bulge, hydrogel pads](renders/arc-strip-realistic.jpg)

---

## 6. Firmware / Signal Pipeline

### 6.1 Sampling

| Signal | Rate | Channels | Why |
|---|---|---|---|
| sEMG | **1–2 kHz/ch** | 2–8 | EMG spectral energy spans ~20–450 Hz; Nyquist + margin ⇒ ≥1 kHz |
| FMG (FSR) | **200–500 Hz** | 4–8 | Mechanical bandwidth is low; oversampling wastes power |
| IMU | 200–1000 Hz | 3–6 axes | Capture the tap "knock" transient |

### 6.2 Filtering (sEMG)

1. **Bandpass 20–450 Hz** — removes motion/baseline drift below 20 Hz and
   high-frequency noise above the EMG band.
2. **Notch at mains** — 50 Hz or 60 Hz (region-configurable) plus harmonic; or an
   adaptive/comb notch. The AFE's right-leg-drive / driven-ground also suppresses
   common-mode mains.
3. Optional high-pass DC-block already in the AFE.

### 6.3 Windowing

- Sliding window **~150–250 ms**, hop ~**50–100 ms** (overlap) for continuous
  classification; a shorter confirmation window on IMU-detected tap onset.
- Event-gated mode: IMU/piezo onset triggers an sEMG window → lower duty cycle,
  lower power, fewer spurious classifications.

### 6.4 Feature extraction (time + frequency)

Per channel, per window — classic, MCU-cheap sEMG features:

- **RMS** (root mean square)
- **MAV** (mean absolute value)
- **ZC** (zero crossings)
- **WL** (waveform length)
- **SSC** (slope sign changes)
- **VAR** (variance)
- Optional spectral: **mean/median frequency**, band-power ratios (needs an FFT).

These feed either a classical classifier directly (cheap) or supplement a small
NN. If the optional FSR fusion channel is present, its per-channel peak/area
pressure is used **only as a tap-onset/confirmation feature**, not as a
per-finger discriminator — the discrimination is always sEMG.

### 6.5 On-device vs phone inference split

- **On-device (nRF54L15 M33+FPU, or nRF52805 M4):** filtering, feature extraction, and a
  **lightweight classifier** (LDA/SVM on features, or a tiny CNN/TCN via TFLite
  Micro) — so the wearable emits only a gesture ID. Keeps raw signal on-body
  (privacy) and BLE payload tiny.
- **Phone (fallback / training):** heavier model for the **initial calibration /
  personalization** step, or when running a larger base model. Raw/feature
  streaming over BLE is a **dev/training mode**, off by default in production.
- DA1469x / nRF54L are the alternates specifically to give more RAM/compute if the
  on-device NN needs to grow.

### 6.6 BLE protocol / GATT sketch

Custom **Arc GATT service** (128-bit UUID):

| Characteristic | Props | Payload | Notes |
|---|---|---|---|
| **Gesture Event** | Notify | `{gesture_id:u8, confidence:u8, flags:u8, seq:u8}` | Production path; ~4 bytes/tap |
| **Control** | Write | `{mode, sensitivity, mains_freq, enabled_gestures}` | Host configures Arc |
| **Calibration / Raw** | Notify | windowed feature frames or raw samples | **Dev/training only**, gated |
| **Battery** | Read/Notify | standard Battery Service (0x180F) | % + low-batt alert |
| Device Info | Read | standard DIS (0x180A) | FW/HW rev, serial |

- Connection-oriented, bonded pairing (LE Secure Connections). Short connection
  interval while "armed" (e.g. 15–30 ms) for latency; relaxed/advertise-only when
  idle for battery.
- ESP32 bridge or phone acts as central; OpenHome hub consumes gesture IDs and
  maps them to `/lights/command`, `/agent` (assistant wake), drone activate, etc.

### 6.7 Latency budget (target tap-to-action < ~100–150 ms)

| Stage | Budget |
|---|---|
| Sense + AFE settle | 5–15 ms |
| Window fill (event-gated) | 20–60 ms |
| Filter + features | 2–10 ms |
| Classify (on MCU) | 1–10 ms |
| BLE notify (one conn interval) | 15–40 ms |
| Host action dispatch | 5–20 ms |
| **Total** | **~50–150 ms** — feels instant |

The window-fill and BLE connection interval dominate; both are tunable knobs if we
need to shave latency, trading a little power/accuracy.

---

## 7. ML Model, Training & High-Accuracy Plan

### 7.1 Gesture classes — scoped to what wrist sEMG reliably separates

Gesture selection is **driven by the per-finger separability data**, not wishful
mapping. Wrist sEMG separates **thumb, index, and a thumb–index pinch** cleanly
(>95%); **ring and little finger are the weakest** (shared flexor tendons +
*juncturae tendinum*) and need extra channels + per-user calibration to be
trustworthy. We therefore split the vocabulary into a **strong core** (ships
enabled by default) and a **calibration-gated extended set** (off until a
per-user calibration clears a confidence bar).

**Strong core (default, high-confidence):**

| ID | Gesture | Confidence | Default action |
|---|---|---|---|
| 0 | **(no-gesture / reject)** | — | — (critical: see §7.6) |
| 1 | thumb → **index** | strong (>95%) | wake assistant (listen) |
| 2 | **thumb–index pinch** | strong (>95%) | confirm / select |
| 3 | **double** thumb→index | strong | OpenHome scene toggle |

**Extended set (calibration-gated, lower confidence by finger):**

| ID | Gesture | Confidence | Default action |
|---|---|---|---|
| 4 | thumb → **middle** | good | drone: activate / next mode |
| 5 | thumb → **ring** | **weak** — gated on per-user cal passing a threshold | cancel / dismiss |
| 6 | thumb → **pinky** | **weak** — gated on per-user cal passing a threshold | (optional) |

**Design rule:** safety-critical / destructive actions (e.g. drone) map to a
*strong* gesture or a wake-then-command sequence, **never** to ring/pinky alone.
If a user's calibration can't clear the bar on ring/pinky, those slots fall back
to hold-gestures or double-taps on the strong fingers rather than shipping a
coin-flip. Expansion later: holds, thumb-slide swipes, 2-finger combos — each
validated against its own separability number first.

### 7.2 Data collection protocol

- **Per-user calibration is mandatory** for the product. Optionally seed with a
  **pretrained base model** (cross-user) and fine-tune per user (transfer
  learning) so calibration is short.
- **Sessions:** ≥ **3 enrollment sessions** across different donning events
  (electrode-shift robustness comes from *between-session* variability, not just
  more reps in one session).
- **Reps:** ~**30–50 reps per gesture per session**, randomized order, with rest
  to avoid fatigue drift. Include deliberate **negatives**: typing, scratching,
  wrist rotation, holding objects, walking — all labeled no-gesture.
- **Donning variation:** doff/re-don the band between sessions; small deliberate
  rotations/shifts of the electrode array are part of the protocol so the model
  learns shift tolerance.
- **Wrist-posture variation (mandatory):** collect each gesture across **neutral,
  flexed, extended, and rotated** wrist poses. Training only on a neutral pose
  causes a documented **20–30% accuracy drop** in real use; the 6-axis IMU pose
  is a model input so the classifier conditions on posture rather than being
  blindsided by it.
- **Labeling:** IMU/piezo onset gives an objective tap timestamp; label the window
  around onset. For live/weak labels, use a guided app that cues the gesture and
  timestamps the prompt.

### 7.3 Model choice

Two valid tiers, both run on-device:

- **Classical (baseline, smallest footprint):** features (§6.4) → **LDA** or
  **linear/RBF SVM**, or k-NN. Fast, tiny RAM, interpretable, strong on good
  features. Great first production classifier.
- **Lightweight NN (higher ceiling):** a small **1-D CNN / Temporal Convolutional
  Network (TCN)** on windowed signal, or a tiny **LSTM/GRU** for temporal
  structure (double-taps benefit). Deploy via **TFLite Micro** / Edge Impulse on
  the nRF54L15's M33+FPU (preferred for NN headroom; nRF52805 M4-no-FPU/24 KB RAM is the tight floor; DA1469x another option).

Recommendation: ship the classical model first (proven, cheap), carry the
CNN/TCN as the accuracy upgrade once data volume justifies it.

### 7.4 Splits & evaluation

- Train/val/test split **by session**, never by random windows — random splits
  leak near-duplicate windows and overstate accuracy.
- Report **leave-one-session-out** and, crucially, **cross-day** accuracy.
- Primary metric: **per-finger confusion matrix** (index/middle/ring/pinky
  separation is the real test), plus overall accuracy and reject-class
  precision/recall.

### 7.5 Target accuracy (honest)

- **>95% per-finger with per-user calibration** — realistic and
  literature-supported (the Meta Neural Band precedent).
- **Cross-day without re-calibration:** expect a drop; the online-adaptation path
  (§7.7) is what keeps it high.
- **Zero-shot cross-user (pretrained only):** explicitly *not* claimed at >95%;
  this is the hard, honest frontier.

### 7.6 False positives / unintentional taps (safety-critical UX)

A gesture wearable that fires on scratching an itch is useless. Mitigations:

- **Reject class** trained on abundant negatives (typing, grasping, motion).
- **Confidence threshold + hysteresis**: only fire above a tuned confidence; brief
  refractory period after a fire.
- **Sensor fusion gate**: require IMU/piezo tap onset to *coincide* with the sEMG
  classification — a classifier spike with no mechanical knock is rejected.
- **"Armed" states** for destructive actions (e.g. drone): require a
  confirm-gesture or a wake-then-command sequence.
- Track and report **false-activation rate per hour of normal wear** as a first-
  class metric (target in §8).

### 7.7 Continual / online adaptation

- **Lightweight on-device/phone adaptation**: periodically fine-tune the final
  classifier layer on confirmed-correct events (user confirmations/corrections)
  to track electrode drift and day-to-day change.
- Optional quick **re-calibration** (a few reps) offered when confidence trends
  down — the band can detect its own degradation.

---

## 8. Testing & Validation

| Area | Test | Target / acceptance |
|---|---|---|
| **Separability (bench)** | P0 ADS1299 rig: record per-finger sEMG, offline classify | Clear per-finger clusters; offline **>95%** within-session |
| **Per-user accuracy** | Calibrated model, held-out session | **>95% per-finger** leave-one-session-out |
| **Cross-day robustness** | Re-don next day, no re-cal | Quantify drop; **>90%** with online adaptation |
| **Latency** | Timestamp tap onset → host action | **< 150 ms** p95 (target ~100 ms) |
| **False-activation rate** | 1 h+ of normal wear (typing, walking, driving-sim) | **< ~1 false fire / hour** (tune threshold) |
| **Power / battery life** | Measure sleep + active current, model duty cycle | Product: **multi-day**; report mAh/day |
| **Wear comfort & skin safety** | Multi-hour/multi-day wear, patch test | No irritation; medical-grade adhesive; ISO 10993 skin-contact review |
| **EMC / BLE range** | Radiated emissions, link at ~1–3 m | Stable link bonded at usable range; pass regional RF (FCC/CE) |
| **Electrode impedance** | Skin-electrode impedance over wear time | Stays within AFE input range; hydrogel vs dry comparison |

Bench instrumentation: ADS1299 eval board + laptop capture; logic analyzer / scope
for latency and BLE timing; current probe or coulomb counter for power.

---

## 9. Prototyping Roadmap (P0 → P4)

### P0 — Bench sEMG rig (prove per-finger separability)
- **Build:** §4 BOM — ADS1299 eval board + hydrogel/wet electrodes (differential
  pairs) on the volar wrist + IMU + laptop capture. Scripted record of every
  gesture × many reps × **multiple wrist postures**.
- **Goal:** prove the signal *physically separates* the fingers — and quantify
  the thumb/index/pinch vs. ring/pinky gap for real (this sets §7.1's
  strong-vs-gated split).
- **Success:** offline classifier **>95% within-session** on the strong core,
  clean per-finger confusion matrix, documented ring/pinky numbers. If this
  fails, sEMG placement/electrodes are wrong — fix before building anything
  miniature. **Same modality the product ships — nothing here is thrown away.**

### P1 — Early sEMG wristband (live on-device decode)
- **Build:** §4 BOM in a wearable cuff — ADS1299 (or first ADS1292R test) +
  ESP32-S3/nRF + IMU, optional FSR fusion gate, on a soft cuff.
- **Goal:** live, **on-device sEMG** decode of the strong-core gestures; LED/BLE
  per gesture; end-to-end tap → OpenHome/assistant/drone over BLE.
- **Success:** **>90%** strong-core per user with calibration, IMU fusion gating
  false fires, posture robustness holding up. (Same signal path as P0 — this is
  a packaging + live-pipeline step, **not a new modality**.)

### P2 — Miniaturized sEMG thin strip + BLE to phone
- **Build:** nRF54L15 (nRF52805 as the tight baseline) + ADS1292R / MAX30003-class
  AFE + IMU + long thin curved LiPo on a slim flex strip (~5×26 mm), worn as a
  thin translucent volar-wrist strip (~6×28×~1 mm).
- **Goal:** productize the sEMG signal path in the thin-strip form; BLE GATT (§6.6)
  to a phone app.
- **Success:** **>95% per-finger** calibrated; < 150 ms latency; runs untethered
  on battery for a usable session.

### P3 — Translucent over-mold + optional under-watch concealment
- **Build:** the P2 strip sealed in the translucent PU/silicone over-mold with
  in-line hydrogel pads (§5.2); worn on its own or tucked under a watch band;
  optional finger-pad capacitive-confirmation film.
- **Goal:** the actual stealth product — at most a faint translucent strip.
- **Success:** accuracy parity with P2 in the over-mold; strip reads as a faint
  translucent band (or invisible under a watch); multi-day battery.

### P4 — Pilot + model generalization
- **Build:** small user pilot; collect multi-user, multi-day data.
- **Goal:** a strong **pretrained base model** so per-user calibration shrinks to a
  minute; validate false-activation rate in the wild.
- **Success:** short calibration → >95% per-finger across pilot users;
  false-activation under target during real daily wear.

---

## 10. Risks, Open Questions, IP & Regulatory

### Key risks / open questions
- **Electrode-shift & cross-day drift** — the top accuracy risk for sEMG wearables;
  mitigated by between-session training data + online adaptation, but unproven at
  our scale until P4.
- **Printed-electrode skin-contact impedance** over hours/days vs lab hydrogel —
  dry printed electrodes may underperform; hydrogel-on-film is the hedge.
- **Zero-shot cross-user accuracy** — explicitly not solved; calibration is the
  current honest answer.
- **Battery vs invisibility** — 15–30 mAh is the size floor; aggressive duty
  cycling and event-gating are mandatory to hit "days."
- **Ring/pinky separability** — the weakest fingers for wrist sEMG (shared
  tendons + juncturae tendinum). Mitigated by extra channels + per-user cal and
  the strong-vs-gated vocabulary split (§7.1); not assumed solved until P4 data.
- **Wrist-posture sensitivity** — 20–30% drop if trained neutral-only; mitigated
  by multi-posture training + IMU-conditioned decoding (§7.2), unproven at scale
  until P4.
- **Zero-shot vs corpus size** — Meta's ~90% calibration-free result needed
  6,000+ participants; our base model will be smaller, so short per-user
  calibration is the honest near-term answer (§7.5).

### IP / patent angle
- **sEMG finger-ID at the wrist mapped to device/scene control** of a specific
  stack (OpenHome + assistant + drones) — the application/integration wedge.
- **Invisible printed-skin passive electrode interface + hidden-under-watch active
  hub** split architecture — the physical/form-factor wedge (truly chip-less
  visible layer).
- Sensor-fusion false-positive gating (IMU/piezo coincidence with sEMG class).
- Freedom-to-operate review needed vs Meta/CTRL-Labs, Mudra, Doublepoint, TapXR.

### Regulatory & skin-safety
- sEMG here is a **consumer HID input**, not a diagnostic device — keep claims
  non-medical to stay out of medical-device regulation.
- **Skin-contact biocompatibility:** ISO 10993 review for adhesives/electrodes;
  medical-grade adhesive; patch testing in P3/P4.
- **RF compliance:** BLE module must pass **FCC (US) / CE RED (EU)** radiated
  emissions and SAR-relevant checks; use a pre-certified module or certify the
  design.
- **Electrical safety:** fully battery-powered, isolated, low-voltage — but the
  AFE's patient-side protections (current limiting) are good practice for any
  skin-contact biopotential device.

---

## Appendix — Relationship to `ARC_WEARABLE_SPEC.md`

`ARC_WEARABLE_SPEC.md` remains valid for gesture-vocabulary → action mapping and
competitor positioning. **This document supersedes its sensing and form-factor
sections.** Final locked decisions: **(1)** visible layer is a passive, chip-less
clear film on finger pads / volar wrist; **(2)** the one SoC + battery + BLE radio
live in a **thin translucent volar-wrist strip (~6×28×~1 mm)** — electrodes, flex
PCB, and a long thin pouch cell integrated in the strip itself (one small oval
micro-bulge), **not a 15×20×2 mm pod/"hub"** (that earlier framing was a
packaging drift, now retired — see §5.1); the strip is worn flush on the volar
wrist, optionally under a watch band; **(3)** the product runs **one sensing
modality — sEMG — across two form factors** (bench/early high-channel rig →
miniaturized low-channel product), with **FMG/FSR + IMU demoted to an optional
fusion/confirmation gate**, not the per-finger decoder; **(4)** the gesture
vocabulary is scoped to wrist-sEMG separability — thumb/index/pinch strong by
default, ring/pinky calibration-gated. (The earlier "FMG MVP → sEMG product"
modality split in `ARC_WEARABLE_SPEC.md` §2/§4–§6 is **explicitly retracted** —
see the superseded banner there.)
