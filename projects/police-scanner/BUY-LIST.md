# 🛒 BUY-LIST — Real Police Scanner (RTL-SDR + Pi) — LOCKED CART

Prices checked **Dec 2026** (USD). This is the exact, build-it-now cart. US-wide links.
Works anywhere in the USA — you just plug your own county's frequencies into the software
(see SETUP-GUIDE Step 0). Reference build: GopherTrunk 24/7 SBC scanner.

---

## 🎯 THE LOCKED CART (desktop 24/7 scanner)

| # | Item | Why | Price | Where |
|---|------|-----|------:|-------|
| 1 | **Raspberry Pi 5 — 8GB** | Always-on host; 8GB headroom for trunk-recorder + web UI | ~$80 MSRP / ~$120 street | Adafruit, PiShop, CanaKit, DigiKey |
| 2 | **RTL-SDR Blog V3 + dipole kit** ⭐ | The radio + a starter antenna. (V4 was discontinued May 2026 — **buy V3**) | **$44.95** (dongle-only $37.95) | rtl-sdr.com store, Amazon `B0BMKZCKTF`, SparkFun `WRL-22957` |
| 3 | **Official 27W USB-C PSU** | Pi 5 is power-picky; stable 5A = reliability | ~$14 | Adafruit, Vilros |
| 4 | **Active Cooler** | No throttling under 24/7 DSP load | ~$12 | Vilros, Adafruit |
| 5 | **microSD 64GB A2** (high-endurance) | OS + call recordings DB | ~$12 | SanDisk Extreme/High-Endurance |
| 6 | **Pi 5 case** | Protects the board | ~$12 | any Pi 5 case |
| 7 | **Shielded active USB extension** | Moves the warm/noisy dongle away from the Pi for cleaner reception | ~$12 | any shielded active USB-A cable |

**Locked-cart total: ~$190** (≈$150 if you catch the Pi 5 8GB near MSRP, or reuse a Pi you own).

---

## 📡 Antenna — start with the included dipole, upgrade later
The dipole kit (item #2) is plenty to prove the build and hear local systems. When you're hooked,
the standard upgrade for 24/7 wideband is a **discone** mounted outside/in the attic:

| Antenna | Coverage | Price | Note |
|---------|----------|------:|------|
| Included dipole kit | tune per-band | $0 (in #2) | start here — tune elements ~8–9 cm each for 800 MHz |
| **Tram 1411 discone** ⭐ | 25–1300 MHz | ~$50 | best bang/buck outdoor upgrade; needs **SMA↔PL-259 adapter ~$8** |
| Diamond D130J discone | 25–1300 MHz | ~$160 | premium, tougher for permanent outdoor |

Plus for a real install: a short run of **LMR-240 coax** (keep it short — loss kills UHF).

---

## ⭐ Optional upgrades
- **FM broadcast band-stop filter** (~$20–30) — if strong local FM stations overload reception.
- **LNA + bias-tee** (~$25–40) — for weak/distant trunking sites (the V3 can power it over coax).
- **Second RTL-SDR V3** (~$38) — only if you want to monitor two systems/sites at once.
- **USB speaker / 3.5mm amp** (~$10) — standalone listening without a browser.
- **RadioReference premium** (~$15/yr) — one-click import your county's talkgroups into the scanner.

---

## 💵 Three ways to buy

**Minimal (reuse a Pi you own):** just #2 + #5 → **~$57**. Prove the concept, then grow.

**Standard (the locked cart above):** **~$190** — a permanent, searchable, 24/7 desktop scanner.

**Outdoor fixed:** locked cart **+ Tram 1411 discone ($50) + SMA↔PL-259 ($8) + coax ($15)** → **~$263**.

> Reality check: a comparable Uniden digital trunking scanner is **$500–650** and can't record or
> search. This undercuts it AND archives every call.

---

## ⚠️ Before you buy — the ONE check that matters
Your county's system must be **unencrypted** and a **supported type** (P25, DMR, NXDN, or analog).
Do **SETUP-GUIDE Step 0** (a free 2-minute RadioReference.com lookup for your county) FIRST.
If your local PD is encrypted, you'll still hear **fire/EMS/public-works/surrounding counties** on
this same hardware — but confirm before spending. Give me your county + state and I'll do the
lookup for you and pre-write the config.
