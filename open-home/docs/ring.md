# Ring Control

Wear a ring, tap it, and the house responds — run a scene, toggle the lights, or
**wake the assistant** without reaching for your phone or saying a wake word.

## The idea: the ring is a trigger, not a microphone

A ring is too small for a good microphone or an always-listening battery, so
openhome doesn't try. Instead the ring is a **button**: a press maps to an
action. When you want to talk to Jarvis, a press sends a **wake** signal and a
room device (or the app) starts listening — the mic and speaker stay in the room,
where they're actually good. This is what makes it cheap, reliable, and private.

## What you need

Any of these works — the hub learns each one:

- **A BLE "scrolling ring"** (sold as a TikTok/page-turner remote, ~$15–25).
  These pair as a Bluetooth HID remote and send a few distinct button codes.
- **An NFC ring** (passive, no battery): tap it to your phone to fire an action
  via the app / a shortcut that calls `POST /ring/press`.
- **The app or any script**: `POST /ring/press { "button": "single" }`.

> BLE requires the hub to be physically near the ring, so ring control runs on a
> **local hub** (your Raspberry Pi / Mac), not the cloud hub. The HTTP press
> endpoint works anywhere.

## Enable it

BLE support uses an optional dependency. On the hub:

```bash
# one-time, on the hub that's near the ring
npm i @abandonware/noble    # Linux: also `sudo apt install bluetooth bluez libbluetooth-dev`
```

Then enable and point it at your ring:

```bash
# see nearby Bluetooth devices and find your ring's name/id
curl -X POST http://localhost:4700/ring/scan

# enable, matching by name substring (case-insensitive)
curl -X POST http://localhost:4700/ring/config \
  -H 'content-type: application/json' \
  -d '{ "enabled": true, "deviceName": "ring" }'
```

No `noble`, no Bluetooth adapter, or the cloud hub? Ring control stays disabled
for BLE but every button still works over HTTP.

## Teach it your buttons (learn mode)

Ring key codes vary by model, so you teach the hub once:

```bash
# arm learn for a button, then press that button on the ring
curl -X POST http://localhost:4700/ring/learn -d '{"button":"single"}'
# ...press the ring... the hub binds that raw code to "single"
```

Repeat for `double`, `long`, `up`, `down` (whatever your ring has). Clear all
learned codes with `POST /ring/forget`.

## Map buttons to actions

```bash
curl -X POST http://localhost:4700/ring/config \
  -H 'content-type: application/json' \
  -d '{ "mappings": {
        "single": "wake",
        "double": "control:lights",
        "long":   "control:goodnight",
        "up":     "control:music",
        "down":   "scene:movie"
      } }'
```

**Action forms:**

| Action | Does |
| --- | --- |
| `wake` | Sends the wake signal (`ring.wake` event) so a room device starts listening |
| `control:<action>` | A quick control — `lights`, `music`, `lock`, `goodnight`, `morning`, `away`, `party`, `reading`, `movie` |
| `scene:<id>` | Activate a scene by id (e.g. `scene:good_night`) |
| `agent:<text>` | Run a canned command through the assistant (e.g. `agent:turn off the kitchen`) |
| `webhook:<url>` | POST to any URL — bridge to other automations |
| `none` | Unmap the button |

## Wiring "wake" to actually listen

`wake` publishes a `ring.wake` event on the hub's event bus. A room device or the
app subscribes (poll `GET /events/recent` or your event stream) and, on
`ring.wake`, starts mic capture and posts the transcript to `POST /agent` — the
same path "Hey Jarvis" uses. So a ring press and the wake word end up in exactly
the same place.

## Endpoints

| Method / Path | Purpose |
| --- | --- |
| `GET /ring/state` | Current config, learned-code count, BLE/connection status, last press |
| `POST /ring/press` `{button}` | Fire a button (NFC / app / test) |
| `POST /ring/config` `{enabled, deviceName, deviceId, mappings}` | Update settings |
| `POST /ring/learn` `{button}` | Arm learn mode for the next ring press |
| `POST /ring/scan` | List nearby BLE devices |
| `POST /ring/forget` | Clear learned codes |

## Troubleshooting

- **`bleReason: "noble_not_installed"`** — run the `npm i @abandonware/noble`
  step on the hub, then restart it.
- **Scan finds nothing** — on Linux the hub needs Bluetooth permissions; make
  sure `bluetooth`/`bluez` is installed and the adapter is powered (`bluetoothctl power on`).
- **Presses do nothing** — check `GET /ring/state`: if `connected` is true but a
  press shows up as a `ring.raw` event, that code isn't learned yet — run learn.
- **Cloud hub** — BLE can't work there; use the HTTP press endpoint (e.g. an NFC
  tag that opens a shortcut calling `/ring/press`).
