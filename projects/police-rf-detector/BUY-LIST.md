# 🛒 BUY-LIST — "BLINDSPOT" Police RF Detector (ESP32-DIV)

Prices checked **Dec 2026** (USD). The device in the reel is a CiferTech **ESP32-DIV** board.
Easiest path by far = buy an assembled one and flash the firmware.

---

## ✅ Easiest: buy it assembled (recommended)
The ESP32-DIV is sold pre-built with antennas + battery. Just flash firmware and go.

| Seller | What's included | Price |
|--------|-----------------|------:|
| **Tindie — Cirket "ESP32-DIV V2.0, 5 antennas"** | assembled board, 5 antennas, LiPo, stylus, pre-flashed demo fw | **~$49.69** (often 30% off) |
| **Tindie — Cirket "ESP32-DIV V2 Multi-Band RF Lab"** | +nRF24 ×3, CC1101 sub-GHz, IR, PN532 NFC, GPS, microSD | **~$58.09** |
| **Tindie — Ruike "ESP32 DIV w/ antennas + battery"** | assembled + stylus | **~$45.33** |
| **AliExpress — "MK SIGNAL ESP32 DIV Kit"** | board + case + antennas (quality varies) | **~$40–108** |

- Tindie listings: https://www.tindie.com/browse/esp32/ (search "ESP32-DIV")
- ⚠️ AliExpress quality/firmware is hit-or-miss (reviews ~3★); Tindie Cirket/Ruike are the
  known-good sources. Shipping from China ~10–15 days.

**Spec of the V2 RF Lab board:** ESP32-S3 (240 MHz, 16MB flash), 2.8" ILI9341 touchscreen +
5 buttons, 2.4 GHz WiFi (monitor mode + injection), BLE 5.0, 3× nRF24, CC1101 sub-GHz
(300–925 MHz), IR TX/RX, PN532 RFID/NFC, GPS, microSD, USB-C, built-in LiPo + charger.

---

## 🧰 DIY from parts (cheaper, more work ~$30–45)
Only if you like soldering. The official repo has schematics + PCB gerbers.
- **ESP32-S3 dev board** (WROOM/DevKitC) — ~$8–12
- **2.8" ILI9341 TFT + XPT2046 touch** (240×320, SPI) — ~$8–12
- **nRF24L01+ module** (2.4 GHz) — ~$3
- **CC1101 module** (sub-GHz, optional) — ~$4
- **PN532 NFC** (optional) — ~$6
- **GPS module** (NEO-6M/8M, optional) — ~$8
- Antennas (2.4 GHz + sub-GHz SMA/IPEX), LiPo + IP5306 charger, buttons, perfboard/PCB — ~$10
- Order the PCB from the repo gerbers at JLCPCB (~$5 for 5 boards) if you want the real layout.
- Repo (schematics/PCB/BOM): https://github.com/cifertech/ESP32-DIV

---

## 🔌 Also need
- **USB-C data cable** (most listings DON'T include one) — ~$5
- **microSD card** (Class 10+) for logging captures — ~$6
- Optional: a car mount / vent clip if dash-mounting like the reel — ~$8

---

## 💵 Example
| Item | Price |
|------|------:|
| ESP32-DIV V2 RF Lab (assembled, all radios) | ~$58 |
| USB-C cable | $5 |
| microSD 32GB | $6 |
| **Total** | **~$69** |

> vs a real radar detector (Uniden R7/R8) at **$400–600** — but remember, this does NOT detect
> speed radar/lidar (see README). Different tool. This detects nearby police **WiFi/BLE gear**.
