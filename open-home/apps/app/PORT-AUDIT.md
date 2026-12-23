# Port audit — v2 (old design) → Liquid Glass shell

Every user-facing action in the old pages, and where it lives now. Extracted
from the v2 sources by listing their handlers and API calls, not from memory.

The old design is **not deleted**. It is deprecated to `/v2/<page>`, and the
old `/<page>-classic` paths 302-redirect there. Anything marked **v2 only**
below is still reachable and working — it has simply not been rebuilt yet.

Status key: **done** · **partial** (works, less capable than v2) · **v2 only**

---

## Lights — `/lights`

| v2 action | status | where |
|---|---|---|
| list bulbs, per-room grouping | done | Lights screen, global room selector |
| on/off per bulb | done | power chip on each row |
| brightness | done | slider, commits on release |
| colour swatches | done | 8 presets, shaded from `--c` |
| **colour wheel** (`openColor`, `drawWheel`, `wheelPick`) | **done** | tap the halo's colour dot → full HSV wheel |
| white balance / `temp` | done | 6 Kelvin presets, 2200–6500K |
| room power (all on/off) | done | room action chip |
| backend / status badge | done | row subtitle shows backend + simulated |
| **scenes** | done | Home screen scene chips (9 scenes, from `/scenes`) |
| `rename-light` | **v2 only** | `/v2/lights` |
| `light-room` (reassign room) | **v2 only** | `/v2/lights` |
| onboarding wizard (`runScan`, `pickBackend`, `connectSel`, `manualSubmit`, `commitCommission`) | **v2 only** | `/v2/lights` — deliberate, see note |
| identify / blink | **v2 only** | `/v2/lights` |

## Climate — `/climate`

| v2 action | status | where |
|---|---|---|
| current + target temperature | done | 270° dial, dotted numeral |
| set target | done | ± steppers, debounced |
| **drag the dial** (`wireDial`, `angleFromEvent`) | **done** | drag anywhere on the ring |
| set mode (auto/heat/cool/fan/off) | done | mode chips |
| action state (heating/cooling/idle) | done | under the numeral |
| min/max range, online, hardware vs simulated | done | detail card |
| `rename-thermostat` | **v2 only** | `/v2/climate` |
| `climate-room` (reassign) | **v2 only** | `/v2/climate` |
| onboarding wizard | **v2 only** | `/v2/climate` |

## Music — `/music`

| v2 action | status | where |
|---|---|---|
| now playing, art, progress | done | art doubles as the page backdrop |
| transport play/pause/next/prev | done | |
| per-speaker volume | done | commits on release |
| play in room | done | room chips |
| **Spotify search** | **done** | search field → tracks, tap to play |
| **made for you / top playlists / recently liked** (`loadHome`) | **done** | three shelves from `/audio/spotify/home` |
| play a track / playlist / context | done | tap any row |
| Spotify connect/login | done | shown when `/audio/spotify/home` 401s |
| outputs (`loadOutputs`) | done | Speakers screen shows the live PipeWire sink |
| zones (`create-zone`, `play-in-zone`) | **v2 only** | `/v2/music` |
| speaker roles (`set-role`, `suggestRoles`) | **v2 only** | `/v2/music` |
| calibrate | **v2 only** | `/v2/music` |
| onboard speaker / scan | **v2 only** | `/v2/music` |

## Speakers — `/speakers`

| v2 action | status | where |
|---|---|---|
| list speakers, kind, online, muted | done | and `via spotify` for ephemeral devices |
| volume | done | |
| play in room | done | |
| reconnect | done | shown only when offline |
| live output sink | done | from `/audio/outputs` |
| onboarding wizard, calibration, roles | **v2 only** | `/v2/speakers` |

## Home / dashboard — `/control`

| v2 action | status | where |
|---|---|---|
| house summary | done | greeting + four live tiles |
| scenes | done | chips, from `/scenes` with names |
| now playing + play/pause | done | |
| check-in log | done | with reason text and `spoke (local)` |
| all devices | done | **Devices screen** `/house` — 23 devices, 10 types |
| lock / plug / shade / garage / vacuum control | done | Devices screen, `POST /device` |
| cameras, sensors, doorbell | done | listed read-only, stated as such |
| **3D house view** (`renderHouse`, `placeModel`, `floorTex`) | **v2 only** | `/v2/control` |
| **voice** (`startVoice`, `startRecording`, `speak`, `matchChord`) | **v2 only** | `/v2/control` |
| device point overlay on the house | **v2 only** | `/v2/control` |

## TV — `/tvremote`

| v2 action | status | where |
|---|---|---|
| list paired sticks | done | chips; selecting one targets it |
| pair a TV (`pairTv`, 6-digit code) | **v2 only** | `/tv` |
| cast a title (`cast`, `doSearch`) | **v2 only** | `/tv` |
| **directional control** | **done, redesigned** | trackpad with a finger trail — see below |
| transport / home / menu / volume keys | done | hard keys under the pad |

**The remote is not a port, it is a replacement.** The old one drew a cross of
arrows with connecting lines. This is a trackpad: swipe to move, tap to select,
hold for back, and a comet trail follows the finger and fades behind it, so you
can see the gesture that was actually sent. Trail points carry timestamps and
age drives both alpha and stroke width, so the stroke tapers rather than
blinking out.

---

## Why the wizards are still v2 only

Onboarding, pairing and calibration are multi-step flows with device scanning,
backend selection and commissioning. They are the highest-risk thing to
half-rebuild: a wizard that looks right and commissions a device wrongly is
worse than a link to one that works. They stay on `/v2` until they are ported
whole, and every new screen links to its v2 page from the header.

## Known broken, not a porting gap

**The TV router answers 401 even when called directly**, not only through the
hub proxy. So pairing and casting cannot work from either design right now —
the remote reports this rather than pretending keys landed. This is an auth
problem in the router, not a missing feature in the UI.
