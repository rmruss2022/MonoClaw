# Realized — Business Plan (Master)

![Realized — Business Plan (Master)](/atlas/img/l/d_8aef84a26aa2e3.webp)

This is the overview and index of the Realized business plan. Read this alone and you get the whole picture; follow the links for depth. The plan lives across seven docs:

- **00 · Business Plan (Master)** — thesis, executive summary, synopses of all six sub-plans, risks, and the 90-day action plan.
- **10 · [Product & Features](10-product.md)** — feature-by-feature breakdown and roadmap.
- **20 · [Marketing Plan](20-marketing.md)** — go-to-market, 90-day launch, channels, cadence, growth loops.
- **30 · [Partner Ops](30-partners.md)** — working with marketers, branders, and UGC creators.
- **40 · [Sales & Monetization](40-sales.md)** — pricing, funnel, B2B2C, revenue model.
- **50 · [Brand](50-brand.md)** — the condensed brand, pointing to the canonical Brand Guide.
- **60 · [Cost Breakdown](60-costs.md)** — line items and unit economics.

---

## The thesis
### Realized is an identity practice, not a meditation app

Calm and Headspace sell *relief* — stress, sleep, anxiety. Realized sells *becoming*: a daily ritual to see, feel, and operate from your highest self. Tagline: *Become who you're meant to be.* Mantra: *See it. Feel it. Become it.*

We win two ways. First, we own a category the incumbents can't follow us into — **state-raising / self-concept practice**. Second, the brand itself is the growth engine: an austere monochrome aesthetic where every screen is screenshot-bait, a living world map that lights up with every session, and a Self-Authoring 5-Year Plan that gives users and creators a credible, repeatable story — "it built me a real 5-year plan, in my own words."

## Executive summary
### What Realized is and where it stands

Realized is a gamified identity-practice app: guided meditation with a breath orb, live-synthesized soundscapes, a Light/XP + streak + weekly-league progression (Ember → Spark → Glow → Flare → Beacon → Nova → Supernova), a **living world map** that lights a pin for every session, guided Journeys through real traditions (Stoics, Deities & Devotion, Foundations), and a **Self-Authoring 5-Year Plan journal** across eight life pillars.

**Stage.** The product is built and live in production as an installable PWA (offline-capable). Subscription plumbing is wired (a key bug was fixed; the Apple-side keys still need uploading before purchases validate). An intelligent push-notification service is built. SMS is built and gated on carrier registration. The 5-Year Plan system is live.

**The goal.** Ship the App Store build, stand up the organic content engine, and prove D7 retention and trial→paid payback before spending on paid acquisition. This plan is the operating manual for that run.

**North Star.** Weekly **practices completed** (felt reps), not installs. Retention targets: D1 ≥ 35% / D7 ≥ 15% / D30 ≥ 7% — beating Headspace's roughly 30/12/6.

---

## The six sub-plans at a glance

### 10 · Product & Features
Realized runs one loop: *practice → visible progress → identity reinforcement → return tomorrow.* Meditation with a breath orb and live-synthesized soundscapes; Light/XP with streak and time-of-day multipliers; weekly leagues and leaderboards; the living world map; the Self-Authoring 5-Year Plan across eight pillars; a single consistent guided-narration voice; an intelligent notification service; profile, achievements, and a community feed. Roadmap spans App Store launch, social share-cards and B2B2C pilots, then AI-personalized journeys.

### 20 · Marketing
Organic-first go-to-market built on category design and the founder-meditating-around-the-world mechanic — every session lights up the map. Primary engine is short-form video at 1–2 posts/day; secondary is ASO on under-contested keywords (higher self, stoic, manifest, visualization, self-concept, shadow work, become). Growth loops are the world map and the daily state card as shareable artifacts, plus the 5-year plan as a creator story.

### 30 · Partner Ops
The practical playbook for working with marketers, branders, and UGC creators: sourcing (micro vs mid-tier), vetting, rate ranges (flat UGC vs whitelisting/Spark Ads vs affiliate), a brief template with a filled sample, deal structures, usage rights, FTC disclosure, a lightweight tracking setup, and an outreach workflow. Organic stays primary; this amplifies the aesthetic.

### 40 · Sales & Monetization
The consumer-subscription conversion engine. Tiers: **$12.99/mo**, **$69.99/yr** headline with a 7-day trial (Calm benchmark), and a **$199 lifetime** for superfans. Free→paid funnel with the paywall placed *after the first felt win*. B2B2C channels (therapists, coaches, corporate wellness, studios) as Phase 3. An illustrative revenue model at 1k / 10k / 100k MAU.

### 50 · Brand
Name Realized; tagline *Become who you're meant to be*; mantra *See it. Feel it. Become it.*; the **Gateway** logo (a threshold opening onto light); austere monochrome palette (Ink/Bone, no accent color); Fraunces + IBM Plex Mono + Inter; an oracle-that-empowers voice. The **Brand Guide is canonical** — this doc references it, it does not replace it.

### 60 · Cost Breakdown
Line items and unit economics: hosting, domain, Apple Developer Program, subscription infra, map tiles, SMS, push, AI/narration, analytics, design tools, and a marketing budget band. A **lean baseline** of roughly $30–75/mo and a **growth scenario** of roughly $600–2,000/mo, most of it discretionary marketing.

---

## Risks & mitigations

| Risk | Likelihood | Mitigation |
|---|---|---|
| **Activation cliff** — most users churn in 3 days | High | First session under 60s to a *felt* win; name the identity in onboarding ("Who are you becoming?"); set the daily ritual + push permission in session 1, right after the first good session. |
| **Purchases silently fail** — subscription keys not uploaded | Live now | Upload the three Apple-side keys into the subscription dashboard; verify configured status before launch. |
| **App Store rejection** (thin wrapper, account deletion, metadata) | Medium | In-app account delete (built), privacy policy URL, location permission string, and real native-feeling features (journeys, journal, map, leagues) carry it past "just a website." |
| **Category confusion** — read as "another meditation app" | Medium | Lead every asset with identity over relief; own the "state-raising" frame; the austere aesthetic as the differentiator. |
| **Virality without retention** | Medium | Guardrail: never chase a viral format that doesn't lift D7; North Star is felt reps, not installs. |
| **Founder bandwidth** | High | Batch content in single outings; automate notifications; defer B2B and paid UA until retention is proven. |
| **Platform dependency** (algorithm, Apple) | Medium | Multi-channel short-form; own the email/push list; the map and 5-year plan are owned artifacts, not platform-locked. |

## 90-day action plan

### Phase 1 — Prime (weeks 1–2)
Close the launch blockers: upload the Apple-side subscription keys and verify; confirm in-app account delete, privacy policy URL, and location string; ship the App Store build from the Mac. Stand up @realized on Instagram and TikTok, bank roughly three weeks of content, put up the Gateway-branded landing/waitlist, and seed 10 micro-creators with gifted lifetime access. Register carrier compliance for SMS.

### Phase 2 — Launch (weeks 3–6)
Product Hunt plus an "anti-Calm" PR beat. Daily short-form (1–2/day across four content pillars). Turn on the daily state-card push and the in-app share card. Fire the review prompt right after a felt win or a league-up. Start ASO keyword tests (icon and screenshots). Open the paywall *after* the first felt win with a 7-day trial on the headline annual.

### Phase 3 — Compound (weeks 7–12)
Double down on the 2–3 short-form formats that hit. Iterate onboarding to lift D1/D7. Launch the first Leagues season. Run paywall and price experiments and measure trial→paid and payback. Only after D7 and payback are proven: switch on small paid UA scaling the winning organic creatives, and begin the first 1–2 B2B2C pilots.

### Milestones by day 90
App Store live with working purchases · at least 60 short-form posts shipped · D1 ≥ 35% / D7 ≥ 15% measured · a first paying cohort and a read on trial→paid · a repeatable content format identified · the headline-price decision locked.

### The single most important open decision
**The headline price point.** Lock **$69.99/yr with a 7-day trial** (the Calm benchmark) versus a lower founder's annual (around $39.99–$49.99) to win the identity-buyer early. Everything in the revenue model and paywall design flows from this.
