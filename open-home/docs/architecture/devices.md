# Devices & Integrations

## Reality: control is in the hub, not a gateway
The root `ARCHITECTURE.md` describes a `device-gateway` process bridging Matter/Zigbee/Z-Wave/ONVIF
to an MQTT bus, normalized by a `packages/shared` contract. **In code today, none of that exists** —
`services/device-gateway/` and `packages/shared/` are **README-only**. Devices are controlled
**directly from hub modules**.

```mermaid
flowchart LR
    agent["agent (voiceagent.ts / ai.ts)"] --> mods
    app["app (REST)"] --> mods
    subgraph mods["hub device modules"]
      lights["localLights / lights<br/>control(id, patch)"]
      climate["localClimate / climate"]
      audio["localAudio / snapcast / speakerService"]
      music["spotify (Web API + soloist CLI)"]
      ring["ring.ts"]
      home["home.ts (mock model + scenes)"]
    end
    lights -->|HTTP| esphome["ESPHome / Matter lights"]
    climate -->|HTTP| thermo["ESPHome / Matter climate"]
    audio -->|wpctl / Snapcast| spk["speakers (multi-room)"]
    music -->|soloist / sc-ctl CLIs| players["Spotify / SoundCloud"]
    ring -->|Ring API| doorbell["Ring doorbell"]
    home -->|in-memory| mock["mock devices (locks, plugs, cameras, shades…)"]
```

## What is IMPLEMENTED vs PLANNED
| Capability | Status | Where |
|---|---|---|
| Lights (ESPHome / Matter) | ✅ Implemented | `localLights.ts`, `lights.ts` (`lights.control(id, patch)`) |
| Climate / thermostat | ✅ Implemented (real rows + mock fallback) | `localClimate.ts`, `climate.ts` |
| Speakers / multi-room | ✅ Implemented | `localAudio.ts`, `snapcast.ts` (Snapcast), `wpctl` volume |
| Music (Spotify + SoundCloud) | ✅ Implemented | `spotify.ts` (Web API) + `soloist`/`sc-ctl` CLIs |
| Ring doorbell | ✅ Implemented | `ring.ts` (events + canned agent commands) |
| Locks, plugs, cameras, shades, garage, vacuum | ⚠️ **Mock model** | `home.ts` in-memory device model (UI works; no real adapters) |
| device-gateway (Matter/Zigbee/Z-Wave/ONVIF adapters) | ❌ Planned (README only) | `services/device-gateway/` |
| `packages/shared` normalized Device/Event/Capability + Zod | ❌ Planned (README only) | `packages/shared/` |
| MQTT bus | ❌ Not present | replaced by in-memory `EventBus` |
| storage (recordings, retention, ring-buffer eviction, metadata DB) | ❌ README only | `services/storage/` |

## The missing contract (why this matters)
Because there is no `packages/shared`, **every module invents its own device shape**, and the two agents
use **two different action schemas** for the same devices:
- `voiceagent.ts`: `{type:"lights", room, on}`, `{type:"thermostat", target}`, `{type:"lock", locked}`…
- `ai.ts`: `{device, patch:{...}}`, `{type, patch}`, `{allOff}`, `{allOn}`, `{scene}`…
- `home.ts`: its own `setDevice(id, patch)` / `setByType(type, patch)` with per-type patch keys.

Standardizing on one `Device` / `Capability` / `DeviceCommand` contract in `packages/shared` (even before
MQTT) is the highest-leverage structural fix — it collapses the two action schemas into one and makes real
adapters pluggable later. See [`STANDARDIZATION.md`](./STANDARDIZATION.md).

## Hardware context
`hardware/` documents the box, the **Pod mesh** concept (mic-in-outlet, Thread border router, on-device wake
word), and build/loadout guides. The Pod is a Phase 2–3 concept; today's target is the single box + a Pi
`voice-client`.
