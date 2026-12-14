# Lumen / Realized — Image Documentation Log

This is the **canonical archive** of every image associated with the Lumen project —
both images Matthew sends (screenshots, design references, spec sheets, feedback frames)
and images Builder generates. These are not throwaway; they are **design documentation**.

## Why this exists

Images sent over chat land in hashed CLI staging dirs (`.openclaw-cli-images/`,
`media/inbound/`) with opaque filenames and no index. Those dirs are ephemeral and
un-searchable. This folder is the durable, named, committed record.

## Rules

1. **Every project image gets logged here** — user-sent and Builder-generated alike.
2. **Rename on copy** using the convention: `YYYY-MM-DD_<feature>_<version-or-tag>_<short-desc>.<ext>`
   - e.g. `2026-12-13_arch-passage_v184_final-frame.jpg`
3. **User-sent** → `user-sent/`.  **Builder-generated** → `generated/`.
4. **Add a row to the table below** with date, file, who sent it, and what it shows / why it matters.
5. Commit alongside the related `server.py` ship when relevant.
6. Make copied files group/world readable (`chmod 644`) — CLI cache originals are `600`.

## Directory layout

```
docs/images/
  IMAGE-LOG.md        <- this index
  user-sent/          <- screenshots, spec sheets, feedback frames from Matthew
  generated/          <- images Builder produced (image_generate, renders, etc.)
```

## Log

| Date | File | Source | Feature / Version | What it shows & why it matters |
|------|------|--------|-------------------|--------------------------------|
| 2026-12-12 | `user-sent/2026-12-12_ghost-dog_spec-sheet_design1-claymation.jpg` | Matthew | ghost-dog / spec | **THE canonical design reference.** "THREE.JS WEBGL 3D MODEL SPECIFICATION — GHOST DOG COMPANION, DESIGN 1 (CLAYMATION STYLE)." Perspective/front/side/back/wireframe views + PBR material callouts: matte white clay base, hand-sculpted roughness, emissive blue eyes & vapor, ghostly translucent tail (alpha/transmission), collar + round tag, subtle contact shadow. This drove the v180 `_makeClayDog` rebuild. |
| 2026-12-12 | `user-sent/2026-12-12_arch-passage_v182_tail-lingering-bug.jpg` | Matthew | arch-passage / v182 | Final-frame screenshot showing the lingering faint blue vapor-tail glow at the arch foot after the dog had gone. Feedback: "the tail didn't go to 0 opacity i can still see it." Drove the v183 fix (snap opacity to 0 when `f<0.04`, `group.visible=false`, divisor 1.8→2.4). |
| 2026-12-13 | `user-sent/2026-12-13_arch-passage_v184_final-frame.jpg` | Matthew | arch-passage / v184 | Final frame of the post-meditation arch cinematic: glowing arch, ghost footprints trailing through, Continue CTA. Dog fully dissolved on the far side (fade-to-0 confirmed). Sent while establishing this image-logging convention. |

| 2026-12-14 | `generated/2026-12-14_arch_render-check_fog-false.png` | Builder | arch-passage / white-fix | Verified render after the real gray fix: `fog:false` on the arch material exempts it from the near-black scene FogExp2 that had been blending the distant arch toward gray (tone mapping was a red herring). Arch now reads clean bright white; clay form preserved via portal glow + soft lighting; footprints trail in. |

| 2026-12-14 | `user-sent/2026-12-14_arch-passage_target_white-plaster-reference.jpg` | Matthew | arch-passage / target | Reference photo to match exactly: a tall narrow matte white-plaster gothic horseshoe arch, front-lit with real surface texture, silhouetted against a soft luminous haze doorway that fills the opening and pools at the base, pure black background, single bright star just above the apex, straight-on front camera. |
| 2026-12-14 | `generated/2026-12-14_arch-passage_v9_reference-match-final.png` | Builder | arch-passage / v9 | Final reference-match render. Reshaped geometry to a tall narrow rounded gothic horseshoe (vertical near-parallel legs, wide rounded crown, apex y=8.3); even frontal matte-plaster lighting (balanced key/fill, reduced surface bumps so it reads as plaster not ribbed glass); strong luminous haze doorway (brighter radial gradient + additive core + floor pool) filling and surrounding the opening; star at the apex; clean base (motes + footprint trail suppressed to near-invisible). Closely matches the reference composition, shape, lighting, and mood. |

| 2026-12-14 | `generated/2026-12-14_arch-passage_v11_reference-match-tall-slim.png` | Builder | arch-passage / v11 | Refined reference match after Matthew re-sent the target. Made the arch TALL & SLIM: slender tube (radius 0.44), slender legs holding ~±1.05 nearly vertical up to ~y=7 so the doorway stays tall and open, fuller ROUNDED crown (apex y=9.05, widened shoulders so the top no longer pinches to a point), feet flare only at the base. Raised camera/haze/star to suit. Faithful match to the reference silhouette, proportions, matte front lighting, luminous haze doorway, apex star, and mood. |

| 2026-12-14 | `generated/2026-12-14_arch-passage_iso-view.png` | Builder | arch-passage / iso | Camera changed from straight-on to ISO (`cam.position.set(8.6,4.4,16.4); lookAt(0,1.5,-5.0)`) per Matthew ("make it more of an iso view"). Arch now reads with depth: ground plate in perspective, nearer right leg, star above apex, luminous portal behind. REFSHAPE14 texture/lighting unchanged (user-approved). Footprints trail from the dog's down-left entry. |
| 2026-12-14 | `generated/2026-12-14_arch-dog_v2_plume-tail-iso.png` | Builder | arch-dog / v2 | Rebuilt the spirit dog's tail (DOGTAIL-ISO-2) after Matthew: "make the dog better still that tail is whack." Replaced the old thin backward wisp with a full happy PLUME: Catmull-Rom clay tube sweeping up off the haunch and curling up-and-forward over the back (husky/shiba carriage), fat at the root (radius 0.23, taper pow 0.7) feathering to a glowing blue tip. Isolated inspector render (left-rear 3/4 view) to verify. |
| 2026-12-14 | `generated/2026-12-14_arch-passage_v8_bright-floppy-pup-flame-climax.png` | Builder | arch-passage / v8 | Final verified climax from the SHIPPED LIVE code (`_makeClayDog`+`_clayDogWalk`, no overrides). Three fixes landed & self-verified via offscreen bakes before deploy: (1) BRIGHTNESS — the distant pup was crushed to dark gray by `scene.fog=FogExp2(0.045)`; set `fog:false` on the clay (+emissive ~1.35) so the spirit pup punches through bone-white. (2) SHAPE (no more cat) — replaced upright triangular cone ears with floppy drooped ovoid ears, and the near-vertical tail with a low back-swept sabre plume (tip y~0.82). (3) FLAME — procedural white flame lit on the REFSHAPE14 apex as the pup passes under. Arch shape/texture untouched (user-approved REFSHAPE14). |
| 2026-12-14 | `generated/2026-12-14_arch-passage_v8_pup-detail-closeup.png` | Builder | arch-passage / v8 | Close-up detail of the shipped spirit pup (side 3/4): four legs mid-stride, long body, floppy drooped ear, snout, back-swept plume tail with glowing blue tip. Confirms the silhouette reads as a happy walking dog, not a cat. |
<!-- Append new rows above this line (chronological). -->
