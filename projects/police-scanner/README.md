# 📻 Pi Police Scanner — Project Overview

A DIY digital police/EMS/fire scanner built on a **Raspberry Pi 5 + a software-defined radio
(SDR)**. Follows modern **P25 trunked** radio systems, decodes the unencrypted digital voice,
and gives you a browser UI to listen live + search/replay every recorded call — the same style
of build going around Instagram/YouTube (Top DNG's "SDR Pi", Morpheus636's PiScanner, etc.).

> ℹ️ I couldn't watch your IG reel (Instagram login wall blocks scraping). This is the standard,
> well-documented version of that build. If the reel shows a specific gadget/screen, send a
> screenshot and I'll match the exact look.

---

## What it does
- Listens to **digital + trunked radio** used by most US public-safety agencies (police, fire, EMS).
- **Live audio** in your browser + a searchable archive of every call (who/when/talkgroup).
- Can scan conventional analog channels, aircraft (airband), EMS, etc. too.
- Optional: small touchscreen for a portable handheld "cyberdeck" look.

## What it CANNOT do ⚠️ (be clear-eyed about this)
- **Encrypted systems cannot be monitored.** NYPD, many big-city depts, and most of
  Europe/Australia run encrypted P25 — you'll hear nothing but the control channel.
  Check **RadioReference.com** for your county *before buying* to confirm your local system is
  unencrypted and a supported type.
- Receive-only. This is a scanner, not a transmitter (transmitting on these bands is illegal).

## Legal note 🧑‍⚖️
Scanning/listening to unencrypted public-safety radio is legal for personal use in **most** US
states, but a few restrict scanner use (especially mobile/in-vehicle). Not legal advice — check
your state's laws. Never use it to aid or evade law enforcement.

---

## The build (standard tier)
**Antenna → RTL-SDR dongle → Raspberry Pi 5 → SDRTrunk (or trunk-recorder + rdio-scanner) → browser/speaker**

- **Brain:** Raspberry Pi 5 (4GB fine; 8GB if you also run the camera project on it)
- **Radio:** RTL-SDR Blog **V3** dongle (the V4 was discontinued May 2026)
- **Ears:** wideband antenna — dipole kit to start, discone for a permanent outdoor setup
- **Software:** SDRTrunk (all-in-one GUI) **or** trunk-recorder + rdio-scanner (headless + slick web UI)

## Cost (Dec 2026, rough)
| Tier | What | Est. |
|------|------|-----:|
| **Minimal** | Pi 5 4GB + RTL-SDR V3 + dipole kit (use a Pi you own = cheaper) | **~$165** |
| **Standard** | + microSD, cooler, PSU, case | **~$210** |
| **Portable** | + 5" touchscreen + power bank (cyberdeck) | **~$280** |
| **Fixed/outdoor** | + discone antenna + coax + mast | **+$60–180** |

Full parts & links → **BUY-LIST.md**. Step-by-step install → **SETUP-GUIDE.md**.

## Shares hardware with the camera project
If you build the [iot-camera](../iot-camera/) too, a single **8GB Pi 5** can run both the
camera *and* the scanner (SDR on USB, camera on the ribbon port). Ask and I'll merge the two
setups onto one box.
