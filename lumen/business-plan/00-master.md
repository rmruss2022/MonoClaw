# Realized — Business Plan (Master)

![Realized — Business Plan (Master)](/atlas/img/l/d_8aef84a26aa2e3.webp)

*Last updated: 2026-12-07. Founder: Matthew. Internal planning doc. All forward-looking numbers are **assumptions**, not forecasts.*

This is the index and mirror of the Realized business plan. Read this alone and you get the whole picture; follow the links for depth. The plan is split across seven library docs:

- **00 · Business Plan (Master)** — this doc: thesis, executive summary, synopses of all six sub-plans, risks, and the 90-day action plan.
- **10 · [Product & Features Deep-Dive](10-product.md)** — feature-by-feature breakdown + roadmap.
- **20 · [Marketing Plan](20-marketing.md)** — GTM, 90-day launch, channels, cadence, growth loops.
- **30 · [Partner Ops: Marketers, Branders & UGC Creators](30-partners.md)** — sourcing, rates, briefs, deals, rights, FTC, tracking.
- **40 · [Sales Plan & Monetization](40-sales.md)** — pricing, funnel, B2B2C, illustrative revenue model.
- **50 · [Brand](50-brand.md)** — condensed brand, pointing to the canonical Brand Guide.
- **60 · [Cost Breakdown & Unit Economics](60-costs.md)** — line items, lean + growth tables.

---

## The thesis

**Realized is not a meditation app — it's an identity practice.** Calm and Headspace sell *relief* (stress, sleep, anxiety). Realized sells *becoming*: a daily ritual to **see, feel, and operate from your highest self**. Tagline: *Become who you're meant to be.* Mantra: *See it. Feel it. Become it.*

We win by (1) owning a category the incumbents can't follow us into — **"state-raising / self-concept practice"** — and (2) making the brand itself the growth engine: a distinctive austere monochrome aesthetic where every screen is screenshot-bait, a living world map that lights up with every sit, and a Self-Authoring 5-Year Plan that gives creators a credible, repeatable story ("it built me a real 5-year plan, in my own words").

## Executive summary

Realized (formerly Lumen) is a gamified identity-practice app: guided meditation + breath orb, live-synthesized soundscapes, a Light/XP + streak + weekly-league progression (Ember → Spark → Glow → Flare → Beacon → Nova → Supernova), a **living world map** that lights a pin for every sit, guided Journeys through real traditions (Stoics, Deities & Devotion, Foundations), and a **Self-Authoring 5-Year Plan journal** modeled on Jordan Peterson's Past/Present/Future suite across eight life pillars.

**Stage.** Product is built and live in production on Railway as an installable PWA (service-worker, offline-capable). RevenueCat subscription plumbing is wired (a V1/V2 key bug was fixed 2026-12-07; the Apple-side keys still need to be uploaded in the RevenueCat dashboard before purchases validate). An intelligent notification service (Expo push) is built. SMS is built but gated on A2P 10DLC carrier registration. The 5-Year Plan system is validated and live.

**Team.** Solo, AI-assisted founder (Matthew + AI agents). Very lean, near-zero fixed cost. The content machine (image + reel pipelines, narration scripts) is already built.

**The ask / goal.** Ship the App Store build (close the RevenueCat-Apple gap, add in-app account deletion, privacy policy, location string), stand up the organic content engine, and prove D7 retention + trial→paid payback before spending a dollar on paid acquisition. This plan is the operating manual for that run.

**North Star:** weekly **practices completed** (felt reps), not installs. Retention targets (assumption): D1 ≥ 35% / D7 ≥ 15% / D30 ≥ 7% — i.e. beat Headspace's ~30/12/6.

---

## Synopses of the six sub-plans

**10 · Product & Features.** Realized's loop is *practice → visible progress → identity reinforcement*. Core features: meditation with a breath orb and live-synthesized soundscapes (no audio-file licensing cost); Light/XP with streak + time-of-day multipliers; weekly leagues + leaderboards; the living Leaflet/CARTO world map; the Self-Authoring 5-Year Plan across 8 pillars (Family, Relationships, Career, Finances, Health, Hobbies, Inner Growth, Purpose) with a Vision/Drift/Goal/Why/Step capstone per pillar; guided narration in one consistent "Lumen" oracle voice; an intelligent notification service (the #1 retention lever); profile/achievements/collection; and a community feed. Roadmap runs near-term (App Store launch, paywall, Leagues season), mid (social/share-cards, B2B2C pilots), long (AI-personalized journeys and copy).

**20 · Marketing.** Builds on the existing organic-first GTM: STP positioning, category design, AARRR funnel, and the founder-meditating-around-the-world Instagram mechanic ("every sit lights up the map"). Primary engine is short-form video (TikTok/Reels/Shorts) at 1–2/day; secondary is ASO on under-contested keywords (higher self, stoic, manifest, visualization, self-concept, shadow work, become). Growth loops: the world map and the daily "state card" as shareable artifacts, and the 5-year-plan as a creator story. Includes a concrete 90-day launch plan and content cadence.

**30 · Partner Ops.** The gap: how to work with marketers, branders, and UGC creators. Concrete sourcing (micro vs mid-tier), vetting, rate ranges (flat UGC vs whitelisting/Spark Ads vs affiliate/rev-share), a brief template + a filled sample brief, deal structures (flat UGC, performance/affiliate, equity/ambassador), usage rights & whitelisting, FTC disclosure, a lightweight tracking setup (promo codes / UTM / RevenueCat offer codes), and an outreach workflow.

**40 · Sales & Monetization.** The consumer-subscription conversion engine. Proposed tiers (assumptions): **$12.99/mo**, **$69.99/yr** (headline, 7-day trial, benchmarked to Calm), and **$199 lifetime** for superfans. Free→paid funnel with the paywall placed *after the first felt win*, not on launch. B2B2C channels (therapists, coaches, corporate wellness, studios) as Phase 3. Illustrative revenue model at 1k / 10k / 100k MAU with labeled conversion and LTV assumptions.

**50 · Brand.** Condensed: name Realized; tagline *Become who you're meant to be*; mantra *See it. Feel it. Become it.*; the **Gateway** logo (a threshold/arch opening onto light); austere monochrome palette (Ink/Bone, no accent color); Fraunces + IBM Plex Mono + Inter; the oracle-that-empowers voice; the "practice of becoming" positioning. The **Brand Guide is canonical** — this doc references it, it does not replace it.

**60 · Costs & Unit Economics.** Real line items for the lean stack: Railway hosting, domain, Apple Developer Program ($99/yr), RevenueCat (free under threshold, then %), CARTO/Leaflet map tiles, Twilio/SMS (A2P 10DLC), Expo push / email, AI/narration, analytics, design tools, and a marketing/UGC budget band. Monthly + annual tables at a **lean baseline (~$30–75/mo)** and a **growth scenario (~$600–2,000/mo, mostly marketing)**. Honest for a solo AI-assisted founder.

---

## Risks & mitigations

| Risk | Likelihood | Mitigation |
|---|---|---|
| **Activation cliff** — ~80% of users churn in 3 days | High | First session < 60s to a *felt* win; name the identity in onboarding ("Who are you becoming?"); set the daily ritual + push permission in session 1 (after the first good sit, not on launch). |
| **RevenueCat → Apple gap** — purchases silently fail | Live now | Upload the three Apple-side keys (In-App Purchase Key, App Store Connect API Key, Vendor #) into the RevenueCat dashboard; verify `*_configured: true` via the V2 API before launch. V1/V2 key bug already fixed. |
| **App Store rejection** (4.2 thin-wrapper, 5.1.1 account deletion, 2.1) | Medium | In-app account delete (built), privacy policy URL, location permission string, real native-feeling features (journeys/journal/map/leagues) carry it past "just a website." |
| **Category confusion** — read as "another meditation app" | Medium | Lead every asset with identity > relief; own the "state-raising" frame; austere aesthetic as differentiator. |
| **Virality without retention** | Medium | Guardrail: never chase a viral format that doesn't lift D7; North Star is felt reps, not installs. |
| **Solo founder bandwidth** | High | AI-assisted pipelines (image/reel/narration already built); batch content in single outings; automate notifications; defer B2B and paid UA until retention proven. |
| **Platform dependency** (TikTok/IG algorithm, Apple) | Medium | Multi-channel short-form; own the email/push list; the map + 5-year-plan are owned artifacts, not platform-locked. |
| **Single-host dependency** (Railway) | Low–Med | Stdlib Python server is portable; keep a documented migration path; monitor uptime. |

## 90-day action plan

**Phase 1 — Prime (wks 1–2).** Close the launch blockers: upload Apple-side RevenueCat keys and verify; confirm in-app account delete + privacy policy URL + location string; ship the App Store build via Capacitor from the Mac. Stand up @realized on IG + TikTok (Instagram Playbook mechanic), bank ~3 weeks of content using the existing pipelines, put up the Gateway-branded landing/waitlist, seed 10 micro-creators (gift lifetime). Register A2P 10DLC and rotate the leaked Twilio token.

**Phase 2 — Launch (wks 3–6).** Product Hunt + "the anti-Calm" PR beat. Daily short-form (1–2/day, 4 pillars rotating). Turn on the daily state-card push + the in-app share-card. Fire the review prompt right after a felt win / league-up. Start ASO keyword A/B tests (icon + screenshots). Open the paywall *after* first felt win with a 7-day trial on $69.99/yr headline.

**Phase 3 — Compound (wks 7–12).** Double down on the 2–3 short-form formats that hit. Iterate onboarding to lift D1/D7. Launch the first Leagues season. Run paywall/price experiments and measure trial→paid + payback. Only after D7 and payback are proven: switch on small paid UA scaling the winning organic creatives, and begin the first 1–2 B2B2C pilots (a coach or small studio).

**Milestones to hit by day 90 (assumptions/targets):** App Store live with working purchases · ≥60 short-form posts shipped · D1 ≥ 35% / D7 ≥ 15% measured · first paying cohort + a read on trial→paid · a repeatable content format identified · the single pricing decision locked.

**The single most important open decision:** the **headline price point** — lock **$69.99/yr with a 7-day trial** (Calm benchmark) vs. a lower "founder's" annual (e.g. $39.99–$49.99) to win the identity-buyer early. Everything in the revenue model and paywall design flows from this.
