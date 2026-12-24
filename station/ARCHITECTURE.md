# Station — Architecture

```
┌──────────────────────────────────────────────────────────────┐
│  CLIENTS                                                       │
│  Web (Windows+Mac)   ·   RN desktop/macOS   ·   mobile later   │
└───────────────┬──────────────────────────────────────────────┘
                │  REST / WS
┌───────────────▼──────────────────────────────────────────────┐
│  STATION SERVICE (Node/TS)                                     │
│  • workspace API (projects, docs, chat threads)                │
│  • Persona Engine (PM / engineer / reviewer rubrics)           │
│  • Brain API (ingest, search, ask)                             │
└───────┬───────────────────────────┬──────────────────────────┘
        │                           │
┌───────▼─────────┐        ┌────────▼───────────────────────────┐
│ DIGITAL BRAIN   │        │ OpenClaw (the runtime)             │
│ • ingest/chunk  │        │ • filesystem (node/file tools)     │
│ • index (BM25   │        │ • user's Claude CLI (reasoning)    │
│   → embeddings) │        │ • agents + cron (self-init loops)  │
│ • retrieve+cite │        │ • connectors host                  │
└───────┬─────────┘        └────────────────────────────────────┘
        │
┌───────▼──────────────────────────────────────────────────────┐
│ SOURCES  local FS · Google Drive · Asana · Jira · Notion      │
└──────────────────────────────────────────────────────────────┘
```

## Current state (Phase 1)
`brain/` is a runnable, zero-dependency Node package:
- `ingest.mjs` — walk folders, chunk text docs, write `data/brain.json`.
- `lib/chunk.mjs` — extraction + overlapping paragraph chunking; skips binaries/`node_modules`.
- `lib/bm25.mjs` — BM25 retrieval (no vector DB needed for v0).
- `search.mjs` — retrieval CLI + reusable `retrieve()`.
- `ask.mjs` — retrieve → ground the user's `claude` CLI → cited answer; persona flag.

## Deliberate choices
- **BM25 before embeddings.** Zero infra, instant, debuggable. Swap in embeddings +
  a vector store (or hybrid) once value is proven — `retrieve()` is the single seam.
- **Claude CLI as the reasoning engine.** Matches the product premise ("uses *your*
  authenticated Claude"); no server-side key management for v0.
- **JSON index on disk.** Portable, inspectable, trivially syncable. Move to SQLite/pgvector
  when corpus size demands it.
- **Graceful degradation.** If the CLI is unavailable, `ask` still returns the grounded
  source chunks so the brain is never useless.

## Near-term evolution
1. Hybrid retrieval (BM25 + embeddings) and multi-subject blending.
2. PDF / docx / image (OCR) extraction → richer ingest.
3. Connectors (Drive/Asana/Jira) writing into the same chunk schema with source links.
4. Persona Engine as a service with rubric files + multimodal artifact input.
5. Station service + web client; then RN desktop.
