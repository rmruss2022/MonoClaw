# Materials, renders, and dropping in a real car

## Where the "cosy" actually comes from

Almost none of it is modelling. In rough order of effect:

1. **Light colour and placement.** Warm lamps (~2700 K) inside, a dusk HDRI
   outside. Warm pools against a blue exterior is the entire effect. A bright
   midday sky over the same geometry looks like an office.
2. **Tone mapping.** AgX instead of Standard. It rolls highlights off instead
   of clipping them, which is why the glazing reads as glass rather than as a
   white hole.
3. **Bevels.** Already in the GLB pass. A perfect 90° edge catches no
   highlight, and a scene with no highlights reads as a diagram.
4. **PBR textures** — colour, roughness and normal. Roughness matters more
   than colour: it is what tells you oak is oak and not brown plastic.
5. Geometry detail comes last, which is the opposite of the intuitive order.

## Assets

`scripts/fetch_polyhaven.py` pulls four CC0 material sets and one HDRI from
Poly Haven (~43 MB). CC0: public domain, no attribution required, commercial
use fine. Poly Haven asks only for a real `User-Agent`, and for credit if you
expose their *live* API to end users — we do a one-shot fetch to a local
cache, so there is nothing to credit in the dashboard itself. Credit them
here anyway: textures and HDRI from <https://polyhaven.com>.

| palette key | Poly Haven slug | tile |
| --- | --- | --- |
| `oak` | `oak_wood_planks` | 2.2 m |
| `linen`, `charcoal` | `rough_linen` | 0.7 m, **tinted** |
| `concrete` | `smooth_concrete_floor` | 3.0 m |
| `tile` | `long_white_tiles` | 1.4 m |
| world | `modern_evening_street` (2k HDR) | — |

Two traps, both of which bit during the first render:

- **Tile size matters more than texture choice.** Left at the default 1 m,
  everything looks like dolls'-house scrapbook paper. Oak boards about 2.2 m
  long is roughly a real floor.
- **`tint` is not cosmetic.** Wiring a texture's colour map straight into Base
  Color *replaces* the palette colour. Texturing the charcoal sofa frame with
  a linen weave repainted it pale and the whole sofa rendered white. Tinted
  materials multiply the texture into the palette colour instead, so the
  weave is added and the hue is kept.
- Roughness and normal maps are **data, not pictures** — they must be
  Non-Color or Blender applies an sRGB curve and the gloss comes out wrong.

## Rendering

    blender --background --factory-startup --python tools/house_blender.py -- \
      house.json out.png render ../../../../.openclaw/workspace/assets/polyhaven

`OH_SAMPLES` and `OH_SCALE` override quality, e.g. `OH_SAMPLES=8 OH_SCALE=25`
for a smoke test that costs seconds. Use them. The first full render pointed
the camera at the HDRI's tarmac because of hand-rolled Euler angles — the
camera is aimed with a `TRACK_TO` constraint now, which cannot be got wrong.

Lamp heights are load-bearing: at 1.30 m they sat 350 mm above a 0.95 m
worktop and blew it to flat white. 1.95 m gives falloff without scorching.
Lamp objects set `visible_camera = False` so they light the room without
being photographed as glowing slabs lying in mid-air.

## Dropping in a real BMW 328i

**Blocked on authentication, not on code.** Sketchfab's download endpoint
returns `401` without a logged-in token, so the model cannot be fetched
unattended. The viewer is already wired to pick one up.

Put any `.glb` at `apps/app/assets/car.glb` and reload. That is the whole
procedure. The loader is deliberately tolerant, because a model from a
stranger will not arrive in our coordinate system — it measures the mesh,
rotates it so its long axis runs down the bay, scales it to a real 328i's
4.49 m, centres it in the garage and sets it on the slab. A model authored in
centimetres, or facing sideways, still lands correctly. The box-model car is
removed; the workbench stays, which is why car parts carry `grp:"car"` and
are named `Garage#car_*` in both the viewer and the Blender export. **Those
two naming schemes must match exactly or the swap silently does nothing.**

Candidates found via Sketchfab's public search API (`downloadable=true`),
with face counts, because this has to load in a browser:

| model | licence | faces |
| --- | --- | --- |
| Low Poly Car - BMW E46 1998 | **CC-BY** | 18,447 |
| BMW M3 Coupe Aerokit (E46) | **CC-BY** | 27,946 |
| BMW M3 Coupe (E46) | **CC-BY** | 68,404 |
| 1999 BMW E46 328i Sport | CC-BY-NC-SA | 35,336 |
| BMW 3 Series E46 Coupe And Touring | CC-BY | 2,210,868 |

The exact-match *328i Sport* is NonCommercial-ShareAlike — fine for a private
dashboard, worth knowing before it goes anywhere else. **Low Poly Car - BMW
E46 1998** is the recommendation: plain CC-BY and 18k faces, against the
2.2M-face option which would be unusable in a browser. Attribution for CC-BY
belongs in this file when one is chosen.

The alternative to downloading by hand is a Sketchfab API token, which would
let the fetch be scripted the same way the Poly Haven one is.
