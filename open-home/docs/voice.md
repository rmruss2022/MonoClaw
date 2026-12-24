# Voice Guide

Wake openhome with **"Hey Jarvis."** It hears you, runs the command on your own
box, and goes quiet. No recordings are shipped to anyone.

## How it works

1. The on‑device wake word (openWakeWord, `hey_jarvis`) listens locally.
2. On wake, your speech is transcribed (Gemini STT if a Google key is set).
3. Claude turns it into **structured actions**; the hub executes them.
4. ElevenLabs speaks the reply (if configured).

Common commands are **deterministic and instant** — lights, music transport, and
scenes fire the moment you ask, without a cloud round‑trip.

## Lights

- "Turn **on/off** the living room lights."
- "Set the bedroom to **40 percent**."
- "Make the living room **orange**." / "…warm white."
- "Turn **everything off**." (lights, plugs, speakers, cameras — locks stay as‑is)

## Music

- "**Play** some jazz." / "Play **Palm Monkey**." / "Play my **liked songs**."
- "**Pause** / resume / **next** / go back."
- "**Shuffle**." / "Repeat this track."
- "**Turn it up** / down / set volume to 30."
- "**What's playing?**" · "**Like** this song."

(Spotify by default; say "on SoundCloud" for SoundCloud.)

## Scenes

- "**Good morning**." — warm light + your morning playlist + the day's briefing.
- "**Good afternoon**." / "**Good evening**." / "**Good night**."

Scenes are configurable per time of day — see **[Scenes & Routines](/docs/scenes)**.

## Climate

- "Set the thermostat to **70**." · "Make it warmer / cooler."

## Cooking

- "What can I **make for 4 people** that's **vegan**?"
- "Tell me about the **chickpea curry**."
- "Let's **cook** the garlic butter pasta." → guided cooking mode.
- "**Next step**." / "previous" / "repeat."
- "Set a **timer** for 10 minutes." / "How's it going?"
- "I'm **done**." (logs it as completed)

Full details: **[Cooking Agent](/docs/cooking)**.

## Questions & live info

Ask anything — weather, news, a quick fact. For live info ("what's the weather
today?") the hub does a single web search and answers.

## Tips

- One wake per command; wait for the reply before the next.
- Keep commands natural — it's a model, not a keyword matcher.
- If replies loop or it mishears its own audio, see the beep‑bleed notes in
  **[Troubleshooting](/docs/troubleshooting)**.

---

**Next:** [The App](/docs/app-guide) · [Cooking Agent](/docs/cooking)
