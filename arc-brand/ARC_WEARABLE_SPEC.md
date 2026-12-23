# Arc — Gesture Wearable: Design & Prototyping Spec

_Subtle, natural thumb-to-finger tap detection to control OpenHome, wake Jarvis, and command the AI drones._

> **⚠️ SUPERSEDED (sensing + form factor):** The authoritative engineering
> document is now **[`ARC_HARDWARE_SPEC.md`](./ARC_HARDWARE_SPEC.md)**. This file
> remains valid for the **gesture vocabulary → action mapping** (§3) and
> **competitor positioning** (§7). Its sensing/form-factor sections below are
> kept for history but are superseded by the locked decisions:
>
> 1. **Visible layer = passive, chip-less clear electronic-skin film** on the
>    **finger pads / volar wrist** — zero active electronics, truly invisible.
> 2. The **one SoC + battery + BLE radio** are **integrated into the thin
>    volar-wrist strip itself** (~6×28×~1 mm laminate; no separate hub or pod —
>    see ARC_HARDWARE_SPEC.md §5). A bare passive sticker still cannot broadcast
>    BLE on its own — RF needs power, which the strip carries.
> 3. **One sensing modality — sEMG — across two form factors** (bench/early
>    high-channel rig → miniaturized low-channel product), *not* an FMG-MVP
>    then sEMG-product modality switch. **The §2/§4–§6 "FMG MVP → sEMG product"
>    framing below is RETRACTED:** FMG and sEMG are different physical signals
>    (mechanical bulge vs. electrical activity) and a model trained on one does
>    not transfer to the other, so proving decode on FMG would throw away the
>    work. **FMG/FSR + IMU are now an optional fusion/confirmation gate**, not
>    the per-finger decoder. Wrist sEMG is literature-proven for per-finger
>    decode (Meta/CTRL-labs Nature 2024: ~90% zero-shot, 16ch@2kHz; academic
>    88–96% calibrated), with **ring/pinky the weakest fingers** — so the
>    vocabulary is scoped: thumb/index/pinch strong, ring/pinky calibration-gated.
>
> The earlier "2 cm wrist cuff" below is refined to a **hidden under-watch hub +
> passive clear skin film** — see `ARC_HARDWARE_SPEC.md` for the exact build,
> BOM, firmware pipeline, ML/training plan, testing, and P0–P4 roadmap.

## 1. Form factor decision

**Chosen: thin wrist cuff (sensor at the wrist, nothing on the fingers).**

Rejected "strips lining each finger" — it works (capacitive contact) but:
- Hardware on every finger = never feels natural; strips peel/shift with sweat.
- Fails when fingers are curled or holding something.
- Lots of traces to route back to a controller.

The wrist is where every serious player landed (Meta Neural Band, Mudra, Doublepoint) precisely because it's invisible. Arc keeps its "electronic skin strip" aesthetic — just worn as a **soft wrist cuff** (~2cm wide), not finger strips.

## 2. Sensing approach — tiered

| Tier | Method | What it reads | Pros | Cons | Use for |
|---|---|---|---|---|---|
| **A (MVP)** | **FMG** (force myography) — pressure sensors around wrist | tendons bulging per finger | cheap, no skin-prep, robust | needs snug fit; per-user calibration | **first prototype** |
| **B (product)** | **sEMG** (surface electromyography) — electrodes | muscle electrical activity driving each finger | gold standard, works hand-in-pocket, pre-tap intent | needs analog front-end (ADS1299), electrode contact, noise handling | **real product** |
| C (assist) | IMU + contact mic/piezo (acoustic tap) | vibration "knock" of a tap | ultra-minimal (one ring/watch) | hard to tell *which* finger | fusion/confirmation signal |

**Plan:** prove the UX on **FMG (Tier A)** fast + cheap, then graduate the signal path to **sEMG (Tier B)** once the gesture set + decode pipeline are proven.

## 3. Gesture vocabulary (MVP = 5 reliable gestures)

Thumb taps to: index / middle / ring / pinky, + a double-tap. Map to:
1. Thumb→index: **wake Jarvis** (listen)
2. Thumb→middle: **OpenHome scene toggle** (e.g. lights)
3. Thumb→ring: **drone: activate / next mode**
4. Thumb→pinky: **cancel / dismiss**
5. Double thumb→index: **confirm**

Expand later: hold-gestures, swipes (thumb slides along a finger), 2-finger combos.

## 4. MVP build (Tier A — FMG wrist cuff + ESP32)

**Target: 5 reliable gestures, ~$40 in parts, BLE to phone/ESP32.**

Parts:
- **ESP32** (or ESP32-S3 for on-device ML) — BLE + ADC + TinyML.
- **4-8x FSR** (force-sensitive resistors, ~$1-2 each) OR a flexible pressure strip, arrayed around the inner cuff over the flexor tendons.
- Voltage dividers → ESP32 ADC pins (use ADS1115 16-bit ADC over I2C if you need more/cleaner channels than ESP32's noisy ADC).
- Soft band: silicone/neoprene strap, Velcro for snug adjustable fit.
- LiPo + TP4056 charger (later; USB-tethered for bench work first).

Pipeline:
1. Sample all FSR channels at ~200-500 Hz.
2. Per tap, you get a multi-channel pressure "fingerprint."
3. Classify: start with simple thresholding/template-match for a demo; then a tiny classifier (k-NN or a small MLP via **Edge Impulse** / TensorFlow Lite Micro) trained on ~50 samples/gesture per user.
4. Gesture ID → BLE notify → phone app / ESP32 action → OpenHome / Jarvis / drone.

Dev loop: stream raw channels over serial → record labeled sessions → train in Edge Impulse → deploy TFLite-Micro model back to ESP32.

## 5. Tier B upgrade (sEMG — the real product)

- Analog front-end: **ADS1299** (8-ch, 24-bit, designed for biopotentials) or TI AFE for EMG.
- Dry electrodes on the cuff inner surface (gold/Ag-AgCl or conductive fabric/graphene).
- Same decode pipeline, richer signal → more gestures, pre-contact intent, works with hand hidden.
- This is the patent-worthy wedge: skin-strip-style dry-electrode cuff + on-device gesture model + native control of YOUR stack.

## 6. Prototyping roadmap

- [ ] **P0 — Breadboard FMG rig:** ESP32 + 4 FSRs taped to a wrist strap, stream to serial. Confirm each thumb→finger tap produces a distinguishable signal. (1 weekend, ~$40)
- [ ] **P1 — Classifier demo:** record data, train Edge Impulse model, run on-device, light an LED per gesture. 5 gestures >90% accuracy.
- [ ] **P2 — BLE + integration:** ESP32 sends gesture IDs over BLE; wire to OpenHome hub (reuse existing `/lights/command` + `/agent` endpoints) and drone activate.
- [ ] **P3 — Soft cuff build:** move off breadboard to a real flexible cuff, LiPo, charging.
- [ ] **P4 — sEMG spike:** ADS1299 eval board, compare signal quality vs FMG, decide product path.

## 7. Prior art / competitors (positioning)
Meta Neural Band (sEMG), Mudra Band (Apple Watch sEMG), Doublepoint/WowMouse (watch IMU taps), TapXR (finger taps). Arc's wedge: soft skin-strip cuff form factor + native control of OpenHome + Jarvis + drones, not a generic HID.
