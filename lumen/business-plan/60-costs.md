# Realized — Cost Breakdown & Unit Economics

![Realized — Cost Breakdown & Unit Economics](/atlas/img/l/d_211a4e91e9df89.webp)

*Real line items for THIS lean stack, for a solo AI-assisted founder (Matthew + AI agents). Every figure is an **assumption / published-rate estimate** — verify current pricing before committing. Stack reality: single-file stdlib Python server + HTML/JS on Railway, installable PWA → TestFlight/App Store via Capacitor, RevenueCat subscriptions, soundscapes synthesized live in-browser (no audio-file licensing), Leaflet + CARTO map, Expo push, Twilio SMS.*

## Why this stack is cheap by design
- **No audio licensing:** soundscapes are synthesized live in-browser — the single biggest cost most meditation apps carry (studio audio + licensing) is ~$0 here.
- **No third-party server deps:** stdlib Python + SQLite → one small host, no managed DB bill at low scale.
- **AI-assisted content:** image + reel + narration pipelines already built → marginal content cost near zero.
- **PWA-first:** phones can install today with no Apple account; App Store is an upgrade, not a prerequisite.

---

## Fixed / baseline line items (assumptions)

| Line item | What it's for | Monthly (assumption) | Annual |
|---|---|---|---|
| **Railway hosting** | the Python server + SQLite | $5–$20 (usage-based; ~$5 hobby → $20 as traffic grows) | $60–$240 |
| **Domain** | realized.* (or keep lumen.ai) | ~$1–$4 (amortized $12–$45/yr) | $12–$45 |
| **Apple Developer Program** | required to ship to App Store | ~$8.25 | **$99** |
| **RevenueCat** | subscription infra | $0 (free under ~$2,500/mo tracked revenue, then ~1% of tracked revenue) | $0 at baseline |
| **CARTO map tiles** | the world-map basemap (via Leaflet) | $0 on free/dev tier; paid plans start ~$0 → higher with volume | $0 at baseline |
| **Twilio phone number** | SMS lifecycle number (+1 954…) | ~$1.15/number + ~$0.0079/SMS | ~$14 + usage |
| **Twilio A2P 10DLC** | US carrier registration (one-time + small monthly) | brand reg ~$4 one-time + campaign ~$2–$10/mo (sole-prop low-volume) | ~$25–$120 + fees |
| **Expo push** | push notifications | $0 (Expo push is free; EAS build tier optional) | $0 |
| **Email (digests, later)** | transactional/marketing email | $0 on free tiers (e.g. ~3k–10k emails free) → ~$15–$20/mo paid | $0 → ~$240 |
| **AI / narration** | Gemini personalization (notif copy), image gen, any TTS | $0–$20 (best-effort Gemini layer has template fallback; image gen pay-per-use) | $0–$240 |
| **Analytics** | funnel/retention | $0 (RevenueCat charts + app-side admin funnel; or a free analytics tier) | $0 |
| **Design/asset tools** | icon, screenshots, editing | $0–$15 (Canva/CapCut free tiers mostly suffice) | $0–$180 |

### Baseline total (lean, pre-growth)
**~$30–$75 / month** all-in at low scale (Railway + domain + Apple amortized + a live Twilio number + occasional AI usage). **~$400–$900 / year.** A solo founder can run Realized for the price of a couple of streaming subscriptions.

---

## Growth scenario (traction, ~10k–100k MAU)
Infra scales gently; **marketing becomes the dominant line** (and it's optional/throttleable).

| Line item | Monthly (growth, assumption) | Note |
|---|---|---|
| Railway hosting | $20–$80 | more traffic, still one small server; SQLite may need WAL tuning or a managed DB upgrade at the high end |
| RevenueCat | ~1% of tracked revenue | e.g. at ~$9k/mo revenue (100k MAU scenario) ≈ ~$90/mo |
| CARTO map tiles | $0–$100+ | watch tile request volume; cache aggressively |
| Twilio SMS | $20–$150 | scales with opted-in users × messages; quiet-hours + caps keep it bounded |
| Email | $15–$50 | larger list |
| AI / narration | $20–$100 | more personalization, more image/reel generation |
| Analytics | $0–$50 | if a paid tier is added |
| **Creator/UGC + paid UA** | **$500–$1,500+** | the real variable; seed-first then flat UGC ($250–$1,200/bundle) + small paid UA only after payback is proven |
| **Subtotal (ex-marketing)** | **~$100–$300/mo** | infra stays small |
| **Total (with marketing)** | **~$600–$2,000 / mo** | mostly discretionary marketing |

**Annual growth range:** roughly **$7k–$24k/yr**, of which **~70–80% is marketing you control**. Pure infra at 100k MAU stays near **$300–$500/mo** — the app is structurally cheap to operate.

---

## One-time / setup costs (assumptions)
- Apple Developer enrollment: **$99** (annual, but the first charge is up-front; 24–48h to verify).
- A2P 10DLC brand registration: **~$4 one-time** (sole-prop path, no EIN) + ongoing campaign fee.
- Mac with Xcode for the signed build: **assumed already owned** (MacBook Pro).
- App assets (1024px icon, launch screen, screenshots): **~$0** with the existing pipelines.

## Housekeeping / risk items that affect cost & delivery
- **RevenueCat ⇄ Apple gap (live blocker):** the three Apple-side keys (In-App Purchase Key, App Store Connect API Key, Vendor #) must be uploaded in the RevenueCat dashboard or purchases silently fail — **$0 cost, but gates all revenue.** Verify `*_configured: true` via the V2 API.
- **Rotate the leaked Twilio auth token** (pasted in chat) — security, not cost.
- **SMS stays in `dryrun` until A2P approved** — no delivery spend until then; flip to `live` after approval.

---

## Unit economics snapshot (ties to the Sales Plan)
- **Blended net ARPU (paid):** ~$55/yr (assumption; headline $69.99 annual mix, minus Apple 15–30% + RevenueCat ~1%).
- **LTV per paying user:** ~$122 (assumption; 55% annual retention).
- **Variable cost per active user:** effectively pennies (no audio streaming, synthesized sound, SQLite) — the model is **high-margin** at the margin.
- **Break-even:** the ~$30–$75/mo baseline is covered by **roughly 10–20 paying users** at $55 net ARPU — i.e. **a few hundred MAU at 2% paid**. Beyond that, nearly every marginal dollar funds marketing or profit.
- **Spend discipline:** keep paid UA at ~5% of effort until **D7 retention and trial→paid payback are proven**; then scale paid only while **LTV\:CAC ≥ 3:1**.

**Bottom line:** Realized can reach the App Store and run indefinitely on **well under $100/month**. The only cost that meaningfully grows is marketing — and that's a throttle, not a fixed bill. For a solo AI-assisted founder, the financial risk is low; the scarce resource is founder attention, not cash.
