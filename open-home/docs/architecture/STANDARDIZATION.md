# Standardization & Production-Readiness Audit

> Goal: turn the working prototype into a system we can harden into a shippable device that
> competes with Echo/Nest. This audit names the **inconsistencies**, proposes **one standard
> pattern** for each cross-cutting concern (messaging, buffers, injections, voice, memory), and
> gives a **prioritized plan**. Grounded in the as-built docs in this folder.

## Scorecard
| Concern | Today | Target standard | Severity |
|---|---|---|---|
| **Agent / NLU** | 3 implementations (`voiceagent.ts` ccut, `ai.ts` Anthropic/Gemini, `home.ts` keywords), 3 action schemas | **One agent interface**, one action schema, pluggable provider | 🔴 P0 |
| **Device contract** | None in code; each module + agent invents shapes | `packages/shared` `Device`/`Capability`/`Command` (Zod) | 🔴 P0 |
| **Memory** | Long-term (profile) + working (home state); **no conversation memory** | Structured `TurnContext` + short conversation buffer | 🔴 P0 |
| **Messaging** | In-memory `EventBus` (200 ring); app **polls** `/events` | One typed event schema + push (WS/SSE); bus interface stable for MQTT later | 🟠 P1 |
| **Buffers** | Ad-hoc: event ring (200), audio frames, no backpressure/standard | Named, documented buffer policies per stream | 🟠 P1 |
| **Injections** | String concatenation per turn | A `ContextBuilder` producing a typed, size-budgeted context | 🟠 P1 |
| **Persistence** | `durableStore` (good) **but** `hub.ts` bypasses it | Everything through `durableStore` | 🟠 P1 |
| **Voice reliability** | Mic crash kills client; STT error = "silence"; timeout gaps | Supervised capture, tri-state STT, unified budget | 🔴 P0 |
| **Transport/API types** | Hand-built URLs/JSON in app + mobile | One generated client from a shared schema | 🟡 P2 |
| **Config** | Env sprawl (`CCUT_*`, `ANTHROPIC_*`, `GOOGLE_GENAI_*`, `FIRECRAWL_*`, `SOUNDCLOUD_*`…) | One typed, validated config module | 🟡 P2 |

---

## The five standards to adopt

### 1. Messaging — one event schema, one bus interface, push to clients
**Problem.** `EventBus` is in-memory with an untyped `{type, ts, payload}`; event *names* are stringly-typed
and scattered (`agent.*`, `device.*`, `scene.*`, `control.*`, `cooking.*`, `audio.*`, `ring.*`); the app learns
about them by **polling** `/events`.

**Standard.**
- Define events in `packages/shared` as a **discriminated union** (Zod): `DeviceEvent`, `AgentEvent`,
  `ControlEvent`, `CookingEvent`, … with typed payloads. Publishers import the type; no raw strings.
- Keep the `EventBus` interface (`publish/subscribe/recent`) exactly as-is so the **transport can later swap to
  MQTT** without touching callers (that was always the intent in `bus.ts`).
- Replace app polling with **one push channel** (SSE is already in the tree for TV; reuse it) streaming the bus.
- Keep the ring buffer but make its size/eviction a **named policy** (below).

### 2. Buffers — name them, bound them, document the policy
Today's buffers are implicit. Make each one explicit and owned:
| Buffer | Where | Policy to standardize |
|---|---|---|
| Event ring (200) | `bus.ts` | Fixed-N ring; document "last-200, newest-first"; make N config; add per-subscriber **backpressure** (drop-oldest, never block publish) |
| Audio capture frames | `voice_client.py` | 20 ms frames; **pre-roll ring** (keep ~300 ms before wake so first word isn't clipped); max-utterance cap |
| STT/agent in-flight | client | Single in-flight turn; new wake **cancels** the previous turn (barge-in) rather than queueing |
| Web-search results | `voiceagent.ts` | Injected once per turn, size-capped |

Principle: **every buffer has a documented max size and an eviction rule, and publishing never blocks.**

### 3. Injections — a typed `ContextBuilder`, not string concat
**Problem.** `voiceagent.ts` builds the prompt by concatenating `profile.contextLine()` + `home.summary()` +
web results + text. `ai.ts` builds a *different* prompt from `systemPrompt()`. No size budget; easy to drift.

**Standard.** One module that returns a structured, **size-budgeted** context both brains consume:
```ts
interface TurnContext {
  user: string;            // profile.contextLine()
  homeState: DeviceState;  // typed, from the shared contract
  recentTurns: Turn[];     // NEW: short conversation buffer (see Memory)
  liveInfo?: string;       // web results, capped
  now: { tsISO: string; tz: string };
}
// ContextBuilder.build(text): TurnContext  → rendered once, within a token budget
```
This is the seam where **memory**, **injections**, and the **agent** meet — build it once, share it.

### 4. Voice interactions — one turn lifecycle, supervised, barge-in-first
Adopt a single documented **turn state machine** shared by device + hub:
`idle → wake → capture(VAD) → stt → agent(budget) → speak → idle`, with:
- **Supervised capture:** wrap `read_samples()` in a mic supervisor (reopen w/ backoff on EOF/timeout) so a USB
  hiccup never kills the assistant. *(RELIABILITY_AUDIT P0 #1)*
- **Tri-state STT:** `{ok,text} | {error}`; an STT/network error speaks a short failure, it is **not** silence. *(P0 #2)*
- **One budget end-to-end:** device `/agent` timeout (12 s) ≥ hub turn budget (10.5 s) ≥ sum of LLM+tool calls —
  already mostly aligned in `voiceagent.ts`; make the numbers one shared constant. *(P0 #3)*
- **Barge-in:** a new wake cancels the in-flight turn (AbortSignal already exists hub-side; wire it to the client).
- **Pre-roll buffer** so the first word after the wake word isn't clipped.

### 5. Memory — three explicit tiers + a conversation buffer
Make the memory model intentional and typed:
| Tier | Store | Standard |
|---|---|---|
| **Identity / preferences** (long-term) | `profile.ts` (durable) | Keep; it's the right pattern. Expand schema as needed. |
| **Working home state** | shared `DeviceState` | Back it with the shared contract, not `home.ts` ad-hoc shapes. |
| **Conversation** (NEW) | small ring per session (e.g. last 6 turns), TTL'd | **Inject into `TurnContext`** so "make it a bit warmer" works. This is the #1 capability gap vs. Echo/Nest. |
| **Episodic / events** | `bus.ts` ring | Optional: let the agent query recent events ("did the door open?"). |

Define **memory budgets** (max turns, max tokens per tier) so context never blows the model window — a real
production requirement the current string-concat approach ignores.

---

## Proposed component reorganization
Introduce a real shared core and collapse the duplicate brains:
```
packages/shared/            # NEW as code (currently README-only)
  device.ts                 # Device, Capability, DeviceState, DeviceCommand (Zod)
  events.ts                 # typed event union
  agent.ts                  # AgentAction (ONE schema), TurnContext, Turn
services/hub/src/
  agent/
    index.ts                # ONE agent entry: runTurn(TurnContext) → {reply, actions}
    provider.ts             # pluggable: ccut | anthropic | gemini | (future) local
    contextBuilder.ts       # builds TurnContext (profile + state + convo buffer + live)
    memory.ts               # conversation ring + budgets
  devices/                  # localLights, localClimate, localAudio, spotify, ring → implement shared Capability
  bus.ts                    # unchanged interface; typed events
```
`voiceagent.ts` + `ai.ts` + `home.ts` keyword NLU **merge** into `agent/` behind one `runTurn()`. STT stays a
provider detail (Gemini today). The web/`/agent` and audio/`/agent/audio` routes both call the same agent.

---

## Prioritized plan
**P0 — correctness & the duplication that will bite us**
1. Create `packages/shared` as **code** (Device/Capability/Command/Event/AgentAction + Zod). *Foundation for everything below.*
2. Unify the agents: one `runTurn(TurnContext)` with a pluggable provider; delete the second schema. Route `/agent` and `/agent/audio` through it.
3. Voice reliability P0s: supervised mic, tri-state STT, one shared timeout budget, barge-in cancel.
4. Add the **conversation buffer** to `TurnContext` (multi-turn).

**P1 — structure & consistency**
5. Typed events + make `EventBus` buffer policy explicit; move the app from polling to the SSE push channel.
6. Route **all** persistence through `durableStore` (fix `hub.ts`).
7. `ContextBuilder` with token budgets; name/bound every buffer (incl. audio pre-roll).

**P2 — polish & scale**
8. One generated API client for `apps/app` + `apps/mobile` from the shared schema.
9. One typed config module (collapse env sprawl; validate at boot).
10. Decide the MQTT/device-gateway cutover (the `EventBus` interface is already the seam) and whether mock devices in `home.ts` get real adapters.

---

## What to measure (production bar)
- **Wake→spoken-reply latency** p50/p95 (target the Echo "feels instant" band).
- **Turn success rate** (understood + action succeeded) and **false-wake rate**.
- **Recovery:** mic/STT/hub failures must self-heal without a service restart.
- **Context size** per turn stays under budget; conversation memory bounded.

> Next concrete step when you want it: scaffold `packages/shared` (the Zod contract) and the `agent/` folder with
> a single `runTurn()` that both routes call — that one move removes the two-brain divergence and unlocks the rest.
