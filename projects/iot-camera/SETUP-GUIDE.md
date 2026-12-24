# 🛠️ SETUP GUIDE — Pi 5 Night-Vision IoT Camera

Step-by-step, from a pile of parts to a WiFi night-vision camera you can view from anywhere.
Pick **motionEye** (easy) or **Frigate** (AI detection) in Step 4.

---

## Step 0 — Assemble the hardware
1. Clip the **Active Cooler** onto the Pi 5 and plug its cable into the 4-pin fan header.
2. Power OFF. Lift the latch on the Pi 5 **CAM/DISP 0** connector (the narrow 22-pin one).
3. Insert the camera ribbon — contacts facing the correct way (metal pins toward the board
   side marked on the FPC), press the latch down. ⚠️ Pi 5 = 22-pin; bare IMX219 boards need
   the 22→15-pin adapter (see BUY-LIST).
4. Mount the camera + IR illuminator in the case. Keep the IR LEDs **off to the side / angled**,
   not pointing straight into the lens, or you'll get IR glare/washout.
5. Don't power on yet — flash the SD card first.

---

## Step 1 — Flash Raspberry Pi OS
1. On your laptop, install **Raspberry Pi Imager**: https://www.raspberrypi.com/software/
2. Insert the microSD card.
3. In Imager:
   - **Device:** Raspberry Pi 5
   - **OS:** Raspberry Pi OS (64-bit)  *(Frigate users: can also use Pi OS Lite 64-bit)*
   - **Storage:** your SD card
4. Click the ⚙️ / "Edit Settings" **before writing** and set:
   - Hostname: `camera1`
   - ✅ Enable SSH (use password or your public key)
   - WiFi SSID + password + your country
   - Username/password + locale
5. Write, then put the card in the Pi and power on. First boot takes a minute or two.

---

## Step 2 — Connect & update
```bash
ssh pi@camera1.local        # or ssh pi@<pi-ip-address>
sudo apt update && sudo apt full-upgrade -y
sudo reboot
```

---

## Step 3 — Verify the camera works
```bash
# Pi OS Bookworm uses rpicam-* (was libcamera-*)
rpicam-hello --list-cameras          # should list your IMX708 / IMX219
rpicam-jpeg -o test.jpg              # grab a still
```
Pull `test.jpg` to your laptop (`scp pi@camera1.local:~/test.jpg .`) and confirm the image.
In daylight a NoIR camera looks slightly pink/washed — that's normal (no IR filter).

**Night test:** cover the room / go dark, make sure the IR illuminator powers on (phone cameras
*can* see the faint 850nm glow — check with your phone cam), then `rpicam-jpeg` again. You should
get a usable monochrome image.

---

## Step 4 — Camera software (pick ONE)

### Option A — motionEye (easy: web UI, motion detection, recording, alerts)
```bash
sudo apt install -y python3-pip motion
# motionEye via Docker is the cleanest install on Pi 5:
sudo apt install -y docker.io
sudo docker run -d --name motioneye \
  --restart unless-stopped \
  -p 8765:8765 \
  -v /etc/motioneye:/etc/motioneye \
  -v /var/lib/motioneye:/var/lib/motioneye \
  --device /dev/video0 \
  ccrisan/motioneye:master-amd64   # use the arm variant for Pi
```
> Pi 5 tip: the libcamera stack needs a bridge. Simplest reliable path is to start an
> **RTSP/HLS stream** from `rpicam-vid` (Step 4C) and add it to motionEye as a **Network Camera**.

- Open `http://camera1.local:8765` → login `admin` (no password).
- Add camera → set resolution (1080p or 4K), frame rate, enable **Motion Detection**,
  set **Movies** (recording) + retention, and **Notifications** (email / webhook / Telegram).

### Option B — Frigate (AI: person/car/animal detection, Home Assistant + MQTT)
Best on the **8GB** Pi, ideally with the Coral TPU.
```bash
sudo apt install -y docker.io docker-compose-plugin
mkdir -p ~/frigate/config && cd ~/frigate
```
`~/frigate/docker-compose.yml`:
```yaml
services:
  frigate:
    container_name: frigate
    image: ghcr.io/blakeblackshear/frigate:stable
    restart: unless-stopped
    privileged: true
    shm_size: "128mb"
    devices:
      - /dev/bus/usb:/dev/bus/usb   # Coral USB (omit if no Coral)
    volumes:
      - ./config:/config
      - ./media:/media/frigate
      - type: tmpfs
        target: /tmp/cache
        tmpfs: { size: 1000000000 }
    ports:
      - "5000:5000"      # web UI
      - "8554:8554"      # RTSP restream
```
`~/frigate/config/config.yml` (point it at the RTSP stream from Step 4C):
```yaml
mqtt:
  enabled: false
cameras:
  cam1:
    ffmpeg:
      inputs:
        - path: rtsp://127.0.0.1:8554/cam
          roles: [detect, record]
    detect:
      width: 1280
      height: 720
      fps: 5
    objects:
      track: [person, car, dog, cat]
    record:
      enabled: true
      retain: { days: 7 }
# detectors:            # uncomment if using Coral
#   coral:
#     type: edgetpu
#     device: usb
```
```bash
cd ~/frigate && sudo docker compose up -d
```
Open `http://camera1.local:5000`.

### Option C — Produce the RTSP stream (feeds A or B)
Install MediaMTX (lightweight RTSP server), then push `rpicam-vid` into it:
```bash
# MediaMTX (formerly rtsp-simple-server)
cd ~ && wget https://github.com/bluenviron/mediamtx/releases/latest/download/mediamtx_linux_arm64v8.tar.gz
mkdir -p ~/mediamtx && tar -xzf mediamtx_linux_arm64v8.tar.gz -C ~/mediamtx
~/mediamtx/mediamtx &    # listens on rtsp://127.0.0.1:8554

# Stream the camera into it (H.264). 1080p30 example:
rpicam-vid -t 0 --inline --width 1920 --height 1080 --framerate 30 \
  --codec h264 -o - | \
  ffmpeg -re -i - -c copy -f rtsp rtsp://127.0.0.1:8554/cam
# For 4K: --width 3840 --height 2160 --framerate 15  (4K60 is too much for the Pi 5 encoder)
```
Make this a **systemd service** so it survives reboot (ask me and I'll write the unit file).

---

## Step 5 — Remote access (view from anywhere)
Three options, safest first:
1. **Tailscale** ⭐ (recommended, free, no port-forwarding):
   ```bash
   curl -fsSL https://tailscale.com/install.sh | sh
   sudo tailscale up
   ```
   Then reach the Pi at its Tailscale IP from any of your devices. Zero exposure to the internet.
2. **Home Assistant + Frigate integration** — if you already run HA, add Frigate and get
   push notifications + a unified dashboard.
3. **Port forwarding** — ❌ avoid exposing motionEye/Frigate directly to the internet. If you
   must, put it behind a reverse proxy with HTTPS + auth, or a Cloudflare Tunnel.

---

## Step 6 — Night-vision tuning
- **IR illuminator placement:** off-axis from the lens; glare ruins the image.
- **850nm vs 940nm:** 850nm = better range + faint red glow; 940nm = invisible, shorter range.
- **Auto day/night:** most IR boards have a light sensor (LDR) that switches IR on at dusk
  automatically — no config needed. If not, trigger GPIO on a schedule.
- **Exposure:** in dark scenes bump exposure/gain, but higher gain = more noise. For a static
  scene lower the framerate (e.g. 10–15fps) to let each frame gather more light.
- **Focus (Camera Module 3):** autofocus handles it; for a fixed scene you can lock focus via
  `rpicam` controls to stop hunting at night.

---

## Step 7 — Storage & reliability
- microSD wears out under constant writes → use a **high-endurance** card, or record to a USB SSD:
  `volumes: - /mnt/ssd/media:/media/frigate`.
- Set retention (7 days above) so the disk doesn't fill.
- Consider a nightly reboot cron and a watchdog if it's unattended.

---

## Troubleshooting
| Symptom | Fix |
|---------|-----|
| `No cameras available` | Check ribbon seating + orientation; `rpicam-hello --list-cameras`. Bare IMX219 on Pi 5 needs the 22→15-pin cable. |
| Undervoltage ⚡ warning | Use the real 27W/5A official PSU; cheap chargers brown out the Pi 5. |
| Throttling / lag at 4K | Confirm Active Cooler is plugged in; drop 4K to 15fps; don't run 4K60. |
| Pink/washed daytime image | Normal for NoIR (no IR-cut filter). Add an external IR-cut filter if you want true daytime color. |
| Night image too dark | IR illuminator not firing (check phone-cam glow), or increase gain/exposure + lower fps. |
| Can't reach web UI remotely | Use Tailscale; `.local` mDNS often fails off-LAN — use the Tailscale IP. |

---

*Questions or want a specific piece (systemd unit, Telegram alert webhook, outdoor
weatherproofing spec, or the low-power ESP32-S3 alternative)? Just ask.*
