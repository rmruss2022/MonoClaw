# 🛰️ "BLINDSPOT" Police RF Detector — Project Overview

The device from the Instagram reel (@driveblindspot) is a **CiferTech ESP32-DIV** — an
open-source ESP32-S3 handheld "multi-band wireless toolkit" — running custom **"BLINDSPOT"**
firmware styled like a police detector. This folder is how to build the real thing, plus an
honest breakdown of **what it can and can't actually do**, because the marketing oversells it.

---

## ⚠️ Read this first — the honest truth
The slick "RADAR → ALL CLEAR" dial in the reel is mostly **cosmetic theater**. Here's why:

- An **ESP32 physically cannot receive police radar** (X/K/Ka microwave, ~10–35 GHz) or
  **lidar** (laser). Those need dedicated GHz front-ends / optics the ESP32 doesn't have. A
  real radar detector (Uniden R-series, Valentine One) has that hardware; this board does not.
- What the ESP32 **genuinely can** do is **sniff 2.4 GHz WiFi + Bluetooth** — including the
  **wireless signatures of in-car police gear**: body cameras, dash/MDT radios, and the BLE
  beacons some radar units advertise. That's the "listens to those signals that are given off"
  line in the reel — and it's the part that actually works.
- So: it's an **RF-signature detector**, not a radar detector. It flags *nearby wireless police
  equipment*, which is interesting and real — just not the same thing as a Uniden speed-trap
  detector. Gear that's off, cellular-only, or docked is invisible to it.

**Bottom line:** fun, cheap (~$40), genuinely detects nearby police WiFi/BLE devices. Does NOT
detect speed-radar/lidar. If you want true speed-radar detection, that's a different build
(24 GHz Doppler module → see note at the bottom) or just buy a Uniden.

---

## What it is
- **Hardware:** CiferTech **ESP32-DIV** (ESP32-S3, 2.8" TFT, WiFi/BLE/2.4GHz, optional NRF24 +
  CC1101 sub-GHz, GPS). Open-source (MIT), ~3k⭐ on GitHub. **$35–55** as a bare board/kit.
- **Firmware:** stock ESP32-DIV firmware (WiFi/BLE scanner, spectrum analyzer, sub-GHz, GPS),
  **or** the "BLINDSPOT"-style police-detector firmware fork for the exact UI in the reel.
- **Legit uses:** WiFi/BLE scanning, 2.4 GHz spectrum analysis, sub-GHz capture/replay of your
  *own* remotes, GPS, RF education, detecting nearby police WiFi/BLE signatures.

## ⚖️ Legal / ethics
The ESP32-DIV ships with offensive tools (deauth, BLE jammer, sub-GHz replay). **Jamming and
deauth are illegal** in the US (FCC) and most countries, and replaying signals you don't own is
too. Use **receive/scan features only** for the police-detector use case. Detecting/scanning RF
is generally legal; transmitting/jamming is not. Not legal advice.

## Cost (Dec 2026)
| Tier | What | Est. |
|------|------|-----:|
| **Pre-built** | ESP32-DIV V2 assembled (Tindie/AliExpress) | **~$45–65** |
| **DIY kit** | ESP32-S3 dev board + 2.8" TFT + antennas, self-assembled | **~$30–45** |
| **+ sub-GHz** | add NRF24 + CC1101 modules | **+$8–15** |

Parts & links → **BUY-LIST.md** · Flash/setup → **SETUP-GUIDE.md**

---

## Want REAL speed-radar detection?
Then you need a **24 GHz Doppler front-end** (e.g. RFbeam K-LC5) wired to a microcontroller —
that's a separate, harder build (people do it as a Flipper Zero module). Or honestly just buy a
**Uniden R7 / R8** (~$400–600) — it'll outperform any DIY radar detector. Ask me and I'll spec
the 24 GHz DIY route if you actually want to go there.
