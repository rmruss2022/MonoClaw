# 📷 IoT Night-Vision Camera — Raspberry Pi 5

A DIY 4K-capable WiFi IoT security camera with night vision, built on the Raspberry Pi 5.
Designed for either a simple web-dashboard cam (motionEye) or a full smart NVR with AI
object detection (Frigate + Home Assistant).

**Project owner:** Matthew
**Created:** 2026-12-24
**Status:** Design complete — ready to order parts

---

## What this is

- **Brain:** Raspberry Pi 5 (4GB) — quad-core, onboard WiFi + Bluetooth
- **Eyes:** NoIR (no infrared filter) camera + 850nm IR illuminator → clean night vision
- **Resolution:** up to 4K capture / smooth 1080p–2K streaming
- **Connectivity:** WiFi (streaming, alerts, remote view); Bluetooth available onboard
- **Software:** motionEye (easy) OR Frigate (smart, AI person/car/animal detection)
- **Enclosure:** buy a Pi 5 camera case OR 3D-print one (STL sources listed)

## Ballpark cost

| Build | Total |
|-------|-------|
| **Standard** (Pi 5 4GB + Module 3 NoIR + IR + cooler + power + SD + case) | **~$140–165** |
| **Smart** (above + 8GB Pi + Coral USB TPU for buttery AI detection) | **~$230–260** |
| **Budget** (Arducam IMX219 NoIR instead of Module 3) | **~$125–150** |

> Prices verified Dec 2026. Pi 5 board pricing has been volatile (4GB street ~$105–110
> vs ~$80 MSRP) — buy from an approved reseller when it dips.

## Files in this project

- **[BUY-LIST.md](./BUY-LIST.md)** — exact parts, current prices, store links, what to watch for
- **[SETUP-GUIDE.md](./SETUP-GUIDE.md)** — step-by-step: flash → wire → camera → software → remote access → night-vision tuning

## Quick decision guide

- **Just want a solid night cam, minimal fuss?** → Pi 5 4GB + Camera Module 3 NoIR + motionEye
- **Want it to text you "person detected" and ignore cats?** → Pi 5 8GB + Frigate (+ optional Coral TPU)
- **Pinching pennies?** → swap the camera for the Arducam IMX219 NoIR ($18) — still great, just 8MP vs 12MP and no autofocus

## Why NoIR + IR illuminator

A **NoIR** camera has the infrared-blocking filter removed, so it can "see" infrared light.
Pair it with an **850nm IR LED illuminator** (with a light sensor that auto-switches on at
dusk) and you get crisp monochrome footage in total darkness — invisible to the human eye
except a faint red glow from the LEDs. Want *zero* visible glow? Use **940nm** IR instead
(dimmer range, but fully invisible).
