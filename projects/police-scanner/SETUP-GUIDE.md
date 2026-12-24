# 🛠️ SETUP GUIDE — Pi Police Scanner

From parts to a browser you can open and hear live police/fire/EMS traffic, with every call
recorded and searchable. Two software paths — pick in Step 4.

---

## Step 0 — Know your target FIRST (do this before buying)
1. Go to **RadioReference.com** → your county.
2. Find your public-safety system. Check:
   - **Type:** P25 Phase 1/2, DMR, NXDN, or conventional analog? (Pi handles all the common ones.)
   - **Encrypted?** If the talkgroups show 🔒 / "encrypted" → you will **not** be able to listen.
     Stop here or pick a different (unencrypted) system to monitor.
   - **Control channel frequency** + the voice channel range (e.g. 851–854 MHz for 800 MHz systems).
3. Note the frequencies + talkgroup list — you'll plug these into the software in Step 5.

---

## Step 1 — Flash Raspberry Pi OS
1. Install **Raspberry Pi Imager**: https://www.raspberrypi.com/software/
2. Imager: Device = Pi 5, OS = **Raspberry Pi OS (64-bit)** (desktop if you want SDRTrunk's GUI;
   Lite if headless with rdio-scanner), Storage = your SD card.
3. ⚙️ Edit Settings before writing: hostname `scanner`, enable **SSH**, set **WiFi**, username/pw, locale.
4. Write → insert card → power on.

## Step 2 — Connect, update, install drivers
```bash
ssh pi@scanner.local
sudo apt update && sudo apt full-upgrade -y
# RTL-SDR drivers + tools
sudo apt install -y rtl-sdr
# Blacklist the DVB-T TV driver so it doesn't grab the dongle:
echo 'blacklist dvb_usb_rtl28xxu' | sudo tee /etc/modprobe.d/blacklist-rtl.conf
sudo reboot
```

## Step 3 — Verify the SDR
Plug the dongle into a **USB port**, antenna attached, then:
```bash
rtl_test -t          # should detect the dongle + report PPM; Ctrl-C to stop
```
If it says "No supported devices found," re-seat USB / check the blacklist / unplug-replug.
Note the **PPM error** value `rtl_test` reports — you'll feed it to the software for accurate tuning.

---

## Step 4 — Scanner software (pick ONE)

### Option A — SDRTrunk (all-in-one, has a GUI) — easiest to start
Great if you have the Pi desktop or a touchscreen.
```bash
sudo apt install -y openjdk-17-jre   # SDRTrunk needs Java
cd ~ && mkdir sdrtrunk && cd sdrtrunk
# Download the latest linux build from the releases page:
#   https://github.com/DSheirer/sdrtrunk/releases   (grab the aarch64/linux zip)
wget <latest-linux-aarch64-zip-url> -O sdrtrunk.zip
unzip sdrtrunk.zip && cd sdrtrunk-*
./bin/sdr-trunk      # launches the GUI (needs a display or VNC)
```
In the GUI: add your RTL-SDR as a **Tuner**, create a **System → Site → Channel** for your
county's P25 control channel, paste your talkgroup aliases, hit **Play**. Audio comes out the
Pi's speaker/HDMI. This is the Top-DNG / RadioDeck style.

### Option B — trunk-recorder + rdio-scanner (headless, best web UI + archive) ⭐
Runs with no screen; you listen from any browser and every call is recorded + searchable.

**trunk-recorder** (the decoder):
```bash
# Easiest install is the official Docker image:
sudo apt install -y docker.io
mkdir -p ~/trunk-recorder/{config,media} && cd ~/trunk-recorder
```
Create `config.json` (edit freqs/talkgroups to match RadioReference):
```json
{
  "sources": [{
    "center": 852390000, "rate": 2496000, "gain": 40,
    "ppm": 0, "digitalRecorders": 4, "driver": "osmosdr", "device": "rtl=0"
  }],
  "systems": [{
    "control_channels": [851237500],
    "type": "p25", "shortName": "mycounty", "modulation": "qpsk",
    "talkgroupsFile": "talkgroups.csv",
    "uploadScript": "rdioscanner_upload.sh"
  }]
}
```
```bash
sudo docker run -d --name trunk-recorder --restart unless-stopped \
  --device /dev/bus/usb \
  -v ~/trunk-recorder/config:/app/config \
  -v ~/trunk-recorder/media:/app/media \
  robotastic/trunk-recorder:latest
```

**rdio-scanner** (the web player + archive, listens on :3000):
```bash
sudo docker run -d --name rdio-scanner --restart unless-stopped \
  -p 3000:3000 \
  -v ~/rdio-scanner:/app/data \
  chuot/rdio-scanner:latest
```
Point trunk-recorder's `rdioscanner_upload.sh` at `http://localhost:3000` with an API key you
set in rdio-scanner's admin. Then open **http://scanner.local:3000** — live audio + search/replay.

> The signal path: control channel tells trunk-recorder which voice freq a talkgroup jumped to,
> it records that call to WAV + JSON, uploads to rdio-scanner, which transcodes to AAC and serves it.

---

## Step 5 — Tune it in
- Set the **PPM** from `rtl_test` (Step 3) in your config → stops frequency drift.
- Set **center frequency** so your control channel + active voice channels fit inside the
  ~2.4 MHz sample bandwidth (one center can cover a whole 800 MHz site if channels are close).
- **Gain:** start ~40, raise until you decode cleanly but before the front end overloads
  (too much gain on a strong nearby tower = worse, not better). Add an FM filter if broadcast
  stations are swamping you.
- Import talkgroup names (RadioReference premium export → `talkgroups.csv`) so calls show
  "Dispatch / Fire Tac 2" instead of raw numbers.

---

## Step 6 — Make it permanent & remote
- **Autostart:** Docker `--restart unless-stopped` (above) survives reboot. For SDRTrunk, write a
  systemd user service (ask me for the unit file).
- **Remote listen:** install **Tailscale** (`curl -fsSL https://tailscale.com/install.sh | sh;
  sudo tailscale up`) and hit `http://<tailscale-ip>:3000` from anywhere — no port forwarding.
- **Broadcastify (optional):** rdio-scanner / trunk-recorder can stream your feed to Broadcastify
  if you want to share it (check their rules + your local laws first).

---

## Troubleshooting
| Symptom | Fix |
|---------|-----|
| `No supported devices found` | Re-seat USB; confirm the dvb_usb_rtl28xxu blacklist + reboot. |
| Decodes garbage / no voice | Wrong PPM or center freq; confirm control channel on RadioReference; lower gain if overloaded. |
| Only hear the control channel, never voice | Your system is likely **encrypted** — nothing you can do (receive-only, by design). |
| Frequent dropped calls | TCXO drift (don't use a clone dongle); set PPM; shorten coax or add LNA. |
| Undervoltage ⚡ | Use the real 27W Pi 5 PSU, not the dongle + a weak charger. |
| Overloaded in a strong-signal area | Add an FM broadcast filter / band-pass filter; reduce gain. |

---

*Want the systemd unit for SDRTrunk, a combined camera+scanner single-Pi setup, or the exact
config for a specific county (give me the county/state and I'll pull RadioReference)? Just ask.*
