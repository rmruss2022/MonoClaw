# The Hub — `services/hub`

The hub is the brain and, today, the whole backend: it serves the app, runs the agent(s),
controls devices, and persists state. It is a single Node process (`src/index.ts`, ~1100 lines)
using the built-in `http`/`https` server — **not** Fastify.

## Component map

```mermaid
flowchart TB
    subgraph server["index.ts — Node http/https createServer (one handler)"]
      routes["Route table (string match on url+method)"]
    end

    subgraph agents["Agent brains (TWO, parallel)"]
      va["voiceagent.ts<br/>ccut→Claude · {say,actions,web_search}"]
      ai["ai.ts<br/>Anthropic API or Gemini(STT)<br/>{reply,actions} (diff schema)"]
      kw["home.ts keyword NLU (fallback)"]
    end

    subgraph devmods["Device / domain modules"]
      ll["localLights · lights"]
      lc["localClimate · climate"]
      la["localAudio · snapcast · speakerService"]
      sp["spotify (Web API + soloist CLI)"]
      rg["ring.ts"]
      hm["home.ts (mock device model + scenes)"]
      ck["recipes · cooking · briefings · curator"]
    end

    bus["bus.ts — EventBus (in-memory, 200 ring)"]
    agentStub["agent.ts — Agent (STUB, observes bus only)"]
    store["durableStore.ts (fsync + .bak JSON)"]
    auth["auth.ts (hub login / tokens)"]
    cloudcfg["pwRouter / CLOUD_URL link"]

    routes -->|"/agent (text)"| va
    routes -->|"/agent/audio"| ai
    va -. fallback .-> kw
    routes --> devmods
    va --> devmods
    ai --> devmods
    devmods --> store
    routes --> bus
    va & ai --> bus
    bus --> agentStub
    routes --> auth
    routes -. optional .-> cloudcfg
```

## Module inventory (what each file does)
| File | Responsibility |
|---|---|
| `index.ts` | HTTP(S) server + the full route table; wires EventBus, agents, modules, cloud link, static assets, TV SSE proxy |
| `bus.ts` | `EventBus`: `publish()` / `subscribe()` / `recent()`. In-memory, **200-event ring buffer**. The "messaging backbone." |
| `agent.ts` | `Agent` class — **stub**. Subscribes to the bus and logs; `ask()` returns "not implemented". Legacy placeholder. |
| `voiceagent.ts` | **Primary agent.** `runAgent(text) → {reply, actions, understood}`. Claude via ccut. Tools: scene/lights/lock/thermostat/music/cooking/briefings. |
| `ai.ts` | **Second agent.** `aiText()` / `aiAudio()`. Anthropic API *or* Gemini (Gemini also does audio STT). Different action schema (`device/patch`, `allOff/allOn`). |
| `home.ts` | The **mock device model** + scenes + a keyword NLU. Source of truth for non-light mock devices; kept in sync with real control. |
| `localLights.ts` / `lights.ts` | Real light control (ESPHome/Matter) + onboarding; `lights.control(id, patch)`. |
| `localClimate.ts` / `climate.ts` | Real thermostat/climate control + onboarding. |
| `localAudio.ts` / `snapcast.ts` / `speakerService.ts` | Speaker discovery, multi-room (Snapcast), volume (`wpctl`). |
| `spotify.ts` | Spotify Web API + local transport via `soloist` CLI; playlists/artists/liked. |
| `ring.ts` | Ring doorbell integration; posts `control.ring` events, can run canned commands through the agent. |
| `recipes.ts` / `cooking.ts` | Recipe search + **stateful** step-by-step cooking sessions & timers. |
| `briefings.ts` / `curator.ts` | Composed daily briefings; content curation. |
| `profile.ts` | **User long-term memory** (durable). `contextLine()` → injected into agent prompts. |
| `durableStore.ts` | Power-loss-safe JSON persistence (fsync temp + dir, `.bak` mirror, NUL-corruption recovery). |
| `auth.ts` | Hub-local auth / tokens. |
| `pwRouter.ts` | Password/cloud routing helper (`CLOUD_URL` login + home lookup). |
| `docs.ts` / `markdown.ts` | Serves the in-app docs. |
| `devEmulator.ts` / `calibration.ts` | Dev/test device emulation + calibration. |

## Request/route surface (selected)
All routes are plain `if (url === … && method === …)` branches in `index.ts`.
- `POST /agent` — text in → `voiceagent.runAgent()` → `{reply, actions}`; publishes `agent.*`.
- `POST /agent/audio` — base64 audio → `ai.aiAudio()` (Gemini STT → brain); publishes `agent.*`.
- `POST /control` — radial-gesture action (scene/device); publishes `control.*`.
- Device/scene/climate/cooking/profile/spotify/audio routes — direct module calls; each publishes a typed event.
- `GET /events` — returns `bus.recent()` (the app **polls** this).
- `/tv/api/*` — reverse-proxy to the TV content-router, including **SSE** (`text/event-stream`) passthrough.
- Static `/assets/*` + the app bundle are served by the hub.

## Persistence / state
- **Config & memory:** small JSON files in `services/hub/.data/` via `durableStore` — e.g.
  `user-profile.json`, onboarded `local-lights.json`, climate, speakers.
- **Inconsistency:** `hub.ts` (home name/setup) rolls its **own** `writeFileSync` instead of using
  `durableStore` — so the crash-safety guarantee is not uniform. (See STANDARDIZATION §Persistence.)
- **Working state:** `home.ts` holds the in-memory mock device model; real device state lives on the
  devices themselves (ESPHome/Matter) and is read on demand.

## The two-brains problem (summary)
`/agent` and `/agent/audio` route to **different** agents with **different** providers, prompts, and
action schemas. `home.ts` has a third (keyword) NLU. This is the single biggest standardization target —
see [`voice-and-agent.md`](./voice-and-agent.md) and [`STANDARDIZATION.md`](./STANDARDIZATION.md).
