# Realized — Business Plan (Master)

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
### The category sells a painkiller. We sell a vitamin.

Meditation apps are a real, proven market — Calm and Headspace are each nine-figure-revenue businesses — so the demand is not in doubt. The *durability* is. These products are positioned as treatment: you open Calm when you're anxious or can't sleep, and the moment the acute problem eases, the reason to open it eases with it. That's why wellness-app D30 retention sits around 3–8%; you cannot build a lasting subscription on a product people are actively trying to stop needing. It's a painkiller — taken under duress, abandoned on recovery.

Realized reframes the identical daily act — sit, breathe, reflect — from *fixing a bad day* to *becoming the person you're trying to be*. That's a vitamin: taken when you're already fine, as part of who you are. Vitamins are habits; painkillers aren't. Duolingo did this to language (a chore → a streak you defend), Strava to running (exercise → an identity you post), Finch to mental-health homework (a chore → a pet you keep alive). We do it to the inner life. Tagline: *Become who you're meant to be.* Mantra: *See it. Feel it. Become it.*

This cashes out in two advantages the incumbents can't easily copy. First, we **create and own a category** — a daily identity practice — rather than fight a paid-ad war on "best meditation app" against companies with nine-figure budgets. Second, our **cost structure is a weapon**: no audio licensing (sound is synthesized on-device) and near-zero marginal cost per user, which lets us survive the slow, compounding organic growth the positioning requires without burning cash we don't have.

## Executive summary
### What Realized is and where it stands

**The product is a single daily loop, not a content library.** You practice; the practice produces visible, earned progress; that progress reinforces an identity ("I'm someone who does this"); the identity brings you back tomorrow. Everything in the app serves one of two jobs — bring the user back, or justify the subscription — or it's cut. The pieces: a guided sit with on-device synthesized sound; an earned-progress system (streaks, levels, weekly leagues) that makes an otherwise invisible payoff legible; a reflective journal that accumulates, over time, into a concrete long-term plan; and one consistent guiding voice instead of an endless catalog. The moat is that unlike a library — which gets weaker the more you consume it — this gets *stronger* with use, because your accumulated history is the thing you'd lose by leaving.

**Stage.** Live on the App Store. The product is built and in users' hands; the remaining work is shipping a *finished* v1 — closing out the final polish and validating the purchase path end to end. Subscription plumbing is wired (a key bug was fixed; the Apple-side keys still need uploading before purchases validate — until then revenue is gated). The push-notification service is built; SMS is built and gated on carrier registration; the long-term-plan journal system is live. We're also distributable as an installable PWA (offline-capable) as a secondary channel.

**The goal.** Ship the finished v1 (validate purchases, close the remaining polish), stand up the organic content engine, and prove D7 retention and trial→paid payback before spending on paid acquisition. This plan is the operating manual for that run.

**North Star.** Weekly **practices completed** (felt reps), not installs. Retention targets: D1 ≥ 35% / D7 ≥ 15% / D30 ≥ 7% — beating Headspace's roughly 30/12/6.

---

## The six sub-plans at a glance

### 10 · Product & Features
The product is one loop: *practice → visible progress → identity reinforcement → return tomorrow.* Every feature earns its place by doing one of two jobs — bringing the user back or justifying the subscription. The core is a guided sit with on-device synthesized sound; progress is made legible by streaks, levels and weekly leagues (the fix for inner work being invisible); the journal accumulates into a concrete long-term plan (the deepest moat — it compounds with use); and a single guiding voice replaces the churn-prone content catalog. Roadmap spans finishing v1 and validating purchases, a sharper share loop, B2B2C pilots, then personalization grounded in the user's own history.

### 20 · Marketing
Organic-first go-to-market built on category design and the founder-meditating-around-the-world mechanic — every session lights up the map. Primary engine is short-form video at 1–2 posts/day; secondary is ASO on under-contested keywords (higher self, stoic, manifest, visualization, self-concept, shadow work, become). Growth loops are the world map and the daily state card as shareable artifacts, plus the 5-year plan as a creator story.

### 30 · Partner Ops
The practical playbook for working with marketers, branders, and UGC creators: sourcing (micro vs mid-tier), vetting, rate ranges (flat UGC vs whitelisting/Spark Ads vs affiliate), a brief template with a filled sample, deal structures, usage rights, FTC disclosure, a lightweight tracking setup, and an outreach workflow. Organic stays primary; this amplifies the aesthetic.

### 40 · Sales & Monetization
The consumer-subscription conversion engine. Tiers: **$12.99/mo**, **$69.99/yr** headline with a 7-day trial (Calm benchmark), and a **$199 lifetime** for superfans. Free→paid funnel with the paywall placed *after the first felt win*. B2B2C channels (therapists, coaches, corporate wellness, studios) as Phase 3. An illustrative revenue model at 1k / 10k / 100k MAU.

### 50 · Brand
In a category of interchangeable pastel calm-apps, a brand that stands for one specific idea *is* the differentiation. Realized stands for **becoming who you're meant to be**. Tagline *Become who you're meant to be*; mantra *See it. Feel it. Become it.*; the **Gateway** logo (a threshold onto light); austere monochrome with no accent color — a strategic choice that signals seriousness, reads instantly in a crowded feed, and is cheap to execute consistently. Fraunces + IBM Plex Mono + Inter. The **Brand Guide is canonical** — this doc references it, it does not replace it.

### 60 · Cost Breakdown
Line items and unit economics: hosting, domain, Apple Developer Program, subscription infra, map tiles, SMS, push, AI/narration, analytics, design tools, and a marketing budget band. A **lean baseline** of roughly $30–75/mo and a **growth scenario** of roughly $600–2,000/mo, most of it discretionary marketing.

---

## Risks & mitigations

| Risk | Likelihood | Mitigation |
|---|---|---|
| **Activation cliff** — most users churn in 3 days | High | First session under 60s to a *felt* win; name the identity in onboarding ("Who are you becoming?"); set the daily ritual + push permission in session 1, right after the first good session. |
| **Purchases silently fail** — subscription keys not uploaded (we're live but revenue is gated) | Live now | Upload the three Apple-side keys into the subscription dashboard; verify configured status and run a real sandbox purchase before the finished v1 ships. |
| **App Store rejection on the v1 update** (thin-wrapper, account-deletion, or metadata flags) | Low–Medium (already passed review once) | We're already live, so the baseline is approved; keep in-app account delete (built), the privacy-policy URL, the location string, and the native-feeling features (journeys, journal, map, leagues) intact so the finished-v1 update clears review too. |
| **Category confusion** — read as "another meditation app" | Medium | Lead every asset with identity over relief; own the "state-raising" frame; the austere aesthetic as the differentiator. |
| **Virality without retention** | Medium | Guardrail: never chase a viral format that doesn't lift D7; North Star is felt reps, not installs. |
| **Founder bandwidth** | High | Batch content in single outings; automate notifications; defer B2B and paid UA until retention is proven. |
| **Platform dependency** (algorithm, Apple) | Medium | Multi-channel short-form; own the email/push list; the map and 5-year plan are owned artifacts, not platform-locked. |

## 90-day action plan

### Phase 1 — Prime (weeks 1–2)
Close the finishing blockers for v1: upload the Apple-side subscription keys and verify (run a real sandbox purchase); confirm in-app account delete, privacy policy URL, and location string; cut and submit the finished build from the Mac. We're already on the store, so this is a completion-and-update push, not a cold launch. In parallel: stand up @realized on Instagram and TikTok, bank roughly three weeks of content, put up the Gateway-branded landing page, and seed the two warm creators plus a handful of micro-creators with gifted access. Register carrier compliance for SMS.

### Phase 2 — Launch (weeks 3–6)
Product Hunt plus an "anti-Calm" PR beat. Daily short-form (1–2/day across four content pillars). Turn on the daily state-card push and the in-app share card. Fire the review prompt right after a felt win or a league-up. Start ASO keyword tests (icon and screenshots). Open the paywall *after* the first felt win with a 7-day trial on the headline annual.

### Phase 3 — Compound (weeks 7–12)
Double down on the 2–3 short-form formats that hit. Iterate onboarding to lift D1/D7. Launch the first Leagues season. Run paywall and price experiments and measure trial→paid and payback. Only after D7 and payback are proven: switch on small paid UA scaling the winning organic creatives, and begin the first 1–2 B2B2C pilots.

### Milestones by day 90
App Store live with working purchases · at least 60 short-form posts shipped · D1 ≥ 35% / D7 ≥ 15% measured · a first paying cohort and a read on trial→paid · a repeatable content format identified · the headline-price decision locked.

### The single most important open decision
**The headline price point.** Lock **$69.99/yr with a 7-day trial** (the Calm benchmark) versus a lower founder's annual (around $39.99–$49.99) to win the identity-buyer early. Everything in the revenue model and paywall design flows from this.
