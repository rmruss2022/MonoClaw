# Arc Thin Strip — Blender Modeling Brief & Handoff

**Purpose:** build a 3D model of the Arc stealth sEMG gesture wearable — a
**translucent thin strip** worn flush on the volar wrist. Source of truth for
every dimension: **`../ARC_HARDWARE_SPEC.md` §5.1 and §5.4** (2026-12-22 geometry).

> **This replaces the retired pod/hub model.** Earlier drafts modeled a
> 15×20×2 mm "hidden wrist hub" (a pod). That was a packaging drift, now retired —
> see spec §5.1. Arc is a **single thin strip (~6 × 28 × ~1 mm)**: electrodes,
> flex PCB, and a long thin pouch cell integrated in the strip itself, one small
> oval micro-bulge over the cell. The old `arc_hub.py` is kept as
> `arc_hub.py.retired` for history; **use `arc_strip.py`.**

> **Handoff note:** the agent has `image_generate` (2D renders) but **no Blender /
> 3D tool**, and the macOS node is currently `pending-reapproval` (agent cannot
> run exec there). Blender **is** installed on the Mac at `/opt/homebrew/bin/blender`.
> So 3D is driven **from the Mac** using the script below. When the node is
> re-approved, the agent can run the headless export directly.

---

## What gets built (ARC_HARDWARE_SPEC.md §5.1 / §5.4)

A thin flexible laminate, **~6 mm wide × ~28 mm long × ~1 mm thick**, lozenge
ends, conforming to the wrist, translucent smoky over-mold. Cross-section
skin-side up:

1. **Skin-side translucent face** — apertures over the electrode pads + charge contacts.
2. **Hydrogel electrode pads** — 2–4 matte pads, differential pairs ≥10 mm apart over the flexors.
3. **Slim flex PCB** (~5 × 26 mm) — full length; SoC (nRF54L15) + AFE (ADS1292R) + IMU (ICM-42688-P) + PMIC + edge antenna.
4. **Long thin curved LiPo pouch** — spread along the strip; raises ONE small oval micro-bulge (~1 mm).
5. **Top translucent face** — seals the laminate; faintly shows the gold traces + chips.

Scene units are millimetres (1 Blender unit = 1 mm) so every number matches spec.

---

## Run the script (on the Mac)

### Blender GUI
1. Open Blender → **Scripting** workspace.
2. **Open** `arc-brand/blender/arc_strip.py`.
3. **Run Script** (▶ or `Alt+P`). The strip appears, framed.
4. For an **exploded cross-section**, set `P["explode_gap"] = 1.2` near the top and re-run.

### Headless (export a file)
```bash
cd ~/<path-to>/MonoClaw/arc-brand/blender

blender --background --python arc_strip.py -- --export /tmp/arc_strip.glb   # view/web
blender --background --python arc_strip.py -- --export /tmp/arc_strip.stl   # print/CAD
blender --background --python arc_strip.py -- --explode 1.2 --export /tmp/arc_strip_exploded.glb
```

All dimensions, the wrist-conform radius, pad count, and the micro-bulge shape
live in the `P` dict at the top of `arc_strip.py` — tweak there and the whole
model updates.

---

## Natural-language prompt (for an AI-Blender / LLM tab)

> Model the "Arc" translucent thin-strip wrist wearable in Blender, scene units
> in millimetres (1 BU = 1 mm). It is a single flexible strip ~6 mm wide (X) ×
> ~28 mm long (Y) × ~1 mm thick (Z), with ~2.5 mm rounded lozenge ends, gently
> bent along Y to conform to a ~55 mm-radius wrist. Build it as a thin laminate:
> (1) a 0.22 mm translucent smoky shell face on the skin side with apertures;
> (2) four ~3.2 mm matte translucent hydrogel electrode pads spaced evenly ≥10 mm
> apart down the underside (differential sEMG pairs); (3) a slim gold flex PCB
> (~5 × 26 mm, 0.18 mm) running the full length carrying four chips — nRF54L15
> (2.4 × 2.2), ADS1292R (4 × 4), ICM-42688-P (3 × 2.5), PMIC (1.6 × 1.6) — plus a
> meandering antenna trace along one edge; (4) a long thin curved LiPo pouch
> (~4 × 14 × 0.9 mm) laid along the strip, raising ONE small smooth oval dome
> (~10 × 4.5 mm footprint, ~1 mm tall) in the top face; (5) a 0.22 mm translucent
> top shell face that faintly shows the traces and chips. Material: smoky
> translucent silicone/PU for the shell, gold-green for the PCB, metallic grey for
> the cell, soft matte grey hydrogel pads. Keep these exact dimensions — they come
> from the Arc hardware spec §5.1/§5.4. This is a thin strip, NOT a pod.

---

## Design anchors (do not drift back to a pod)

| Item | Value | Spec ref |
|---|---|---|
| Strip envelope | ~6 × 28 × ~1 mm | §5.1 |
| Flex PCB | ~5 × 26 mm | §5.1 |
| Electrode pads | 2–4 matte hydrogel, ≥10 mm apart, differential | §5.4 |
| Battery | long thin curved LiPo pouch, spread along strip | §5.1 |
| Bulge | ONE small oval micro-bulge ~1 mm | §5.1 |
| SoC (product) | nRF54L15 — WLCSP ~2.4 × 2.2 mm, M33+FPU | §5.1 |
| AFE | ADS1292R (VQFN 4×4) or MAX30003 (WLP 2.74×2.90) | §5.1 |
| IMU | ICM-42688-P | §5.1 |
| Shell | translucent smoky PU/silicone over-mold | §5.1 |
| Thickness driver | battery, spread thin (not a block) | §5.1 |
| Worn | flush on volar wrist, optionally under a watch band | §5.3 |

---

## The model — turn it over

Conformed build, 13 parts, 28 × 6 mm × ~1 mm thick (rising to ~2 mm only at the
oval pouch-cell micro-bulge), as specified. Drag to rotate; the exploded view
below separates the stack so the shell, pads, flex PCB, chips and cell can be
read apart.

```model
arc_strip.glb | Arc thin strip — conformed to a 55 mm wrist radius
```

```model
arc_strip_exploded.glb | Exploded stack — shell / hydrogel pads / flex PCB / chips / LiPo
```

### Turntable

```video
arc-strip-turntable.mp4 | 360 degrees, 72 frames at 24 fps, EEVEE + studio HDRI
```

The animation rotates the SUBJECT inside fixed lights, not a camera around it —
orbiting the camera makes the translucent shell's transmission flicker frame to
frame. Three stills from the same pass:

![Arc strip, three-quarter](/atlas/render/arc-strip-turn-a.png)
![Arc strip, side](/atlas/render/arc-strip-turn-b.png)
![Arc strip, reverse](/atlas/render/arc-strip-turn-c.png)

The saved `.blend` and the PNG sequence live beside the exports in
`arc-blender-run/`.

### Materials

Rebuilt 2026-12-22. Two of the originals were physically impossible and that is
most of why earlier renders read as grey putty: a polyimide flex PCB at
`metallic 0.3` and a battery pouch at `0.6` are **half-metals**, which do not
exist. Metalness is a switch, not a dial — a surface is a conductor or it is
not, and a value between makes the shader split the difference and produce
something that looks like neither.

| Part | Base | Metal | Rough | IOR | Note |
|---|---|---|---|---|---|
| shell | 0.42 0.46 0.50 | 0 | 0.16 | 1.43 | transmission 0.93, cast silicone |
| flex PCB | 0.52 0.28 0.05 | **0** | 0.34 | 1.55 | polyimide amber, solder-mask coat |
| LiPo pouch | 0.80 0.81 0.84 | **1** | 0.30 | — | aluminium laminate |
| hydrogel | 0.74 0.80 0.82 | 0 | 0.22 | 1.35 | transmission 0.78, mostly water |
| chip | 0.035 | 0 | 0.36 | — | moulded epoxy |

Lit by a CC0 Poly Haven studio HDRI rather than a flat colour: a translucent
shell and an aluminium pouch are both defined by what they REFLECT, and against
a constant background there is nothing to reflect no matter how good the BSDF
values are.

> [!NOTE]
> `blend_method='BLEND'` was switching OFF the very transmission it looked like
> it enabled. Under EEVEE Next it sets `surface_render_method` to `BLENDED`,
> and raytraced refraction is only evaluated in `DITHERED` — so the shell
> rendered opaque while reporting `Transmission Weight 0.93`. Every value
> correct, none of them used.

> [!NOTE]
> Two things bit the first render attempt and are worth not repeating. This
> Blender reports its engines as `('BLENDER_EEVEE',)` — there is no
> `BLENDER_EEVEE_NEXT`, so assigning that name raises and a bare `except`
> falls through to Cycles. And the scene is in MILLIMETRES: area-light watts
> fall off with distance squared, so 4000 W at ~65 units is visually black.
> The working value was found by rendering single frames and measuring the
> histogram, not by eye.

> [!NOTE]
> **Fixed 2026-12-22.** The strip used to read as a pinched bowtie at its
> midpoint. `conform_to_wrist` was a `SIMPLE_DEFORM` 'BEND' modifier, which
> bends about each OBJECT'S OWN ORIGIN — so thirteen parts at thirteen
> different offsets each got a different bend centre, and the ones away from
> the origin sheared rather than curved. It now maps every vertex onto the
> wrist cylinder directly in world space, so all parts share one axis and the
> result cannot twist. Checked against the closed form rather than by eye: the
> dip measures **1.77 mm** against a predicted sagitta of
> `R(1 - cos(L/2R)) = 1.77 mm`, and every vertex sits 0–2.00 mm off the
> cylinder, which is exactly the part thickness.
>
> Applied to mesh data, not left as a modifier: the glTF exporter would have
> had to evaluate it, and a modifier that silently fails to export is how the
> web viewer and the render end up disagreeing.

The exploded view is deliberately **not** conformed — a stack is easier to read
flat, so `conform_to_wrist` is skipped when the explode gap is non-zero.

## Next steps once modeled

- ~~Export GLB, drop a turntable/exploded render back into `../renders/`.~~
  Done 2026-12-22: GLB, conformed STL and exploded GLB exported; turntable
  rendered; both GLBs served to this page from `/atlas/model/`.
- ~~When the Mac node is re-approved, the agent can run the headless export +
  render step directly.~~ Node approved 2026-12-22.
- Fix the midpoint fold in `conform_to_wrist` and re-export.
