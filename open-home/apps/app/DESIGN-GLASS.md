# openhome — Liquid Glass

The design language for the openhome room surfaces. Reference images:
`~/.openclaw/workspace/media/inspo/ig-01.jpg` and `ig-11.jpg` (the 3276×4095
slides; the nine 512×640 files in that folder are suggested-post thumbnails,
not the post). First implementation: `apps/app/glass.html`, served at `/glass`.

It is called **Liquid Glass**. Not "frosted", not "glassmorphism". The name
matters because the four properties below are the spec, and a blurred panel
has none of them.

---

## 1. The glass primitive

A pane is Liquid Glass only when all four are present:

**Lensing.** The backdrop bends at the rim, so the edge is brighter than the
middle and the pane reads as having thickness. Implemented as a 1px gradient
ring via `padding:1px` + `mask-composite:exclude` — a flat `border` cannot do
it, because the rim has to be light at the top and fall off at the sides.

**Specular.** A highlight across the top ~50%, masked diagonally so it sweeps
rather than bands, plus a weaker bounce returning along the bottom edge. This
is what makes a flat `div` read as a curved solid.

**Adaptive tint.** The pane samples colour from behind:
`backdrop-filter: blur(30px) saturate(1.5) brightness(.70)`. It does not
impose its own grey. The reference reads **warm olive-brown** because the room
behind it is warm olive-brown. A neutral grey pane on a warm photo is the
single most obvious tell that something is not this.

**Concentric radii.** Child radius = parent radius − its inset. Ladder in use:
sheet 30 → card 22 → inner 14, with `--pad: 15px`. Mismatched corners are
visible at a glance even when nobody can say why.

Controls **float above** content on their own layer. They are never inset into
it. Buttons are capsules (`border-radius: 999px`), always.

## 2. Colour

| token | value | use |
|---|---|---|
| `--ink` | `#090705` | page, below the photo |
| `--text` | `#f2ebe0` | primary |
| `--dim` | `rgba(242,235,224,.52)` | labels |
| `--amber` → `--amber-hot` | `#e08b3c` → `#f6a44f` | **accent only** |

**Amber is an accent, never a fill.** Measured off the reference, amber appears
in exactly three places: an arc slider's filled portion, the triangle marker
riding that arc, and one gauge ring. Everything else — power chips, room tabs,
steppers, device pins — stays dark glass. Filling a pill with amber is the
first thing that turns this into a generic dashboard.

## 3. Signature elements

**The room photograph is the substrate.** Not a header image: the surface
every control rests on. A scrim
(`rgba(9,7,5,.30) → .42 → --ink`) keeps labels legible whatever the photo does.
The photo is also what the glass refracts, which is why panes sit *over* it
rather than below it.

**Dotted numerals.** Hero values are masked with a repeating radial gradient
(`mask-size: 5px 5px`, dot at 36–39%), weight 500, letter-spacing `.055em`.
Chunky dots, not a halftone. This is the reference's loudest idea.

**Arc sliders.** Values bend. A quadratic path with a tick scale, an amber
filled portion, and a triangle marker positioned by evaluating the Bézier at
`t` — not a straight progress bar.

**Rotary dial.** Volume is a physical knob: radial gradient highlighting from
upper-left, inset ring, dotted inner circle.

**270° gauges** that straddle the bottom edge of the photo, opening at the
bottom, `stroke-dasharray` 113.1 (= 270° of r=24).

**Device pins.** Small capsule glass buttons positioned *on the photo* over the
fixture they control, glowing warm when that light is on. This is the thing
that makes the photo a control surface rather than wallpaper.

## 4. Data honesty

Every number comes from the hub (`/home` → `rooms`, `devices`, `summary`).
Anything the hub does not report stays an **em dash** — never a plausible
zero. A design page that invents its values is how a UI ships looking right
and reading wrong.

Room tabs are built with `textContent`, never `innerHTML`: room names are
user-supplied data.

## 5. Accessibility

`@media (prefers-reduced-transparency: reduce)` drops `backdrop-filter` and
falls back to `rgba(30,24,16,.97)`. Glass is an effect, not a dependency.

---

## Room photography

Until Matthew uploads photos of his actual rooms, backdrops are generated to
match the reference's photography: night interior, 2700K practicals only, warm
olive-brown and deep amber, crushed blacks, wide-angle eye-level, darkness
falling off toward the top of the frame so overlays stay readable, no people
and no text. Files land at `assets/photo/room-<slug>.jpg`; `glass.html` falls
back to `assets/photo/lighting.png` when one is missing.
