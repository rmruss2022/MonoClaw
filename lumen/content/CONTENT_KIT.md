# Realized — Instagram Content Engine

The repeatable system for pumping out on-brand @realized content. Pairs with `BRAND_GUIDELINES.md`.
Visual formula (never break it): **one B&W celestial/architectural image · one Fraunces line · one mono tag · silence around it.**

## The pipeline (repeatable)
1. `python3 gen_heroes.py [names...]` → generates B&W hero images via gpt-image-2 into `raw/`.
2. `python3 compose.py` → lays Fraunces headline + mono eyebrow + arch wordmark + scrim → finished 1080×1350 posts in `posts/`.
3. Post (manual for now — see "Distribution"). Caption from this file.

Edit the `PROMPTS` dict in `gen_heroes.py` and the `POSTS` list in `compose.py` to make new batches. Fonts in `fonts/` (Fraunces + IBM Plex Mono, OFL).

## 4 content pillars (rotate)
1. **The Doctrine** — oracle one-liners on B&W imagery. The manifesto voice. (Format = the hero posts.)
2. **The Practice** — teach one small thing: a breath, a 30-sec "raise your state" visualization, a reframe. Carousel or single.
3. **The Traditions** — Journeys content: `STOICS · III` / `DEITIES · I` mono-meta over a serif line + one teaching.
4. **Proof / Product** — one real app screen (Grove, Season journal, a Journey) with a mono label. The "this is real" beat.

## Weekly cadence (5 posts + daily stories)
- **Mon** Doctrine · **Tue** Practice · **Wed** Tradition · **Thu** Proof/Product · **Fri** Doctrine
- **Stories daily:** re-share the day's post, a one-word Fraunces card, a poll ("Which are you becoming?"), a screen peek.
- Save every post into a highlight: *Doctrine · Practice · Traditions · Realized*.

## Voice (oracle that empowers — never shrinks the user)
Second person, present tense, short declaratives. Agency, becoming, ownership. Never "you are small / insignificant."

---

## Launch batch — captions (posts/01–04)

### 01 · Manifesto — `01-manifesto.png`
> **Become who you're meant to be.**
>
> You were not made to stay as you are.
> The self you're reaching for isn't ahead of you — it's a state you can step into. See it. Feel it. Operate from there.
> That is the whole practice. Everything else is repetition.
>
> Realized is open. Begin.
>
> `#meditation #mindfulness #consciousness #selfmastery #stoicism #innerwork #spiritualgrowth #higherself #dailypractice #becoming #realizedapp`

### 02 · Today you are — `02-today-you-are.png`
> **Becoming the person who already has it.**
>
> Don't chase the life. Rise to the state the life lives in — then act from there.
> The gap closes from the inside.
>
> `#manifestation #mindset #meditation #selfrealization #innerwork #presence #higherself #mindfulliving #realizedapp`

### 03 · Feel it — `03-feel-it.png`
> **Feeling it is the point.**
>
> Not more information. Not another insight.
> You raise your state, and you operate from it. Repetition does the rest.
> Sit with it tonight.
>
> `#meditation #mindfulness #embodiment #nervoussystem #stillness #selfmastery #spiritualpractice #realizedapp`

### 04 · Threshold — `04-threshold.png`
> **The gateway is already open.**
>
> Nothing to earn. Nothing to wait for. One breath and you're through.
> See it. Feel it. Become it.
>
> `#meditation #mindfulness #threshold #beginnersmind #dailymeditation #consciousness #stoicism #higherself #realizedapp`

## Distribution
- **Now:** manual — download the `posts/*.png`, post with the caption above. (No IG API is wired to this box yet.)
- **Automated (optional, I can set up):** Meta Graph API needs an **IG Business/Creator** account linked to a **Facebook Page** + a long-lived access token → then posting can be scheduled from here. Alt: Buffer/Later for scheduled manual posting.

---

## Batch 2 — rebrand drop (2026-12-02)

**06 · not-behind** (Doctrine) — summit
> You are not behind — you're becoming. The timeline in your head isn't real; the state you practice is. Rise to it today.
> #higherself #becoming #selfmastery #mindfulness #stoicism #consciousness #realizedapp

**07 · attention** (Practice)
> Your attention is yours to aim. Point it at who you're becoming — not at what you fear. That's the whole practice.
> #mindfulness #attention #meditation #manifestation #innerwork #dailypractice #realizedapp

**08 · stillness** (Foundations)
> Stillness isn't empty. It's where you're built. Sit with it tonight and let your highest self take shape.
> #stillness #meditation #stoicism #mindfulness #selfconcept #innerwork #realizedapp

**09 · rise** (Doctrine) — the thesis
> You don't chase the life you want. You rise to the state it already lives in — and operate from there.
> #manifestation #higherself #becoming #consciousness #selfmastery #meditation #realizedapp

**10 · choose** (Practice)
> The self you seek is the self you choose. Close your eyes, see them clearly, feel it as already true.
> #visualization #higherself #identity #mindfulness #manifestation #dailypractice #realizedapp

**11 · cta2** (Ask) — App Store badge
> Become who you're meant to be. A daily practice to see your highest self, feel it as true, and live from there. Your practice begins tonight — link in bio.
> #meditation #mindfulness #higherself #selfmastery #manifestation #stoicism #becoming #realizedapp
