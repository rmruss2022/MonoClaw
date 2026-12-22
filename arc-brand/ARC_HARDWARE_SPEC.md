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
- All active electronics — **one tiny SoC, one battery, one BLE radio** — hide in
  a small module worn **under a watch / inside a band / in a slim volar-wrist
  pod**.
- Arc talks to a phone, an ESP32, or an OpenHome hub over **Bluetooth Low Energy
  (BLE)**.

Everything in this document anchors to that goal: **high-accuracy per-finger tap
discrimination with maximum physical invisibility and a tap-to-action latency
low enough to feel instant (< ~150 ms).**

### Why the architecture is split (honest engineering reasoning)

A single chip-less skin sticker that *broadcasts BLE by itself* is **not
reality today**. RF transmission requires a power source and an oscillator;
a purely passive printed film cannot generate, modulate, and radiate a 2.4 GHz
BLE carrier on its own. (Battery-free RF *backscatter* exists in research, but it
needs an external powered interrogator and does not produce standards-compliant
BLE advertising from a bare sticker.)

Therefore the design is honestly split:

- **Passive skin layer** = electrodes + traces only. Truly invisible, nothing to
  see, nothing to power.
- **Hidden wrist hub** = the one place with silicon and a battery, deliberately
  tucked under a watch where a small module is socially invisible.

This is the same architectural truth every serious player converged on, and it is
the correct, non-hand-wavy answer.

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
  │   HIDDEN WRIST HUB  (under a watch — the ONLY active module)           │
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
hidden wrist hub. The hub emits only a tiny semantic result over BLE (a gesture
class + confidence), never raw signal in production — which keeps the BLE duty
cycle (and therefore battery) tiny.

---

## 3. Sensing Approach & Decision

Three sensing methods are on the table. The decision is **tiered on purpose**:
prove the UX cheaply, then graduate the signal path to the method that actually
separates adjacent fingers.

| Tier | Method | Physical signal | Separates *which* finger? | Cost / platform | Role |
|---|---|---|---|---|---|
| **A — MVP** | **FMG** (force myography) via FSRs around the wrist + **IMU** | tendon bulge (pressure) + tap vibration | *Weakly.* Great at "a tap happened"; adjacent fingers (ring vs middle) blur. | ~$40, ESP32-class | Fast UX proof, live tap-decode demo |
| **B — Product** | **sEMG** (surface electromyography) over the volar-wrist flexor tendons | motor-unit electrical activity of each finger's flexor | **Yes** — the real per-finger discriminator, pre-/at-contact | miniaturized AFE + nRF52805 | **The actual product core** |
| **C — Augment** | contact **piezo/acoustic** + **capacitive** pad-to-pad coupling | mechanical "knock" + contact event | No (confirmation only) | pennies | Sensor fusion: validate tap timing, reject false positives |

### Why sEMG is the product core

Thumb-to-finger taps are driven by distinct motor units in the forearm flexor
compartment. Those signals are **readable at the volar wrist before and during
contact**, and they differ per finger. This is exactly the
**Meta Neural Band / CTRL-Labs** approach, which has been **publicly
demonstrated distinguishing individual finger taps and even sub-millimeter micro
movements** from a wrist band. It is the only one of the three methods proven to
cleanly separate index vs middle vs ring vs pinky with hand-in-pocket operation.

FMG is honest about its ceiling: it reads the *mechanical* consequence of the
tap (tendon bulge). That's robust and cheap and perfect for proving "a tap
happened + a handful of gestures," but adjacent-finger separation is physically
harder because neighboring tendons bulge in overlapping regions. We use it to
move fast, not as the endgame.

### Honest accuracy expectations

- **FMG MVP:** ~**85–92%** on 4–5 well-separated gestures per user *with a snug
  fit and per-user calibration*; degrades on adjacent-finger pairs and with cuff
  shift.
- **sEMG product:** **>95% per-finger** is a realistic, literature-supported
  target **with per-user calibration and good electrode contact**; without
  calibration (cold, pretrained-only) expect meaningfully lower until the model
  adapts. We do **not** claim >95% zero-shot across arbitrary users/electrode
  placements — that is the hard part and the honest risk.

### Best sensing location — decided

**Volar (underside) wrist, over the flexor tendons.** This is where the finger
flexor signals are strongest and most separable, and it is the location that
hides cleanly under a watch band. (This replaces any earlier "strip lining each
finger" idea for the *sensing* path; finger-pad film survives only as an
optional capacitive-confirmation layer, not the primary discriminator.)

---

## 4. Hardware Design — MVP Build (Tier A: FMG + IMU, ESP32)

**Target:** 5 reliable gestures, **~$40** in parts, BLE to phone/ESP32, live
tap-decode. This is a bench/wristband rig, not the invisible product.

### 4.1 Bill of Materials (MVP)

| Component | Part number | Qty | Approx unit cost | Image | Purpose |
|---|---|---|---|---|---|
| MCU + BLE + ADC + TinyML | **ESP32-S3** (e.g. DevKitC-1) | 1 | $8–12 | ![pcb](renders/arc-part-pcb.jpg) | Sampling, on-device classifier, BLE |
| Force sensor | **FSR402** (Interlink) force-sensitive resistor | 4–8 | ~$7.10–$9.50 ea (qty 1); ~$5.40 ea (qty 100) — DigiKey PN 30-81794 | ![electrodes](renders/arc-part-electrodes-hydrogel.jpg) | Per-channel tendon-bulge pressure over flexors. Ø18.3 mm, 0.2–20 N range (calibratable to ~100 N), >10 MΩ unloaded → ~1 kΩ loaded |
| External ADC (clean channels) | **ADS1115** 16-bit I²C ADC | 1 | $3–5 | — | Cleaner multi-channel reads than ESP32's noisy SAR ADC |
| IMU | **MPU-6050** or **ICM-42688-P** | 1 | $2–6 | — | Tap-vibration confirmation, motion artifact rejection |
| Battery (later; USB-tethered for bench) | LiPo 150–400 mAh + **TP4056** charger | 1 | $4 | ![lipo](renders/arc-part-battery-lipo.jpg) | Untethered wristband runtime for demo |
| Strap | neoprene/silicone cuff, hook-and-loop | 1 | $3 | — | Snug adjustable fit (FMG needs snug contact) |
| Passives | 10 kΩ divider resistors, wiring, headers | — | $2 | — | FSR voltage dividers → ADC |

**Total: ~$35–45** depending on FSR count. Matches the stated ~$40 MVP target.

### 4.2 Wiring / wearable form

- Each **FSR402** forms the lower leg of a voltage divider (FSR + fixed 10 kΩ) →
  analog input of the **ADS1115** (4 single-ended channels; chain two ADS1115 at
  different I²C addresses for 8 channels if needed). I²C → ESP32-S3.
- **IMU** on I²C/SPI, mounted rigidly in the hub so it sees the tap "knock."
- **ESP32-S3** + LiPo + TP4056 in a small 3D-printed hub pod on the wristband.
- Soft cuff ~2 cm wide; FSRs arrayed on the **inner surface against the volar
  wrist**, spaced across the flexor compartment.

### 4.3 FSR placement over the flexor tendons (volar wrist)

```
   Volar wrist, looking down at the inner forearm (distal → proximal):

        radial (thumb) side                         ulnar (pinky) side
   ┌───────────────────────────────────────────────────────────────┐
   │  [FSR1]      [FSR2]      [FSR3]      [FSR4]      [FSR5]  [FSR6]  │  ← row ~2–3 cm
   │  FPL/FDP     FDP-II      FDP-III     FDP-IV      FDS     FCU     │     proximal to
   │  (thumb/idx) (index)     (middle)    (ring)      (pinky) edge    │     wrist crease
   └───────────────────────────────────────────────────────────────┘
   FDP = flexor digitorum profundus, FDS = flexor digitorum superficialis,
   FPL = flexor pollicis longus, FCU = flexor carpi ulnaris (landmark).
```

The point is **spatial coverage**: more channels across the flexor band give the
classifier a better pressure "fingerprint" per finger. 6 FSRs is a good MVP
count; 4 is the cheap floor.

### 4.4 Power budget (MVP)

MVP is not the stealth target, so power is relaxed:

- ESP32-S3 active (sampling + BLE advertising): ~**40–80 mA**.
- With a 300 mAh LiPo and naive always-on sampling: **~4–7 h**.
- With light-sleep between tap bursts + connection-oriented BLE: **a full day** is
  achievable, but battery life is *not* an MVP acceptance criterion — the MVP
  exists to prove decode, not runtime.

---

## 5. Hardware Design — Product Build (Tier B: miniaturized sEMG, hidden hub)

**Target:** invisible skin electrodes + a hidden wrist hub under a watch, days of
battery life, >95% per-finger with calibration.

### 5.1 The hidden wrist hub

Realistic envelope: **~15 × 20 × 2 mm** — smaller and flatter than an AirTag,
hides under a watch body or inside a band. **The battery, not the chip, is the
size-limiting part.**

| Block | Part | Image | Notes |
|---|---|---|---|
| **SoC (baseline)** | **Nordic nRF52805** — Cortex-**M4 (no FPU)** @ 64 MHz, BLE 5.0/5.2/5.3, WLCSP28 **2.48 × 2.46 mm**, 192 KB flash / 24 KB RAM, 10 GPIO | ![nRF52805](renders/arc-part-soc-nrf52805.jpg) | Small, cheap baseline. One die does AFE readout control (SPI), DSP, on-device classification, and BLE. **Caveat:** no hardware FPU and only 24 KB RAM — tight for real-time EMG filtering + classification + dual-bank FOTA. Good for a minimal fixed-feature build, marginal for serious on-device ML. |
| **SoC (recommended for product)** | **Nordic nRF54L15** — Cortex-**M33 @ 128 MHz with FPU/TrustZone** + RISC-V coprocessor, 256 KB RAM / 1.52 MB NVM, BLE 5.4/6.0 (Channel Sounding, LE Audio), WLCSP **2.4 × 2.2 mm**, up to 32 GPIO, ~20 µA/MHz | ![nRF54L15 (placeholder: nRF52805 render)](renders/arc-part-soc-nrf52805.jpg)<br>*placeholder render* | **Now the preferred primary, not just an alternate.** ~3.5× compute (503 vs 144 CoreMark), 10× RAM, hardware FPU for on-device EMG DSP/TinyML, secure-boot for biometric data, and it's *physically smaller* than the nRF52805 while breaking out more I/O. Better fit for a multi-sensor health wearable in every dimension that matters here. |
| SoC alternate | **Renesas/Dialog DA1469x** (Cortex-M33 + large RAM, strong for on-device ML) | — | Fallback if nRF54L15 supply/tooling is a problem; more RAM than the nRF52805 for ML headroom. |
| **Biopotential AFE (wearable)** | **TI ADS1292R** (2-ch, 24-bit, ~335 µW/ch, 32-pin TQFP 5×5 mm or VQFN 4×4 mm) *or* **Analog Devices MAX30003** (1-ch, 24-bit, 30-bump WLP **2.74 × 2.90 mm**) | — | Shrunk-down from the bench rig; 2–4 channels is enough once electrode placement is dialed in. MAX30003 wins on footprint (WLP vs QFN); ADS1292R wins on second channel + respiration-impedance circuit. |
| **AFE (bench/characterization only)** | **TI ADS1299** — 24-bit, 8-ch, low-noise, the research gold standard | — | Used on the P0 rig to prove separability with max channels/SNR; not in the shipping wearable. |
| **IMU** | ICM-42688-P (or similar low-power IMU) | — | Tap-vibration confirmation + motion-artifact gating. |
| **Battery** | thin/curved **LiPo ~15–30 mAh** | ![lipo](renders/arc-part-battery-lipo.jpg) | Sized for intermittent tap+BLE duty cycle; deep sleep between taps → days of life. |
| **PCB** | flex board (~12 × 16 mm) | ![pcb](renders/arc-part-pcb.jpg) | Carries SoC + AFE + IMU + PMIC; curved to conform to the wrist. |
| **PMIC / charge** | tiny Li charger + LDO/buck | — | Wireless or pogo-pin charge contacts under the watch. |

**Key components (reference imagery):**

**SoC — Nordic nRF52805** (WLCSP28, 2.48 × 2.46 mm). The small-cheap baseline brain: AFE control, DSP, on-device classification, and BLE on one die. Smaller than a grain of rice — but no hardware FPU and only 24 KB RAM. For the shipping product, the **nRF54L15** (2.4 × 2.2 mm, M33+FPU, 256 KB RAM) is the recommended upgrade.

![nRF52805 SoC on a fingertip for scale](/atlas/img/l/d_544eb16a97e90b.webp)

**Battery — curved LiPo ~15–30 mAh.** This pouch cell is the *thickness-limiting* part of the hub, not the chip. Red/black leads to the PMIC.

![Thin curved LiPo pouch cell with leads](/atlas/img/l/d_f106991efd2d61.webp)

**PCB — flex board (~12 × 16 mm).** Carries the SoC, AFE, IMU, and passives; GND/3V3 rails and pad contacts for the electrode flex tail. Curved to conform to the wrist.

![Miniature flexible PCB with SoC and contact pads](/atlas/img/l/d_f5fd697eeb25e8.webp)

**Electrodes — hydrogel contact pads (~4 mm).** Low-impedance skin contact over the flexor tendons; carried on the skin-side of the hub / film tail.

![Hydrogel bio-electrode contact pads on clear backing](/atlas/img/l/d_539499c55aac96.webp)

### 5.2 Printed invisible-skin materials

| Layer | Material | Image | Purpose |
|---|---|---|---|
| Substrate | clear stretchable **TPU** or **PET** film | ![e-skin film](renders/arc-skin-film-traces.jpg) | Conformal, near-invisible, skin-compliant |
| Traces | screen/inkjet-printed **silver**, **graphene**, or **liquid-metal (EGaIn)** | ![traces](renders/arc-skin-film-traces.jpg) | Passive conductors; EGaIn stays conductive under stretch |
| Electrode contact | **hydrogel** (or dry Ag/AgCl) pads | ![electrodes](renders/arc-part-electrodes-hydrogel.jpg) | Low-impedance skin contact for sEMG |
| Adhesive | medical-grade skin adhesive | — | Days of wear, low irritation |

**The invisible skin layer in practice** — a clear conforming film on the volar wrist/palm with hairline printed traces routing to the hub. From any normal distance it reads as skin.

![Transparent e-skin film with hairline traces running to a wrist module](/atlas/img/l/d_ff167e7f9d85c4.webp)

### 5.3 How it hides under a watch

- sEMG electrode array printed on the **volar-wrist film**; the film's short flex
  tail routes under the watch band to the hub.
- Hub (15×20×2 mm) sits on the **underside of a watch case or inside the strap**,
  against the volar wrist — exactly over the flexor tendons.
- From the outside: a normal watch. The only "extra" is a clear film that reads
  as skin. Optional finger-pad capacitive film is likewise clear and chip-less.

**On the wrist (assembled, worn):** the hub is a dark matte lozenge tucked under the watch band against the volar wrist. Nothing reads as "extra hardware."

![Arc hub tucked under a smartwatch band on the wrist](/atlas/img/l/d_9d27e35e9b3140.webp)

### 5.4 Assembly — how it goes together

The hub is a five-layer stack. Build order, skin-side up:

1. **Bottom skin-side shell** — carries the electrode-pad apertures and charge contacts; sits against the wrist.
2. **Electrode pads** — hydrogel contacts seat into the shell apertures, over the flexor tendons.
3. **Battery** — curved LiPo laid flat; the thickness driver of the whole module.
4. **PCB** — flex board (SoC + AFE + IMU + PMIC) stacked above the battery, electrode flex tail soldered to its pads.
5. **Top shell** — domed matte lid; seals the module and faces away from the skin, under the watch.

The skin film's flex tail routes out of the shell seam, under the watch band, to the finger-pad/wrist electrode array.

![Exploded view of the Arc hub: top shell, PCB, battery, electrode pads, bottom skin-side shell](/atlas/img/l/d_d6a0fa722ffd39.webp)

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
NN. For FMG, the per-channel peak/area pressure fingerprint is the primary
feature.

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

### 7.1 Gesture classes

Core set (MVP = 5 reliable classes) plus an explicit reject class:

| ID | Gesture | Default action |
|---|---|---|
| 0 | **(no-gesture / reject)** | — (critical: see §7.6) |
| 1 | thumb → **index** | wake assistant (listen) |
| 2 | thumb → **middle** | OpenHome scene toggle |
| 3 | thumb → **ring** | drone: activate / next mode |
| 4 | thumb → **pinky** | cancel / dismiss |
| 5 | **double** thumb→index | confirm |

Expansion later: holds, thumb-slide swipes along a finger, 2-finger combos.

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
- **Build:** ADS1299 eval board + wet/hydrogel electrodes on the volar wrist +
  laptop capture. Scripted record of all 5 gestures × many reps.
- **Goal:** prove the signal *physically separates* index/middle/ring/pinky.
- **Success:** offline classifier **>95% within-session**, clean per-finger
  confusion matrix. If this fails, sEMG placement/electrodes are wrong — fix
  before building anything miniature.

### P1 — FMG + IMU ESP32 wristband MVP (live tap-decode)
- **Build:** §4 BOM — ESP32-S3 + FSR array + IMU on a soft cuff, ~$40.
- **Goal:** live, on-device decode of 5 gestures; LED/BLE per gesture.
- **Success:** **>90%** on 5 gestures per user with calibration; end-to-end tap →
  OpenHome/assistant/drone action working over BLE.

### P2 — Miniaturized sEMG wrist module + BLE to phone
- **Build:** nRF52805 + ADS1292/1293-class AFE + IMU + small LiPo on a custom PCB,
  worn as a volar-wrist pod.
- **Goal:** productize the sEMG signal path in a wearable form; BLE GATT (§6.6) to
  a phone app.
- **Success:** **>95% per-finger** calibrated; < 150 ms latency; runs untethered
  on battery for a usable session.

### P3 — Printed invisible skin + hidden-under-watch integration
- **Build:** printed clear-film electrode array (§5.2) bonded to the hub; hub tucked
  under a watch; optional finger-pad capacitive-confirmation film.
- **Goal:** the actual stealth product — nothing visible but a clear film.
- **Success:** accuracy parity with P2 using printed electrodes; module invisible
  under a watch; multi-day battery.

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
- **FMG adjacent-finger ambiguity** — accepted MVP limitation, not a product
  limitation.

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
live in a hidden wrist hub under a watch; **(3)** sEMG over the volar-wrist flexor
tendons is the product-grade per-finger discriminator, with FMG+IMU as the cheap
MVP and acoustic/capacitive as fusion-confirmation signals.
