# Realized — Cost Breakdown & Unit Economics

Line items and unit economics for running Realized. Figures are published-rate estimates — verify current pricing before committing.

## Why the model is cheap to run
### Structurally low fixed cost

- **No audio licensing:** soundscapes are synthesized live in the browser, so there's no studio-audio or licensing bill — the single biggest cost most meditation apps carry.
- **Lightweight backend:** a small Python server with SQLite runs on one modest host, with no managed-database bill at low scale.
- **Already on the App Store, PWA as a secondary channel:** the app is live on the store and also installs as a PWA, so distribution isn't blocked on any one platform or a managed app-store dependency to keep growing.

---

## Fixed / baseline line items

| Line item | What it's for | Monthly | Annual |
|---|---|---|---|
| **Hosting** | the app server and database | $5–$20 (usage-based) | $60–$240 |
| **Domain** | realized.* | ~$1–$4 (amortized) | $12–$45 |
| **Apple Developer Program** | required to ship to the App Store | ~$8.25 | **$99** |
| **Subscription infra** | billing and entitlements | $0 (free under a revenue threshold, then ~1% of tracked revenue) | $0 at baseline |
| **Map tiles** | the world-map basemap | $0 on the free/dev tier; higher with volume | $0 at baseline |
| **SMS phone number** | the lifecycle messaging number | ~$1.15/number + ~$0.0079/SMS | ~$14 + usage |
| **Carrier registration (A2P 10DLC)** | US SMS compliance | one-time ~$4 + ~$2–$10/mo campaign fee | ~$25–$120 + fees |
| **Push notifications** | the retention engine | $0 | $0 |
| **Email (digests, later)** | transactional/marketing email | $0 on free tiers → ~$15–$20/mo paid | $0 → ~$240 |
| **AI / narration** | notification personalization, image generation, TTS | $0–$20 (template fallback; image gen pay-per-use) | $0–$240 |
| **Analytics** | funnel and retention | $0 (subscription charts + app-side admin funnel) | $0 |
| **Design/asset tools** | icon, screenshots, editing | $0–$15 (free tiers mostly suffice) | $0–$180 |

### Baseline total (lean, pre-growth)
Roughly **$30–$75/month** all-in at low scale, or **$400–$900/year** — the price of a couple of streaming subscriptions. Hosting, domain, the amortized Apple fee, a live SMS number, and occasional AI usage.

---

## Growth scenario (10k–100k MAU)
### Infra scales gently; marketing becomes the dominant line

| Line item | Monthly (growth) | Note |
|---|---|---|
| Hosting | $20–$80 | more traffic, still one small server; a managed DB upgrade at the high end |
| Subscription infra | ~1% of tracked revenue | at ~$9k/mo (100k MAU scenario) ≈ ~$90/mo |
| Map tiles | $0–$100+ | watch tile volume; cache aggressively |
| SMS | $20–$150 | scales with opted-in users × messages; quiet hours and caps bound it |
| Email | $15–$50 | a larger list |
| AI / narration | $20–$100 | more personalization, more image generation |
| Analytics | $0–$50 | if a paid tier is added |
| **Creator/UGC + paid UA** | **$500–$1,500+** | the real variable; seed-first, then flat UGC and small paid UA only after payback is proven |
| **Subtotal (ex-marketing)** | **~$100–$300/mo** | infra stays small |
| **Total (with marketing)** | **~$600–$2,000/mo** | mostly discretionary marketing |

**Annual growth range:** roughly **$7k–$24k/yr**, of which about **70–80% is marketing you control**. Pure infra at 100k MAU stays near **$300–$500/mo** — the app is structurally cheap to operate.

---

## One-time / setup costs
- **Apple Developer enrollment:** $99 (annual, charged up front; 24–48h to verify).
- **Carrier registration:** ~$4 one-time (sole-prop path) plus the ongoing campaign fee.
- **Mac with Xcode** for the signed build: assumed already owned.
- **App assets** (1024px icon, launch screen, screenshots): ~$0.

## Launch blockers & risk items
### Zero-cost items that still gate delivery
- **Subscription keys not uploaded (live revenue blocker):** we're on the store, but until the Apple-side keys are uploaded to the subscription dashboard, purchases silently fail — so revenue is gated even though the app is live. No cost to fix; verify configured status and run a real sandbox purchase before the finished v1 ships.
- **Rotate the SMS auth token:** a routine security hygiene step before launch.
- **SMS stays in dry-run** until carrier registration is approved — no delivery spend until then; flip to live after approval.

---

## Unit economics snapshot
### Ties to the Sales Plan
- **Blended net ARPU (paid):** ~$55/yr (headline annual mix, minus store fees and subscription infra).
- **LTV per paying user:** ~$122 (at 55% annual retention).
- **Variable cost per active user:** effectively pennies — synthesized sound, no streaming, SQLite — so the model is high-margin at the margin.
- **Break-even:** the ~$30–$75/mo baseline is covered by roughly **10–20 paying users** at $55 net ARPU — a few hundred MAU at 2% paid. Beyond that, nearly every marginal dollar funds marketing or profit.
- **Spend discipline:** keep paid UA at roughly 5% of effort until D7 retention and trial→paid payback are proven; then scale paid only while **LTV:CAC ≥ 3:1**.

**Bottom line:** Realized can reach the App Store and run indefinitely on well under $100/month. The only cost that meaningfully grows is marketing — a throttle, not a fixed bill. The financial risk is low; the scarce resource is founder attention, not cash.
