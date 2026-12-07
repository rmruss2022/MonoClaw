# Realized — Sales Plan & Monetization

![Realized — Sales Plan & Monetization](/atlas/img/l/d_259a2ec58a86c6.webp)

*For a consumer subscription app, "sales" = the monetization/conversion engine. Every number here is a labeled **assumption**, benchmarked to public comps (Calm ~$69.99/yr, Headspace, Finch, Stoic). RevenueCat handles the subscription plumbing; the premium entitlement is `premium`.*

## Pricing & tiers (proposed — assumptions)

| Tier | Price (assumption) | Rationale |
|---|---|---|
| **Free** | $0 | One free Deep pillar + core meditation + Light/leagues/map. Enough to build the habit and feel one win. The habit is the funnel. |
| **Monthly** | **$12.99/mo** | Anchors the annual; benchmarked just above Calm/Headspace monthly. Deliberately a "bad deal" vs annual to push annual. |
| **Annual (headline)** | **$69.99/yr** (7-day trial) | The Calm benchmark; the number the category has trained buyers to accept. ~55% discount vs monthly. **This is the headline price.** |
| **Annual (founder's, A/B)** | **$39.99–$49.99/yr** | A/B test to win the identity-buyer early and lift trial→paid; trades ARPU for conversion + reviews + word-of-mouth. |
| **Lifetime** | **$199** | For superfans; strong with aesthetic/identity audiences (one-time, no churn, instant cash). Cap availability or make it a "founding member" moment. |

**The open decision:** lock **$69.99/yr** (max ARPU, category-standard) vs. a **founder's $39.99–$49.99/yr** (max early conversion + social proof). Recommendation: launch the founder's annual as a time-boxed "founding member" price to win the first cohort and reviews, then step up to $69.99 once retention/payback is proven. Keep monthly at $12.99 throughout as the annual anchor.

## What's free vs premium
- **Free:** core meditation + breath orb + soundscapes, Light/XP, streaks, leagues/leaderboards, the world map, Daily journal, one free Deep pillar.
- **Premium (`premium` entitlement):** all 8 Deep pillars + the full 5-Year Plan, Season journal, the full Journeys library (Stoics, Deities & Devotion, Foundations), advanced soundscapes, and future premium features.

---

## The free → paid conversion funnel

1. **Onboarding** names the identity ("Who are you becoming?") → ends in a 60–90s *felt win*, not a measurement gate. Set the daily ritual + push permission here (session 1).
2. **Habit build (free).** Light, streak, map, leagues make progress visible. Notifications bring them back. No pressure yet.
3. **Paywall trigger — after the first felt win + a taste of a Journey**, not on launch. Sell the *identity* ("keep becoming"), not a feature list. The 5-year-plan ("author all 8 pillars") and a locked Journey lesson are the strongest natural gates.
4. **7-day free trial** on the annual → RevenueCat manages trial→paid. Fire a value reminder mid-trial (push) and a "trial ending" nudge.
5. **Recover.** Win-back notifications for churned/expired; the plan is the sunk-cost anchor ("your 5-year plan is waiting").

**Paywall placement rule:** moment of *felt value*, never a cold launch gate. Triggers: after a strong sit, on opening a locked pillar/Season, on a league-up celebration, on the 5-year-plan screen.

---

## B2B2C / partnership channels (Phase 3 — after consumer retention is proven)
- **Therapists & coaches** — a tool to assign between sessions; the 5-year-plan and journal are natural homework. Offer seats or a referral/affiliate code.
- **Corporate wellness** — B2B wellness is a large market (~$1.19B, directional) and the incumbents' real growth engine; pursue only once consumer D7/payback is proven. Per-seat annual licenses.
- **Studios & communities** — yoga/meditation studios, discipline/"lock-in" communities: bundle access or co-branded challenges (the world map is a natural group mechanic).
Don't chase B2B early — it distracts from the consumer retention that de-risks everything.

---

## Conversion & LTV assumptions (clearly labeled)

Assumptions for the illustrative model:
- **Free → paid trial start:** 4% of MAU (blended; identity audiences convert above wellness average, offset by a generous free tier).
- **Trial → paid:** 50% (7-day trial, value-first paywall).
- ⇒ **Paid conversion ≈ 2% of MAU** (conservative for freemium; ranges 1–5%).
- **Blended ARPU (paid):** ~$55/yr net of store fees and monthly/annual mix (headline $69.99 annual, some monthly, minus Apple's 15–30%).
- **Annual retention of paid:** 55% (so **LTV ≈ $55 / (1 − 0.55) ≈ $122** per paying user, simple geometric).
- **Store commission:** 30% year 1, 15% after year 1 (Apple small-business rate assumed).

## Illustrative revenue model (assumptions — not forecasts)

At **2% of MAU paid**, blended net ARPU **~$55/yr**:

| Scale | MAU | Paying (2%) | Net annual revenue (≈ paying × $55) | Monthly ≈ |
|---|---|---|---|---|
| **Early** | 1,000 | 20 | **~$1,100/yr** | ~$90/mo |
| **Traction** | 10,000 | 200 | **~$11,000/yr** | ~$920/mo |
| **Scale** | 100,000 | 2,000 | **~$110,000/yr** | ~$9,200/mo |

Sensitivity (at 100k MAU): at **1% paid** ⇒ ~$55k/yr; at **3% paid** ⇒ ~$165k/yr; at **5% paid** ⇒ ~$275k/yr. A lifetime-tier cohort adds one-time cash on top (e.g. 100 lifetimes × $199 ≈ $20k, not modeled above).

**Payback check.** With LTV ≈ $122/paying user and ~2% paid, blended LTV per MAU ≈ $2.44. Paid UA only makes sense when **CPI** keeps blended CAC below that per-paid-user LTV with margin — i.e. prove organic payback first, then scale paid against the winning creatives. Target **LTV\:CAC ≥ 3:1** before meaningful paid spend.

**Takeaways:** (1) the free tier must build habit fast or conversion collapses — activation is the lever. (2) Annual + lifetime front-load cash, critical for a lean solo founder. (3) At 10k MAU the app roughly covers its stack + a modest marketing budget; at 100k it's a real business. (4) The headline-price decision moves ARPU ±25% — lock it before scaling spend.
