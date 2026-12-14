# Spirit Guide — product spec

_The companion that lives with you across all of Realized and embodies your journey._

## One-liner
A persistent, softly-glowing 3D ghost-dog guide that follows you through every tab,
reacts to your real practice, and — when you tap it — opens into the full 3D "walk"
of your whole journey (arches = your lessons across every track). It is the emotional
through-line of the app and the first entry in the "collect guides & companions"
promise already in the marketing.

## Why it fits
- Marketing already promises: _"Collect guides & companions as you go."_
- A companion/Motes economy already exists server-side (`COMPANIONS`, `/api/companions`,
  stages Spark→Glimmer→Radiant→Celestial, fed with Motes, `ME.companion` = equipped).
- The Guide is simply the **primary, always-present** companion — rendered in 3D and
  wired to live app events, instead of a static icon buried in the Collection tab.

## Surfaces & architecture
- **Persistent overlay layer** `#guideLayer`: a fixed sibling of `#nav` / `canvas.stars`,
  OUTSIDE `#app`. Survives every `go(tab)` swap. Holds a small WebGL canvas in a corner.
- **Corner presence** (default): small ghost dog, breathing/blink/wag idle, naps when
  idle long. Draggable; parked position persisted in localStorage (`guidePos`).
- **Expanded world**: tap the presence → full-screen 3D walk (`renderGuideWalk`), now
  spanning ALL tracks combined into one ordered path. Back collapses to the corner.
- **Single Three.js scene is reused**; the corner and the world are two camera/layout
  modes of the same dog, so there is never a second GPU context.

## Reactions (real events)
| Event | Reaction |
|---|---|
| Sit complete (`session/complete`) | happy spin + howl + Mote fly-in burst |
| Lesson complete | trots one arch forward on the path |
| Streak milestone (7 / 30) | special glow + bark |
| Level up / Light earned | brighter aura pulse |
| Tab switch | trots across to the new corner (follows you) |
| Idle > ~40s | curls up and naps |
| Tap the dog | pet bounce + wag (corner), or enter world |

A tiny event bus (`Guide.emit(kind, payload)`) is called from existing flows
(sit finish, lesson detail complete, nav `go`). Non-fatal if the layer is absent.

## Growth
- Stage from `/api/companions` equipped entry (`comp_stage`): Spark→Glimmer→Radiant→Celestial.
- Visible maturation: scale, glow intensity, wisp density, eye brightness scale with stage.
- Fed with Motes earned per session (existing economy). No new currency.

## Onboarding
- First run after ship (localStorage gate `guideBonded`): "A guide has found you."
- A short bond: the dog approaches, you give it a name (`ME`-side later; localStorage now),
  it settles into the corner. One-time.

## Accessibility / safety
- `prefers-reduced-motion`: static dog, no idle/celebrate animation, instant transitions.
- No WebGL / no ESM dynamic import: graceful fallback — a small static paw emblem in the
  corner that still taps through to the flat-arch fallback path.
- Scene disposes on teardown (`forceContextLoss`); corner RAF pauses when tab hidden
  (`visibilitychange`) to save battery. Never more than one live GL context.

## Roadmap (post-v174)
- Collect & swap other guides (fox/owl/whale rendered in 3D too).
- Side-quest "challenge" gates on the path (sit N days running, etc.).
- Guide speaks short lines (reuse Keeper voice) at milestones.
- Server-side name persistence on `ME.guide_name`.

## Ship log
- v174: persistent corner presence on all tabs; event reactions (sit/tab/streak/level);
  tap-to-expand full all-tracks walk; growth-stage visuals; naming + first-run bond;
  reduced-motion + no-WebGL fallbacks; single reused GL context with clean disposal.
