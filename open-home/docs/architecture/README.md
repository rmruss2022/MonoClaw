# openhome — Architecture (as-built)

> **Purpose.** A single, accurate source of truth for how openhome works *today* — the
> code as written, not the aspiration in the root `ARCHITECTURE.md`. This set documents
> every subsystem, visualizes the data flows, and drives the standardization work in
> [`STANDARDIZATION.md`](./STANDARDIZATION.md) so we can harden toward a production device.

**Last mapped:** 2026-11-30 · from a full read of `services/hub/src`, `services/voice-client`,
`services/cloud/src`, `apps/`, `packages/shared`, `integrations/`.

## Documents
| Doc | Covers |
|---|---|
| [`hub.md`](./hub.md) | The brain: the Node server, EventBus, device modules, persistence, the two agent brains |
| [`voice-and-agent.md`](./voice-and-agent.md) | Voice pipeline (device + hub), the agent loop, context injection, memory, buffers, timing |
| [`devices.md`](./devices.md) | Real device control (lights/climate/audio) vs. the planned gateway/MQTT/shared-schema |
| [`cloud-and-apps.md`](./cloud-and-apps.md) | Cloud control-plane (accounts + routing) and the app ↔ hub transport |
| [`STANDARDIZATION.md`](./STANDARDIZATION.md) | **The audit** — findings + proposed standard patterns + a prioritized plan |

## System context (as-built)

```mermaid
flowchart TB
    subgraph home["🏠 The home (LAN) — source of truth"]
      vc["voice-client (Pi, Python)<br/>openwakeword · webrtcvad · arecord<br/>STT + TTS"]
      subgraph hub["services/hub (Node http/https server) — the brain"]
        bus["EventBus<br/>(in-memory, 200-event ring)"]
        va["voiceagent.ts<br/>Claude via ccut gateway"]
        ai["ai.ts<br/>Anthropic API / Gemini STT"]
        mods["device modules<br/>localLights · localClimate · home<br/>spotify · localAudio · snapcast · ring"]
        store["durableStore (JSON, fsync+bak)<br/>.data/*.json"]
      end
      app["apps/app (web control UI)<br/>dashboard · radial /control · chat"]
      dev["real devices<br/>ESPHome / Matter lights · thermostats<br/>speakers (Snapcast/X10) · Ring"]
    end
    cloud["services/cloud (control-plane)<br/>accounts · hub directory · home-scoped tokens"]
    llm["Claude (ccut gateway)<br/>+ Gemini STT · Firecrawl/weather search"]

    vc -- "POST /agent (text), 12s" --> hub
    app -- "HTTPS REST + SSE (/events poll)" --> hub
    va --> llm
    ai --> llm
    mods --> dev
    hub -. "optional: login + home lookup" .-> cloud
    app -. "sign in → get hub endpoint + homeToken" .-> cloud
    hub --> store
    va & ai -. "publish agent.* / device.*" .-> bus
```

## The one-paragraph truth
openhome is a **local-first Node monolith** (`services/hub`) that serves the web app, holds an
**in-memory EventBus** (a 200-item ring, standing in for the not-yet-built MQTT bus), and controls
devices **directly** through per-domain modules (lights, climate, audio, music, ring) — there is **no
device-gateway and no `packages/shared` contract in code yet** (both are README-only). Natural-language
requests arrive as **text** (from the Pi `voice-client` or the app) and are handled by one of **two
separate agent brains** — `voiceagent.ts` (Claude through the *ccut* gateway) and `ai.ts` (Anthropic
API, or Gemini for audio STT) — each with its **own prompt, action schema, and provider**. State is
persisted as small **crash-safe JSON files** (`durableStore`). The **cloud** is a thin control-plane
(accounts + "which hub, what token") the app uses once to find the hub, then talks to the hub directly.

## Design vs. reality (reconciliation)
| Root `ARCHITECTURE.md` says | Code today |
|---|---|
| Fastify REST + WebSocket | Plain Node `http`/`https` `createServer`, JSON handlers; **SSE** only for the TV proxy; app polls `/events` |
| MQTT event bus (device-gateway publishes) | **In-memory `EventBus`** (`bus.ts`), 200-event ring; no MQTT, no gateway process |
| `packages/shared` normalized Device/Event/Zod contract | **README only** — no shared types; each module defines its own shapes |
| Agent = local LLM (Ollama), cloud opt-in | **Cloud LLM is the default**: Claude via *ccut* (`voiceagent.ts`) / Anthropic/Gemini (`ai.ts`). No Ollama path in code |
| `services/device-gateway` adapters (Matter/Zigbee/Z-Wave/ONVIF) | **README only**; real control is ESPHome/Matter HTTP + CLIs (`soloist`, `sc-ctl`, `wpctl`) inside the hub |
| One agent loop | **Three NLU paths**: `voiceagent.ts`, `ai.ts`, and the keyword fallback in `home.ts` |

> These gaps are not bugs — they're the honest state of an evolving prototype. The point of this set
> is to name them so the standardization plan can close the ones that matter for shipping.
