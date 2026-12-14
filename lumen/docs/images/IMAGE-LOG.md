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
| 2026-12-14 | `user-sent/2026-12-14_wolfpup-eyes_v4_matthew-annotated-eye-socket.jpg` | Matthew | wolfpup-eyes / v4 | Matthew's correction frame: orange circle around the LEFT almond eye-socket on the brow/muzzle junction. Feedback: the v3 blue was too high (on the flat forehead) and too faint ("kind of like behind something"). "Refer to the image and see where you should actually be drawing." Pinned the real eye location + the make-it-pop ask. |
| 2026-12-14 | `generated/2026-12-14_wolfpup-eyes_v4_heatmap-rainbow.jpg` | Builder | wolfpup-eyes / v4 | Diagnostic: face facets painted in a rainbow by y-band (y 1.3-2.1, step 0.1) at a slight down-tilt to map screen position -> posed-frame y. Used to locate the brow almond sockets Matthew circled (one band below the v3 forehead patch) and confirm the muzzle/eye facet layout. |
| 2026-12-14 | `generated/2026-12-14_wolfpup-eyes_v4_baked-brow-blue.jpg` | Builder | wolfpup-eyes / v4 | SHIPPED v4 eyes (build `inspect-2026-12-14k-eyebrow`), head-on. Relocated the blue from the high faint forehead patch to the two ANGLED ALMOND eye-sockets on the brow (classifier: posed y 1.66-1.88, x>=0.65, |z| 0.22-0.46, angled normal nx<=0.75; 36 tris split into a 2nd draw group). Brighter emissive (`color #7ec8ff, emissive #4aa6ff @ 1.9, roughness 0.3, toneMapped:false`) so the glow POPS instead of reading as a shadow. Two symmetric sockets L/R, white muzzle between -- matches Matthew's circled drawing. REFSHAPE14 arch untouched. GLB = Meshtint Cute Series Wolf Pup by Corsyop (CC-BY 4.0). |
| 2026-12-14 | `generated/2026-12-14_wolfpup-eyes_v4_baked-brow-blue-tilt.jpg` | Builder | wolfpup-eyes / v4 | Same v4 baked eyes, slight down-tilt (pitch 0.18) 3/4 view confirming both almond sockets sit at the brow with the white muzzle between. The right socket reads washed-out here only because the key light hits that side straight-on and overpowers the emissive -- lighting, not a different color. |
| 2026-12-14 | `generated/2026-12-14_wolfpup-eyes_v5_too-high-first-try.jpg` | Builder | wolfpup-eyes / v5 | First v5 placement try (live inspector tune, x=1.42 y=1.98 z=0.30): eyes POP bright blue but sit too high (at the ear line, like antenna). Documented the over-high miss before tuning down. |
| 2026-12-14 | `generated/2026-12-14_wolfpup-eyes_v5_tuned-forehead.jpg` | Builder | wolfpup-eyes / v5 | Live-tuned keeper values (x=1.46 y=1.76 z=0.22 r=0.1): two bright blue eyes on the forehead, symmetric, just above the mouth. Values baked into server.py as bbox-fraction defaults. |
| 2026-12-14 | `generated/2026-12-14_wolfpup-eyes_v5_blue-geometry-headon.jpg` | Builder | wolfpup-eyes / v5 | **SHIPPED v5** (build `inspect-2026-12-14p-eyegeo2`), head-on from the deployed default (no inspector). KEY FINDING that resolved Matthew's repeated "you drew a new component" rejection: this GLB is rendered with a SOLID material (the baseColor texture is never applied) AND the face mesh has NO eye sockets/holes in geometry -- the pup literally has a mouth but no eyes, so there was nothing authored to "color." Every earlier pass (v2/v3/v4) classified facets/UVs that were NOT eyes (chest marks, AO). The honest fix: ADD real eye geometry -- two glowing blue spheres (color #1e7bff, emissive #2e9bff @3.6, roughness 0.25, toneMapped:false, fog:false) placed on the forehead above the mouth, in the posed `inner` frame so they ride the walk pose. Positions as bbox fractions (x=_xMax-0.014*depthX, y=_yMin+0.721*h, z=±0.338*_zMax, r=0.041*h). Bright blue POPS against the white plaster; reads as a proper face. REFSHAPE14 arch untouched. GLB = Meshtint Cute Series Wolf Pup by Corsyop (CC-BY 4.0). |
<!-- Append new rows above this line (chronological). -->
