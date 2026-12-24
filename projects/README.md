# 📚 Projects Library

Index of everything built in here. Each project is a self-contained folder. DIY **hardware**
builds follow a `README.md` + `BUY-LIST.md` + `SETUP-GUIDE.md` pattern (overview → what to buy →
how to build it).

---

## 🔨 DIY Hardware Builds

| Project | What it is | Cost (Dec 2026) | Docs |
|---------|-----------|----------------:|------|
| [**iot-camera**](./iot-camera/) | Raspberry Pi 5 night-vision IoT camera (NoIR + IR illuminator). Live stream, motion detection, optional AI object detection (Frigate + Coral). Remote via Tailscale. | ~$176–190 | [README](./iot-camera/README.md) · [Buy](./iot-camera/BUY-LIST.md) · [Setup](./iot-camera/SETUP-GUIDE.md) |
| [**police-scanner**](./police-scanner/) | Real digital police/EMS/fire scanner — Pi 5 + RTL-SDR, follows P25 trunked systems, decodes unencrypted voice, browser UI to listen + replay. | ~$57–263 | [README](./police-scanner/README.md) · [Buy](./police-scanner/BUY-LIST.md) · [Setup](./police-scanner/SETUP-GUIDE.md) |
| [**police-rf-detector**](./police-rf-detector/) | The "BLINDSPOT"-style gadget from the reel — an ESP32-DIV multi-band RF scanner. Honest writeup: it sniffs 2.4GHz WiFi/BLE, it is **not** a radar detector. | ~$30–65 | [README](./police-rf-detector/README.md) · [Buy](./police-rf-detector/BUY-LIST.md) · [Setup](./police-rf-detector/SETUP-GUIDE.md) |

> 💡 The **camera** and **scanner** can share a single 8GB Pi 5 (SDR on USB, camera on the ribbon
> port). Ask and I'll merge the two setups onto one box.

---

## 💻 Software / Agents / Dashboards

| Project | What it is |
|---------|-----------|
| [auth-agent](./auth-agent/) | Autonomous prior-authorization engine (agentic healthcare platform). |
| [raves](./raves/) | NYC raves tracker — pulls weekly recs from Discord into a SQLite-backed dashboard. |
| [vision-controller](./vision-controller/) | Real-time hand-gesture recognition + gesture-driven window manager for macOS. |
| [doctor-strange-hand-lab](./doctor-strange-hand-lab/) | In-browser MediaPipe hand-tracking "magic ring" demo. |
| [arbitrage-scanner](./arbitrage-scanner/) | Arbitrage scanning project. |
| [agent-swarm-template](./agent-swarm-template/) | Template for multi-agent swarms. |
| [homeclaw](./homeclaw/) | Home automation project. |
| [jobs](./jobs/) | Jobs service. |
| [moltbook-dashboard](./moltbook-dashboard/) | Moltbook dashboard. |
| [rolodex](./rolodex/) | Contacts/rolodex service. |
| [todo-service](./todo-service/) | Todo service. |

*(Software projects without a README are earlier/experimental builds — ask and I'll document any of them.)*

---

## Adding a new build

Hardware project → create `projects/<name>/` with:
1. **README.md** — what it does, what it can't, cost tiers, legal notes
2. **BUY-LIST.md** — exact parts, verified prices/links, buy tiers
3. **SETUP-GUIDE.md** — step-by-step assembly + software

Then add a row to the table above.
