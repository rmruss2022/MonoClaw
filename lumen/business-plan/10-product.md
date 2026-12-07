# Realized — Product & Features Deep-Dive

![Realized — Product & Features Deep-Dive](/atlas/img/l/d_6c0ffd2c014772.webp)

*All forward-looking items are **assumptions**. Tech reality: single-file stdlib Python server + HTML/JS on Railway, installable PWA (service worker, offline-capable), RevenueCat subscriptions, soundscapes synthesized live in-browser, Leaflet + CARTO map.*

## The product loop (what everything serves)

Realized runs one loop: **practice → visible progress → identity reinforcement → return tomorrow.** Meditation raises your state; Light/leagues/map make the progress *visible and shareable*; the journal turns reflection into a concrete 5-year plan; notifications bring you back. "Feeling it is the point" — not information, a *felt state* you operate from. Every feature below is scored on two axes: **retention** (does it bring the user back?) and **monetization** (does it justify or trigger the subscription?).

---

## Feature-by-feature

### 1. Meditation + breath orb + live-synth soundscapes
**What:** Pick a duration (5/10/20/30 min) and a soundscape (rain / forest / ocean / deep space / silence), breathe with an on-screen orb, complete a guided or unguided sit. Soundscapes are **synthesized live in-browser** — no audio files, so **zero audio-licensing cost** and nothing to stream.
**Why it matters:** This is the core felt-win. The orb gives the breath a visual anchor; the daily "raise your state" visualization ends in a 60–90s felt win rather than a clinical measurement gate.
**Retention/monetization:** The felt win is the activation moment — the paywall and the push-permission prompt both hang off "right after the first good sit." Longer/premium journeys and advanced soundscapes are natural premium gates.

### 2. Light / XP + streaks + time-of-day multipliers
**What:** Each completed session drops a point of light and earns **Light** (XP), with multipliers for streaks and time-of-day. Builds levels and a visible streak.
**Why it matters:** Meditation's payoff is slow and internal — Light makes it *immediately visible*. The streak creates loss aversion (Headspace's streak-recovery mechanic), the time-of-day multiplier gently shapes a consistent daily ritual.
**Retention/monetization:** The single strongest retention lever after notifications. Streak-save notifications are the highest-priority push. Free to use (it drives habit, which drives eventual conversion).

### 3. Weekly leagues (Ember → Supernova) + leaderboards
**What:** A weekly league with a promotion/relegation zone and global leaderboards (today / week / all-time, by Light or minutes). Tiers: **Ember → Spark → Glow → Flare → Beacon → Nova → Supernova** — monochrome brightness tiers on-brand.
**Why it matters:** Gives a reason to come back *tomorrow* (the week isn't over) and a social-proof surface. Finch-style gamification, but austere/aspirational rather than cute.
**Retention/monetization:** Weekly reset = recurring return trigger. League-up is a celebration event — the ideal moment to fire the review prompt (drives ASO + social proof). Seasons layer narrative on top.

### 4. The living world map
**What:** Leaflet + CARTO dark tiles. Every sit lights a glowing pin; the map shows everyone who meditated today / all-time. Locations are fuzzed for privacy. On first run a synthetic global community (46 practitioners across 30 cities) seeds the map so it feels alive day one.
**Why it matters:** This is the signature mechanic and the **shareable artifact** — "meditation you can see." It dramatizes the deeper promise: get out of the house, meditate anywhere, your inner world and the real map both grow.
**Retention/monetization:** The map is the core of the growth loop (see Marketing: founder-meditating-around-the-world IG series; each new location = a new pin lit). Every screenshot is a free brand ad. Retention via collection-completion psychology ("light up more of the world").

### 5. The Self-Authoring 5-Year Plan journal (8 pillars, Past/Present/Future)
**What:** The journal is a *method*, not loose prompts — modeled on Jordan Peterson's Self Authoring suite (Past → Present → Future). Eight pillars: **Family, Relationships, Career, Finances, Health, Hobbies, Inner Growth, Purpose.** Each pillar is an arc of reflective chapters ending in a **Future capstone** with five fields: **Vision / Drift / Goal / Why / Step**. Sealing a capstone drafts that pillar's slice of the plan *in the user's own words* (AI tidies, never invents; hand-edits are protected). Eight sealed capstones = a complete, personal 5-Year Plan. Three journal modes: **Deep** (pillar work via a skill-tree carousel), **Daily** (today's letter), **Season** (name and walk the chapter of life you're in). Validated and live.
**Why it matters:** **The plan IS the product** — a tangible thing the app builds *with* you that measurably improves life. It makes the "self-authoring" onboarding claim literally true.
**Retention/monetization:** The deepest retention moat (sunk-cost: your plan lives here) and the clearest premium gate — Season and all Deep pillars beyond the free pillar are premium. Also the best **creator story**: "Realized built me a real 5-year plan, in my own words."

### 6. Guided narration (one voice: "Lumen," the oracle)
**What:** A single consistent narrator across all guided content — deity journeys and secular breathwork alike. Second person, present tense, spare and warm; teaches and invokes traditions (never impersonates deities). Open/close/resume signatures wrap every lesson identically. (The Journal's co-writer, "the Keeper," is a separate facet — never blur them.)
**Why it matters:** Consistency makes the app feel like *one teacher*, not a content library — a relationship, not a catalog.
**Retention/monetization:** Journeys (Stoics, Deities & Devotion, Foundations) are the premium content library; the narration quality is the perceived value that justifies the subscription.

### 7. Intelligent notification service (the #1 retention lever)
**What:** Two paths (event + time) funnel through one arbiter (daily cap ≤1 automatic + small celebration allowance, ≤7/wk; quiet hours 21:00–08:00 local; per-category dedupe; granular opt-out). Categories by priority: streak_save (100) > progress/celebration (90) > weekly_recap (80) > daily_reminder, send-time-optimized (60) > winback (40). Engagement tiers (new/habitual/at_risk/dormant/churned) drive content and frequency. Permission prompt times *after* the first good session. Expo push; SMS built (A2P-gated); email/in-app future. A holdout cohort measures true incremental lift.
**Why it matters:** Every notification must do one of three jobs — help them sit today, celebrate/reflect, or gently reconnect — or it doesn't send. Never guilt; always the oracle voice.
**Retention/monetization:** Directly the top retention lever. Daily reminder at the user's modal session hour is the habit hook; win-back recovers churned users.

### 8. Profile / achievements / collection
**What:** Level, streak, stats, achievements, home location; a collection grid (items, altar, companions, shop, artifacts). Account settings including in-app delete and premium.
**Why it matters:** Identity surface — "here's who I'm becoming, made visible." Achievements convert felt reps into collectible status.
**Retention/monetization:** Collection completion drives return; the shop/artifacts are optional monetization surfaces beyond the core subscription.

### 9. Community feed
**What:** Read a letter from a real member, then sit alongside a worldwide practice; opt-in community feed of reflections; share composer.
**Why it matters:** Belonging without social pressure — "sit alongside," communal not performative. Reframes sharing as communal, not spammy.
**Retention/monetization:** Social proof + the referral surface (share-cards, "invite to sit alongside").

---

## Roadmap

**Near-term (0–3 months).** Close the App Store launch: upload Apple-side RevenueCat keys + verify, confirm in-app delete / privacy policy / location string, ship the Capacitor build. Open the paywall after the first felt win. Launch the first Leagues season. Turn on the daily state-card push + in-app share-card. Register A2P 10DLC → flip SMS live.

**Mid-term (3–9 months).** Harden the share loop (daily state card + map share-cards as first-class, Co-Star-style). Onboarding iterations to lift D1/D7. Journeys expansion (more traditions, more lessons). First B2B2C pilots (a coach/studio). Email digests as a second notification channel. Begin small paid UA only after payback is proven.

**Long-term (9+ months).** Notification v2/v3 (multi-armed bandit on copy/time → predictive churn model → fully AI-personalized copy grounded in the user's journal/journey history). AI-personalized journeys. Deeper 5-year-plan features (progress check-ins against the sealed goals; a yearly re-authoring ritual). Consider B2B (corporate wellness) as a Phase-3 revenue engine once consumer retention is proven — not before.
