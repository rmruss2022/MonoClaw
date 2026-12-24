# 🛠️ SETUP GUIDE — "BLINDSPOT" Police RF Detector (ESP32-DIV)

From an assembled ESP32-DIV board to a working RF detector. Almost all the work is **flashing
firmware** — the hardware comes pre-built.

> Honesty reminder (see README): this detects nearby police **WiFi/Bluetooth** gear by its RF
> signature. It does **NOT** detect speed radar/lidar — an ESP32 can't receive those bands.
> Use **scan/receive features only**; the jammer/deauth/replay tools on this board are illegal
> to transmit in the US.

---

## Step 1 — Unbox & charge
1. Attach the antennas (2.4 GHz + sub-GHz ports). Insert a microSD card for logging.
2. Plug in USB-C (you probably need to supply your own cable) and let the LiPo charge.
3. Power on — it ships with demo firmware, so you'll see the ESP32-DIV menu.

## Step 2 — Decide which firmware
Two options:

**A) Stock ESP32-DIV firmware** (official, maintained) — gives you WiFi scanner, BLE scanner,
2.4 GHz spectrum analyzer, sub-GHz, GPS wardriving. You then use the **WiFi + BLE scanner** as
your "police detector" (watch for law-enforcement device signatures). This is the honest,
supported path.
- Repo + releases: https://github.com/cifertech/ESP32-DIV
- Web flasher / firmware upload guide: https://github.com/cifertech/ESP32-DIV/wiki/Firmware-Upload

**B) "BLINDSPOT"-style police-detector firmware** (community fork) — the exact RADAR/ALL-CLEAR
UI from the reel. Search GitHub for "ESP32-DIV blindspot" / "esp32 police detector" forks.
⚠️ Vet any third-party firmware before flashing (it's your call what runs on the device).

## Step 3 — Flash it
Easiest is the **web flasher** (Chrome/Edge, WebSerial):
1. Plug the board into your computer via USB-C.
2. Open the CiferTech web flasher (linked from the repo) **or** use `esptool`:
```bash
pip install esptool
# Put the board in download mode (hold BOOT, tap RESET) if needed, then:
esptool.py --chip esp32s3 --port /dev/ttyACM0 erase_flash
esptool.py --chip esp32s3 --port /dev/ttyACM0 --baud 921600 \
  write_flash 0x0 ESP32-DIV-firmware.bin
```
(On macOS the port is `/dev/cu.usbmodem*`; on Windows a `COMx`. Install CP2102/CH340 drivers if
the port doesn't appear.)
3. Reboot — you should land on the new UI.

## Step 4 — Use it as a police detector
With stock firmware, the genuinely-useful modes:
- **BLE Scanner / Sniffer** — walk/drive and watch for Bluetooth devices. Police body cams,
  dash units, and some radar guns advertise BLE; note recurring MAC prefixes/names near patrol cars.
- **WiFi Scanner / monitor** — logs nearby APs + probe requests; in-car MDTs and hotspots show up.
- **2.4 GHz spectrum analyzer** — shows RF energy across 128 channels (the "waterfall" view).
- Log to microSD + GPS-tag (wardriving) so you can map where signatures appear.

The "BLINDSPOT" firmware dresses this up as a RADAR dial with ALL CLEAR / alerts + confidence %,
but under the hood it's the same WiFi/BLE/2.4 GHz sensing.

## Step 5 — Mount it (optional, like the reel)
- Vent/dash clip + the USB-C running to a car USB port for power.
- Keep antennas vertical and clear of metal for best range.

---

## Troubleshooting
| Symptom | Fix |
|---------|-----|
| Port not showing when flashing | Install CP2102/CH340 USB-serial driver; try another USB-C **data** cable (not charge-only). |
| Flash fails / timeout | Hold BOOT, tap RESET to force download mode; lower baud to 115200. |
| "BUS BUSY" on screen | ESP32-DIV shares one SPI bus — exit one RF feature before starting another (run one radio at a time). |
| Screen shows radar but detects nothing real | Expected — it can't receive radar/lidar. Use BLE/WiFi scan modes for actual detections. |
| Touch not responding | Resistive touch needs the stylus; recalibrate in settings. |

---

## ⚠️ Don't do (illegal to transmit)
The board includes **deauth, BLE jammer, and sub-GHz replay** — transmitting these violates FCC
rules (and equivalents elsewhere). For the police-detector use case, stay in **receive/scan**
modes only.

---

*Want the real speed-radar route instead (24 GHz Doppler module → MCU, or a Flipper Zero K-band
add-on)? That's a separate harder build — ask and I'll spec it. Or just buy a Uniden R7/R8.*
