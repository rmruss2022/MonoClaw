# Connecting Devices

openhome speaks the open standards, so the gear you buy works together instead of
being trapped in a dozen vendor apps.

## Supported protocols

- **Matter** / **Thread** — the modern cross‑vendor standard.
- **ESPHome** — DIY and KAUF‑style Wi‑Fi devices.
- **Zigbee** / **Z‑Wave** — via a USB radio on the hub.
- **MQTT** — anything that publishes to your broker.
- **ESP32 / ESP8266** — custom firmware.
- Home Assistant–compatible devices work too; new backends are a plugin away.

## Device types

Lights, speakers, thermostats/climate, cameras, doorbells, locks, smart plugs,
shades/garage, sensors, and vacuums. Each type has its own controls in the app
and by voice.

## Discover & onboard

1. Put the hub and your devices on the **same LAN**.
2. Open **/lights** (or the relevant tab) in the app → the hub scans and lists
   what it finds.
3. Tap a device → assign it to a **room** → it's live for app + voice control.

### Example: onboard an ESPHome light (API)

```bash
# discover
GET  /lights/discover?backend=esphome
# onboard
POST /lights/command
  { "cmd":"onboard-light",
    "device":{ "id":"esphome_906b19a2", "address":"192.168.0.181", "port":80 },
    "room":"Living Room" }
```

Onboarded lights are the **source of truth** for lighting and persist in a
crash‑safe durable store, so a reboot won't forget them.

## Rooms

Rooms are how you talk to groups of devices: *"turn off the kitchen"*,
*"living room to 40%"*. Assign every device to a room during onboarding; you can
reassign any time.

## Multi‑room audio

Set `SNAPCAST_HOST`/`SNAPCAST_PORT` to sync playback across speakers. Spotify
streams through the hub and out the chosen room's speaker; pick the room in the
player bar on the **/music** tab.

## Troubleshooting discovery

- Device not found? Confirm it's on the **same subnet** and powered on.
- A previously‑working light shows offline? It's usually the device's Wi‑Fi —
  power‑cycle it. See **[Troubleshooting](/docs/troubleshooting)**.

---

**Next:** [Voice Guide](/docs/voice) · [Scenes & Routines](/docs/scenes)
