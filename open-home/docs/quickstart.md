# Quickstart

From zero to **"Hey Jarvis"** in about 20 minutes. This is the fast path; each
step links to a deeper guide if you want the details.

## What you'll need

- A **Raspberry Pi 4** (2GB+), an old laptop, a mini PC, or any Linux box.
- A network connection (Wi‑Fi or Ethernet).
- A **Claude (Anthropic) API key** — the brain. Everything else is optional.
- 20 minutes.

## 1 · Install the hub (~5 min)

On your Pi or Linux box, run:

```bash
curl -fsSL https://openhome.studio/install | bash
```

The installer checks for git, Node ≥ 22, and Python 3 (installing them if it
can), clones openhome to `~/openhome`, installs dependencies, writes a keys file
at `~/.openhome/openhome.env`, installs a background service, and starts the hub.
See **[Installation](/docs/installation)** for exactly what it does and manual
options.

## 2 · Add your keys (~8 min)

```bash
openhome edit        # opens ~/.openhome/openhome.env
```

At minimum set `ANTHROPIC_API_KEY`. Add Spotify, ElevenLabs, and Calendar keys
if you want music, spoken replies, and your schedule in the briefing. Then:

```bash
openhome restart
```

Full list of every setting: **[Configuration](/docs/configuration)**.

## 3 · Open the dashboard & app (~2 min)

Visit **http://localhost:4700** (or `http://<your-pi>.local:4700`) in a browser,
or download the openhome app. One dashboard for music, lights, climate, cameras,
and cooking. See the **[App Guide](/docs/app-guide)**.

## 4 · Connect your devices (~5 min)

The hub scans your network for lights, speakers, and sensors (Matter, ESPHome,
Zigbee, and more). Tap to add them to a room. See
**[Connecting Devices](/docs/devices)**.

## 5 · Say the word

Wake it with **"Hey Jarvis"** and try:

- *"Hey Jarvis, good morning."* — your morning scene (warm light, music, briefing).
- *"Hey Jarvis, play some jazz."*
- *"Hey Jarvis, turn the living room orange."*
- *"Hey Jarvis, what can I make for four people that's vegan?"* — the cooking agent.

The full command catalog is in the **[Voice Guide](/docs/voice)**.

---

**Next:** [Scenes & Routines](/docs/scenes) · [Cooking Agent](/docs/cooking) ·
[Updating](/docs/updating) · [Troubleshooting](/docs/troubleshooting)
