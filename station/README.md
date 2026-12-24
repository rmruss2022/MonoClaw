# 🚂 Station

**Your workstation for everything you're building.**

Station is a managed workspace product built on OpenClaw. It connects to your machine
(filesystem + authenticated Claude CLI), indexes everything you're working on into a
**Digital Brain**, and runs **persona agents** that understand your projects well enough
to actually give you useful, opinionated feedback — like a real teammate would.

> It's your station. What you're doing, everything you're building, in one place.

## Why Station

Most "AI project tools" bolt a chatbot onto a kanban board. Station inverts it:

1. **The Digital Brain** — a unified, retrieval-first index of *you*: projects, docs,
   ideas, specs, branding, marketing — plus links back to source (local files, Drive,
   Asana, Jira). Every agent grounds itself in *your* reality, with citations.
2. **The Persona Engine** — agents that reason like a PM / engineer / reviewer and give
   real critique grounded in your artifacts and your stated taste — not generic tips.
3. **Clients** — web first (works on Windows + Mac), then an RN desktop/macOS app. The UI
   is a skin over the brain + personas.

The hard plumbing (run your Claude CLI, read your filesystem, orchestrate agents) is
provided by **OpenClaw** — Station doesn't rebuild it, it rides on it.

## Repo layout

```
station/
├── brain/          # Phase 1: the Digital Brain — ingest, index, ask (runnable now)
│   └── src/
│       ├── ingest.mjs   # walk a folder → chunk → index
│       ├── search.mjs   # BM25 retrieval over the index
│       ├── ask.mjs      # retrieve + ground your Claude CLI → cited answer
│       └── lib/
├── PRODUCT_SPEC.md
├── ARCHITECTURE.md
├── BRAND.md        # train/locomotive identity direction
└── ROADMAP.md
```

## Quick start

```bash
cd station/brain
# 1. Index folders of your work
node src/ingest.mjs /path/to/your/projects

# 2a. Ask from the terminal, grounded + cited
node src/ask.mjs "what's the positioning for favorly vs openhome?"

# 2b. …or open the web UI (projects sidebar, search, persona modes, cited answers)
npm run serve           # → http://localhost:4576
```

No `npm install` needed — pure Node ESM, zero dependencies. `ask`/the server shell out to
your authenticated `claude` CLI, which is the whole premise: Station uses *your* Claude.

**What works today:** ingest (lockfile/minified noise stripped, correct per-project
labels) · BM25 retrieval with "X vs Y" blending · persona-aware grounded answers
(Answer / PM / Engineer / First-time user) · a local web workspace over all of it.

## Status

Phase 1 (Digital Brain core) — **in progress**. See `ROADMAP.md`.
