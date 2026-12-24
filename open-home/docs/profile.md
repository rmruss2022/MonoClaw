# Your Profile (intake)

openhome works better when it knows a little about you. The **You** tab
(`/profile`) is a short intake form; what you enter stays on your hub and
personalizes briefings, scenes, suggestions, and the assistant's replies.

## What it collects

| Field | Used for |
|---|---|
| Name & pronouns | How the assistant greets and refers to you. |
| City | Live weather in your briefings and local context. |
| Units | °F or °C throughout. |
| Assistant name | What to call it (default "Jarvis"). |
| Wake / sleep time | Timing cues for scenes and briefings. |
| Household size | Default serving counts for the [cooking agent](/docs/cooking). |
| Interests | What to emphasize in briefings and suggestions. |
| Dietary | Shared with the cooking agent's recipe filters. |
| Briefing topics | Which sections you care about by default. |
| Notes | Anything else the home should remember. |

## Privacy

The profile is stored in the hub's crash‑safe durable store
(`services/hub/.data/user-profile.json`) and **never leaves your box**. It's used
only to build prompts locally. Clear it any time with the reset control or:

```bash
curl -X POST http://localhost:4700/profile/reset
```

## API

```
GET  /profile/data           → { profile, complete }
POST /profile/save   {patch}  → merge fields (omit a field to leave it)
POST /profile/reset           → clear the profile
```

## For developers

- `services/hub/src/profile.ts` — the store + `contextLine()` used by the agent
  and briefings to inject a one‑line "about the user" into LLM prompts.
- `apps/app/profile.html` — the intake form + briefings manager UI.

---

**Next:** [Daily Briefings](/docs/briefings) · [Cooking Agent](/docs/cooking)
