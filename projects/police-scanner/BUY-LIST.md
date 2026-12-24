# 🛒 BUY-LIST — Pi Police Scanner

Prices checked **Dec 2026** (USD). Shop around — SDR dongles and Pi boards move in price.

---

## ✅ Core (required)

### 1. Raspberry Pi 5 — 4GB
Runs SDRTrunk / trunk-recorder comfortably. Go **8GB** if you'll also run the camera project.
- **~$80 MSRP, ~$105–110 street**
- Approved resellers: Adafruit, PiShop.us, Vilros, CanaKit, DigiKey
- https://www.raspberrypi.com/products/raspberry-pi-5/

### 2. SDR dongle — RTL-SDR Blog **V3** ⭐
The radio receiver. 500 kHz–1.766 GHz, 1 PPM TCXO, SMA connector, metal case.
- ⚠️ **The V4 was discontinued (end-of-line May 2026)** — buy the **V3**, which stays in production.
- **$37.95 (dongle only)** or **~$44.95 with the dipole antenna kit** bundle
- https://www.rtl-sdr.com/buy-rtl-sdr-dvb-t-dongles (official store links)
- Avoid no-name "RTL2832U" clones — bad TCXO = drift = dropped trunking.

> P25 Phase 2 (TDMA) only needs one dongle for a control channel + voice follow. Only buy a
> **second** dongle later if you want to monitor two systems/sites at once.

### 3. Antenna — pick based on where it lives

**Indoor / starter:** RTL-SDR Blog Multipurpose **Dipole Kit**
- Telescopic dipole, suction + tripod mounts, 3m RG174 coax, SMA.
- **$19.95** (or get it bundled with the V3, see above)
- Tune element length for your target band (~800 MHz for most P25).

**Outdoor / permanent:** **Discone** antenna (25 MHz–1.3 GHz, no tuning)
- Budget discone: **~$40–60** (search "discone antenna SMA scanner")
- Premium Diamond D130J: **~$160**
- Plus: LMR-240/RG58 coax run + a mast/mount. Longer coax = more loss; keep it short or add an LNA.

### 4. microSD card — 32–64GB A2
OS + the call recording database. High-endurance if you'll archive 24/7.
- **~$8–14** — SanDisk Extreme / High Endurance

### 5. Active Cooler + 27W USB-C PSU
Same as the camera project — Pi 5 wants real power + cooling for sustained DSP load.
- Active Cooler **$11.95** · Official 27W PSU **~$14**

---

## ⭐ Optional

### Portable "cyberdeck" screen
- 5" HDMI touchscreen **~$35–50** (Waveshare/generic) → run SDRTrunk's GUI locally.
- USB-C power bank (PD, ≥27W out) **~$30–45** → fully portable handheld.
- Rotary encoders **~$2 ea** for knob control without a keyboard (RadioDeck style).

### Better reception
- **LNA** (low-noise amp) + **bias-tee** to power it over coax — helps weak/distant sites, **~$25–40**.
- **Band-pass / FM broadcast filter** — kills strong FM stations overloading the front end, **~$20–30**.

### Case
- Buy a Pi 5 case with SDR/antenna cutouts **~$10–15**, or 3D-print one (Printables: "Pi 5 SDR case").

### Nice-to-haves
- **RadioReference premium** (~$15/yr) → auto-import your county's talkgroups/frequencies into the scanner.
- USB speaker or 3.5mm amp for standalone listening without a browser.

---

## 💵 Example carts

**Standard (fixed desktop scanner):**
| Item | Price |
|------|------:|
| Pi 5 4GB | ~$105 |
| RTL-SDR V3 + dipole bundle | ~$45 |
| 32GB A2 microSD | $10 |
| Active Cooler | $12 |
| 27W PSU | $14 |
| Case | $12 |
| **Total** | **~$198** |

**Portable cyberdeck:**
| add: 5" touchscreen | +$45 |
| add: PD power bank | +$38 |
| **Total** | **~$281** |

**Outdoor fixed install:** standard cart **+ discone (~$50) + coax/mast (~$30)** → **~$280**.

> Reality check: a comparable off-the-shelf digital trunking scanner (e.g. Uniden) runs **$500–650**,
> so even the loaded build undercuts it — *and* records + searches everything.
