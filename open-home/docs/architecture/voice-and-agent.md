# Voice Pipeline, the Agent, Injection & Memory

This is the core of the product and the densest area of the standardization work: how speech
becomes action, how context is **injected**, how audio is **buffered**, and what the system
**remembers**.

## End-to-end voice sequence (as-built)

```mermaid
sequenceDiagram
    participant U as User
    participant VC as voice-client (Pi, Python)
    participant STT as STT endpoint
    participant HUB as hub /agent
    participant VA as voiceagent.ts
    participant CC as ccut → Claude (haiku)
    participant DEV as devices/modules
    participant TTS as TTS

    U->>VC: "Hey Jarvis…" (ambient audio)
    Note over VC: arecord @16kHz mono S16_LE<br/>openwakeword scans frames
    VC->>VC: wake word hit → duck music
    loop until endpoint
      VC->>VC: read 20ms frame (VAD_FRAME=320)<br/>webrtcvad(3) + RMS energy floor
    end
    Note over VC: silence → stop; collected frames = utterance WAV
    VC->>STT: POST wav bytes
    STT-->>VC: transcript text
    VC->>HUB: POST /agent {text} (timeout 12s, 1 retry)
    HUB->>VA: runAgent(text)
    Note over VA: turn budget 10.5s<br/>(AsyncLocalStorage + AbortSignal)
    VA->>VA: assemble prompt = SYSTEM + profile.contextLine()<br/>+ home.summary() + (pre-searched web if "live" query)
    VA->>CC: POST /v1/claude {prompt, model:haiku}
    CC-->>VA: {say, actions, web_search?}
    opt web_search requested & say empty
      VA->>VA: webSearch() (weather/Firecrawl/DDG)
      VA->>CC: 2nd round-trip with results
    end
    VA->>DEV: execActions() — lights.control / soloist / home.setDevice …
    DEV-->>VA: per-action results (NOWPLAYING:: / SPEAK:: / "I couldn't…")
    VA-->>HUB: {reply, actions, understood}
    HUB-->>VC: {reply}
    VC->>TTS: speak(reply)
    TTS-->>U: spoken response → unduck music
```

## Audio capture & buffers (device side — `voice_client.py`)
- **Capture:** `arecord -D <mic> -f S16_LE -r 16000` mono, piped; works with any USB array mic via ALSA `plug`.
- **Wake word:** `openwakeword` (local model) scans the stream continuously — nothing leaves the box until a wake hit.
- **Endpointing:** `webrtcvad.Vad(3)` (most aggressive) on **20 ms frames** (`VAD_FRAME = 320` samples @16 kHz),
  gated by an **RMS energy floor** (`VOICE_RMS_FLOOR`) so ducked music/ambient that fools VAD alone isn't recorded.
- **Buffering:** frames are accumulated into an utterance buffer until silence endpoints the turn; music is **ducked**
  during capture and restored after. (`read_samples()` reads fixed frames; a stalled pipe is the key reliability risk — see audit.)
- **Transport:** `transcribe()` POSTs the WAV to the STT endpoint; `agent_call()` POSTs the transcript to `{HUB}/agent`
  (`requests` session, **12 s** timeout, one retry); `speak()` plays TTS.

## The agent loop (hub side — `voiceagent.ts`)
- **Brain:** Claude via the **ccut gateway** (`CCUT_CLAUDE_URL` + bearer `CCUT_CLAUDE_TOKEN`), model `haiku`. No cloud API key needed.
- **Turn budget:** a hard **10.5 s** deadline carried in `AsyncLocalStorage` + an `AbortSignal`; `remainingMs()` is checked
  before every LLM call, tool exec, and child-process spawn, so nothing runs past the deadline (fixes the old 30 s/45 s mismatch).
- **Contract:** the model must return JSON `{say, actions[], web_search?}`; `llmJson()` parses with one strict retry.
- **Tools / actions:** scene, lights, lock, thermostat, music (Spotify/SoundCloud via `soloist`/`sc-ctl`/`wpctl`),
  cooking (stateful), briefings, recipes. Executed by `execActions()`; results tagged `NOWPLAYING::` / `SPEAK::` to shape the spoken reply.
- **Live info:** obvious "live" queries (weather/news/scores/prices) are **pre-searched** once (`webSearch()`: open-meteo, Firecrawl, DuckDuckGo) and injected so it's a single round-trip.

## Context injection — how the agent "knows things"
Each turn builds one prompt string by concatenation (`runAgentWithinBudget`):
```
SYSTEM
+ "About the user: " + profile.contextLine()     // long-term memory
+ "Home state: "     + JSON(home.summary())       // working memory (current devices)
+ (web results, if the query needs live info)     // transient injection
+ 'User said: "' + text + '"'
```
There is **no structured context object** and **no injection of prior turns** — see Memory below.

## Memory model (important)
| Layer | Where | Lifetime | Injected how |
|---|---|---|---|
| **Long-term user memory** | `profile.ts` → `user-profile.json` (durable) | Persistent | `profile.contextLine()` one-liner into the prompt |
| **Working/home state** | `home.ts` `summary()` + live device reads | Process / live | `home.summary()` JSON into the prompt |
| **Cooking session** | `cooking.ts` | Until finished/abandoned | Separate stateful module, not in the LLM context |
| **Event history** | `bus.ts` 200-event ring | ~last 200 events | **Not** injected into the agent; only exposed via `/events` |
| **Conversation / turn memory** | ❌ none | — | Each `runAgent(text)` is **stateless** — no prior user/assistant turns are remembered |

**Consequence:** openhome cannot do multi-turn reference ("make it warmer" → "a bit more") because the
agent never sees the previous turn. This is the top *capability* gap for an assistant that competes with Echo/Nest.

## Second brain — `ai.ts` (used by `/agent/audio`)
A parallel implementation: Anthropic API (`claude-haiku-4-5`) or **Gemini** (which also does the audio STT via
`generateContent` + an ffmpeg→16k WAV normalize step), with a **different** system prompt and a **different** action
schema (`{device, patch}`, `{type, patch}`, `{allOff}`, `{allOn}`, `{scene}`). It controls the same devices but through
its own `execute()`. Keeping two schemas in sync by hand is the core risk this doc flags.

## Known reliability gaps (from `RELIABILITY_AUDIT.md`, still relevant)
- A mic read error can kill the whole client (no supervisor/backoff around `read_samples()`).
- STT network errors can be read as "user said nothing" (silent turn end) — needs tri-state `{ok|error}`.
- Music pause/resume asymmetry (pauses Spotify+SC, resumes only Spotify).
- Optimistic hub result checks (treating non-2xx as success in some helpers).

See [`STANDARDIZATION.md`](./STANDARDIZATION.md) for the proposed standard turn/agent/memory interfaces.
