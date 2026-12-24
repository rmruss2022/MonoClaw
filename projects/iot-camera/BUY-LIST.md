# 🛒 BUY-LIST — Pi 5 Night-Vision IoT Camera

Prices checked **Dec 2026** (USD). Links go to known-reliable sellers (Adafruit, Vilros,
Arducam, PiShop, Waveshare — all official Raspberry Pi resellers). Shop around; prices move.

---

## ✅ Core (required)

### 1. Raspberry Pi 5 — 4GB
The brain. Quad-core Cortex-A76, onboard WiFi 5 + Bluetooth 5. 4GB is plenty for a camera;
go 8GB only if running Frigate AI detection.
- **~$80 MSRP, ~$105–110 street (Dec 2026)**
- Approved resellers: Adafruit, PiShop.us, Vilros, CanaKit, DigiKey, Newegg
- https://www.raspberrypi.com/products/raspberry-pi-5/
- ⚠️ Board pricing has been volatile this month — grab it when an approved reseller is near MSRP.

### 2. Night-vision camera — pick ONE

**A) Raspberry Pi Camera Module 3 NoIR** ⭐ recommended
- 12MP IMX708, **autofocus**, HDR, 75° FOV. "NoIR" = night-vision ready.
- **$25** — https://www.adafruit.com/product/5659
- Wide (120° FOV) NoIR version: **$38.50** — https://www.adafruit.com/product/5660 (better for security coverage)
- ✅ Ships with the correct cable — but see cable note below for Pi 5.

**B) Arducam / Waveshare IMX219 NoIR** — budget
- 8MP, fixed focus, 62° FOV. Great value, slightly lower image quality, no autofocus.
- Arducam: **$18** — https://www.arducam.com/8mp-imx219-noir-for-raspberry-pi-b0395.html
- Waveshare RPi NoIR Camera V2: **~$22** — https://www.waveshare.com/product/raspberry-pi/boards-kits/raspberry-pi-5/rpi-camera-v2.htm

### 3. IR illuminator (850nm) — required for night vision
A board of infrared LEDs with a built-in light sensor that auto-switches on in the dark.
- **~$8–12** — search "Raspberry Pi IR LED illuminator 850nm light sensor"
  (Waveshare "Infrared LED Board", Arducam IR LEDs, or generic on Amazon)
- Some NoIR camera kits bundle two IR LEDs on the camera board — check before buying separately.
- 👻 Want invisible (no red glow)? Buy a **940nm** version instead.

### 4. Raspberry Pi 5 Active Cooler — required
4K encode runs hot; the Pi 5 will throttle without it.
- **$11.95** — https://vilros.com/products/raspberry-pi-5-active-cooler
- Clips directly onto the board + plugs into the fan header.

### 5. Power supply — official 27W USB-C PD (5.1V / 5A)
The Pi 5 is picky; a real 5A PD supply avoids brownout/undervoltage warnings.
- **~$14** — https://www.adafruit.com/product/5814 (or Vilros $14.46)

### 6. microSD card — 64GB, A2, high-endurance
Holds the OS + local recording buffer. High-endurance matters for 24/7 writes.
- **~$10–14** — SanDisk High Endurance 64GB or Extreme A2 64GB
- (If recording a lot, add external USB SSD later, or NAS/cloud via software.)

### 7. ⚠️ Camera ribbon cable — CHECK THIS
The Pi 5 uses a **narrow 22-pin FPC** camera connector, NOT the old 15-pin.
- Camera Module 3 bundles the right cable in newer stock — verify.
- Bare IMX219 boards usually ship with the old 15-pin cable → you need a **22-pin-to-15-pin
  adapter cable** (~$3, search "Raspberry Pi 5 camera cable 22 pin").

---

## 🧰 Enclosure — pick ONE

**Buy:** Pi 5 camera case with lens port — **~$10–15**
- Search "Raspberry Pi 5 camera case" (Vilros, Pimoroni, Amazon). Make sure it fits the
  Active Cooler (some low-profile cases don't).

**3D print:** free STLs
- Printables / Thingiverse: search **"Raspberry Pi 5 camera case"** or **"Pi 5 security camera"**
- Leave: a lens port, an opening/standoff for the IR board, and a **fan vent** for the cooler.
- PETG or ASA filament if it's going outdoors (UV + heat resistant). Add a rubber gasket /
  silicone around the lens if weatherproofing.

---

## ⭐ Optional add-ons

### Smarts — Google Coral USB Accelerator (TPU)
Offloads AI object detection so Frigate runs real-time without hammering the CPU.
- **$59.99** — https://coral.ai/products/accelerator/
  *(Note: often supply-constrained; Frigate also runs AI on the Pi 5 CPU without it, just slower.
  A corrected figure — earlier I ballparked ~$25; it's ~$60.)*

### Motion trigger — PIR sensor (HC-SR501)
Hardware motion trigger for recording/alerts (alternative to software motion detection).
- **~$2–5** — any electronics shop. Wires to 5V, GND, and a GPIO pin.

### Battery / solar (if no wall outlet)
- UPS HAT for Pi 5 (e.g. Waveshare/Geekworm) + 18650 cells — **~$25–40**
- Note: Pi 5 at 4K is power-hungry; for true off-grid solar, an **ESP32-S3 cam** is a better
  low-power choice (separate design — ask if you want that spec too).

### Weatherproofing (outdoor)
- IP65/IP66 junction box enclosure **~$12–20**, cable glands, silicone sealant, small desiccant pack.

---

## 💵 Example carts

**Standard build (recommended):**
| Item | Price |
|------|------:|
| Pi 5 4GB | ~$105 |
| Camera Module 3 NoIR | $25 |
| IR illuminator (850nm) | $10 |
| Active Cooler | $12 |
| 27W PSU | $14 |
| 64GB A2 microSD | $12 |
| Case (buy) | $12 |
| **Total** | **~$190** |

> If you catch the Pi 5 4GB at MSRP (~$80) the total drops to **~$165**.

**Budget build:**
| Item | Price |
|------|------:|
| Pi 5 4GB | ~$105 |
| Arducam IMX219 NoIR | $18 |
| 22→15-pin cable | $3 |
| IR illuminator | $10 |
| Active Cooler | $12 |
| 27W PSU | $14 |
| 64GB microSD | $12 |
| 3D-printed case | ~$2 filament |
| **Total** | **~$176** (~$150 at MSRP board) |

**Smart build add-on:** swap to **Pi 5 8GB (~$168)** + **Coral USB TPU ($60)** → **+~$120** over standard.
