# Daily Briefings

Custom spoken reports for any time of day — a morning rundown, an evening
wind‑down, a "work focus" report. Build as many as you like in the **You** tab
(`/profile` → Briefings), trigger them by voice, and openhome composes a warm,
personalized script.

## Triggering

- **By voice:** say one of a briefing's trigger phrases — "good morning",
  "evening briefing", "give me my focus briefing", "brief me".
- **From the app:** open a briefing and tap **Preview** to hear/read it.

Briefings are personalized from your [profile](/docs/profile) — your name,
city (for live weather), interests, and units.

## Sections

A briefing is an ordered set of sections. Mix and match:

| Section | What it adds |
|---|---|
| **greeting** | A warm hello using your name. |
| **weather** | Live conditions for your city (today, or "tomorrow" for evening). |
| **headlines** | A couple of things worth knowing, kept brief. |
| **calendar** | What's on your schedule (says it's clear if nothing's connected). |
| **agenda** | An encouraging line / small focus to set up the day. |
| **reminders** | Pulled from your profile notes. |
| **quote** | A short line to close on. |
| **custom** | Your own prompt — "remind me of my top 3 priorities and a fitness tip". |

## Defaults

Two briefings ship enabled:

- **Morning** — greeting · weather · calendar · headlines · agenda.
- **Evening** — greeting · tomorrow's calendar · tomorrow's weather · reminders · quote.

Edit, disable, or delete them, and add your own.

## How composition works

The hub gathers **live weather** from `wttr.in` (no key needed) for your city,
adds your profile context, and asks Claude to write one flowing spoken script
(~4–7 sentences). With no Anthropic key it falls back to a clean templated
briefing. Nothing about you is sent anywhere except the model call you configured.

## API

```
GET  /briefings                     → list
POST /briefings/save   {briefing}    → create or update (upsert by id)
POST /briefings/delete {id}
POST /briefings/run    {id | timeOfDay}  → { name, text, usedLive }
```

## Voice action

```
{"type":"briefing","which":"<name | morning|afternoon|evening|night>"}
```

## For developers

- `services/hub/src/briefings.ts` — definitions, durable store, and the composer
  (live weather + profile + Claude).
- `services/hub/src/voiceagent.ts` — the `briefing` voice intent.
- `apps/app/profile.html` — the briefings manager UI.

---

**Next:** [Your Profile](/docs/profile) · [Scenes & Routines](/docs/scenes)
