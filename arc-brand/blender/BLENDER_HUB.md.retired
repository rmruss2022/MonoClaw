# Arc Hub — Blender Modeling Brief & Handoff

**Purpose:** build a 3D model of the Arc stealth gesture-wearable **hidden wrist
hub** (the §5.4 five-layer stack) in Blender, driven from Matthew's Mac.
Source of truth for every dimension: **`../ARC_HARDWARE_SPEC.md` §5.1 and §5.4.**

> **Why this exists / handoff note:** Aura (the agent) has `image_generate` (2D
> renders) but **no Blender / 3D tool**, and the macOS node is currently
> `pending-reapproval` (agent cannot run exec there). Blender **is** installed on
> the Mac at `/opt/homebrew/bin/blender`. So 3D is driven **from the Mac** using
> the script below. When the node is re-approved, the agent can run the headless
> export directly.

---

## What gets built (ARC_HARDWARE_SPEC.md §5.4)

Five-layer stack, skin-side up, in a **15 × 20 × 2 mm** rounded lozenge that
conforms to the wrist:

1. **Bottom skin-side shell** — electrode-pad apertures + charge contacts; faces the wrist.
2. **Electrode pads** — hydrogel contacts (~4 mm) in a differential ring over the flexors.
3. **Battery** — curved LiPo (~0.9 mm, the thickness driver).
4. **Flex PCB** (~12 × 16 mm) — carries **SoC (nRF54L15)**, **AFE (ADS1292R)**, **IMU (ICM-42688-P)**, **PMIC**.
5. **Top shell** — domed matte lid; faces away from the skin, under the watch.

Plus the **flex tail** exiting the seam toward the invisible skin film (§5.3).
Scene units are millimetres (1 Blender unit = 1 mm) so every number matches spec.

---

## Option A — reproducible `bpy` script (recommended)

The script `arc_hub.py` in this folder builds the whole stack parametrically.

### Run in Blender GUI (on the Mac)
1. Open Blender → **Scripting** workspace.
2. **Open** `arc-brand/blender/arc_hub.py`.
3. **Run Script** (▶ or `Alt+P`). The hub appears, framed in the viewport.
4. For an **exploded view**, edit `P["explode_gap"]` near the top (e.g. `1.5`) and re-run.

### Run headless (export a file)
```bash
cd ~/<path-to>/MonoClaw/arc-brand/blender      # wherever the repo is on the Mac

# GLB (great for quick viewing / web / Quick Look-ish tools)
blender --background --python arc_hub.py -- --export /tmp/arc_hub.glb

# STL (for 3D-print / CAD handoff)
blender --background --python arc_hub.py -- --export /tmp/arc_hub.stl

# Exploded assembly diagram, 1.5 mm gaps
blender --background --python arc_hub.py -- --explode 1.5 --export /tmp/arc_hub_exploded.glb
```

All layer thicknesses, footprints, and the wrist-conform radius live in the `P`
dict at the top of the script — tweak there and the whole model updates.

---

## Option B — natural-language prompt (for an AI-Blender / LLM tab)

Paste this into the Blender AI/assistant tab if you'd rather drive it by prompt
than run the script:

> Model the "Arc" hidden wrist hub as a five-layer stack in Blender, scene units
> in millimetres (1 BU = 1 mm). Overall envelope: a 15 mm (X, across the wrist) ×
> 20 mm (Y, along the forearm) × 2 mm (Z) rounded lozenge with ~2.5 mm corner
> radius, gently bowed along Y to conform to a ~55 mm-radius wrist. Build it
> skin-side up: (1) a 0.35 mm bottom shell against the wrist with apertures for
> electrode pads; (2) five ~4 mm hydrogel electrode cylinders in a ring over the
> apertures; (3) a 0.9 mm curved LiPo pouch (the thickness driver), slightly
> smaller than the shell; (4) a 0.25 mm flex PCB (~12 × 16 mm) carrying four
> chips — an nRF54L15 SoC (2.4 × 2.2 mm), an ADS1292R AFE (4 × 4 mm), an
> ICM-42688-P IMU (2.5 × 3 mm), and a small PMIC (1.6 × 1.6 mm); (5) a 0.4 mm
> domed matte top shell facing away from the skin. Add a 4 × 10 × 0.2 mm flex tail
> exiting the proximal (-Y) seam toward a skin film. Materials: matte near-black
> shells, translucent pale-grey hydrogel, metallic gold-grey battery, green flex
> PCB, dark silicon chips. Keep everything to these exact dimensions — they come
> from the Arc hardware spec §5.1/§5.4.

---

## Design anchors (do not drift from these)

| Item | Value | Spec ref |
|---|---|---|
| Hub envelope | 15 × 20 × 2 mm | §5.1 |
| Flex PCB | ~12 × 16 mm | §5.1 |
| Electrode pads | ~4 mm hydrogel, differential ring | §3, §5.4 |
| SoC (product) | nRF54L15 — WLCSP ~2.4 × 2.2 mm, M33+FPU | §5.1 |
| SoC (baseline) | nRF52805 — WLCSP28 2.48 × 2.46 mm | §5.1 |
| AFE | ADS1292R (VQFN 4×4) or MAX30003 (WLP 2.74×2.90) | §5.1 |
| IMU | ICM-42688-P | §5.1 |
| Thickness driver | battery, not the chip | §5.1 |
| Context | sits on volar wrist, hidden under a watch | §5.3 |

---

## Next steps once modeled

- Export GLB, drop a turntable/exploded render back into `../renders/` to
  replace the current 2D `arc-hub-assembled.jpg` / `arc-hub-exploded.jpg`
  placeholders referenced in `ARC_HARDWARE_SPEC.md` §5.1 / §5.4.
- When the Mac node is re-approved, the agent can run the headless export +
  render step directly and commit the result.
