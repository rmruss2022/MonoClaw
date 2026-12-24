# Recipe & Cooking Agent — Requirements

A new Open Home capability: a kitchen companion you can talk to. Two halves —
**(A) a recipe toolkit** for discovery/planning, and **(B) a cooking mode** that
walks you through a recipe hands-free while you cook.

## A. Recipe toolkit (discovery & planning)

- **Query recipes** — free-text search over title, cuisine, tags, and ingredients
  ("something with chicken", "quick pasta", "thai").
- **Ask what to make** — open-ended suggestions.
- **Suggest by constraints:**
  - **# of people** → ingredient quantities scale to the requested servings.
  - **Dietary restrictions** → filter by tags (vegetarian, vegan, gluten-free,
    dairy-free, nut-free, pescatarian, keto…). Multiple at once.
  - Optional: max time, cuisine, meal type.
- **Details & summaries** for any recipe:
  - total time (prep + cook), difficulty, servings, calories (approx).
  - full ingredient list (scaled to servings).
  - step list with per-step timers where relevant.
  - one-line summary on request.

## B. Cooking mode (guided, stateful)

- **Select a recipe → start a cooking session** at a given serving count.
- **Step-by-step walkthrough:** next / previous / repeat / jump-to-step; always
  knows the current step and how many remain.
- **Give it updates** while cooking ("done with that", "next", "how much flour?").
- **Timers:** start named timers from a step (e.g. "simmer 10 min"), list active
  timers with remaining time, and get notified when one finishes.
- **See it through to completion:** advance through every step to the end.
- **Record outcomes:**
  - mark **started** when a session begins.
  - mark **finished** (completed) when the last step is done, or **abandoned**.
  - persist a **history** of attempts (recipe, start/finish, completed?, servings).
  - **stats** per recipe and overall: times started, times finished, completion rate.

## Non-functional / design requirements

- **Local-first & durable:** all cooking state persists through the hub's
  crash-safe `durableStore` (survives power loss, like lights/scenes).
- **One active session** at a time (one kitchen) — starting a new one closes the
  prior as abandoned unless already completed.
- **Voice-native:** every capability reachable by "Hey Jarvis" through the voice
  agent, returning short spoken-friendly replies.
- **App surface:** a `/cooking` page (nav tab) for a visual, tap-along mode with
  the current step, timers, and ingredient list.
- **Well organized:** recipe catalog + logic in `recipes.ts`; session/timer/history
  state machine in `cooking.ts`; HTTP API in `index.ts`; voice intents in
  `voiceagent.ts`. No new runtime dependencies (stdlib + existing patterns only).

## HTTP API (hub)

```
GET  /recipes                      → list (summaries)
GET  /recipes/suggest?people=&diet=&max=&q=   → filtered suggestions
GET  /recipes/:id?servings=        → full recipe, ingredients scaled
POST /cooking/start   {recipeId, servings}    → session
GET  /cooking                      → current session (+ timers w/ remaining)
POST /cooking/next | /cooking/prev | /cooking/goto {step}
POST /cooking/timer   {label, seconds}        → start a timer
POST /cooking/complete | /cooking/abandon
GET  /cooking/history              → attempts
GET  /cooking/stats?recipeId=      → started/finished/completion-rate
```

## Voice actions (agent JSON `actions[]`)

```
{"recipe_find": "<query>"}                      → search / suggest
{"recipe_suggest": {people?, diet?[], max?, q?}}→ constrained suggestions
{"recipe_info": "<id|title>"}                   → summary (time/ingredients/steps)
{"cook_start": {recipe:"<id|title>", servings?}}→ begin cooking mode
{"cook_next"} / {"cook_prev"} / {"cook_repeat"} → navigate steps
{"cook_timer": {label?, seconds}}               → start a timer
{"cook_status"}                                 → where am I / timers left
{"cook_finish"} / {"cook_abandon"}              → end the session
```
