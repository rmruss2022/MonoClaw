# Station — Roadmap

## ✅ Phase 0 — Scaffold (done)
- `station/` project created with README, PRODUCT_SPEC, ARCHITECTURE, BRAND.
- Fits the favorly/open-home mono pattern.

## 🟡 Phase 1 — Digital Brain core (in progress)
- [x] Ingest: walk folders → chunk text docs → JSON index (zero deps).
- [x] Retrieval: BM25 search over chunks with scores + source citations.
- [x] Ask: retrieve → ground the user's Claude CLI → cited answer; persona flag.
- [x] Proven on real data (grounded, no hallucination).
- [x] **Ingest hygiene**: skip lockfiles / minified / sourcemaps (dropped ~800
      junk chunks), and label chunks by real project (favorly / open-home) instead
      of a stray sub-path. 3034 → 2230 chunks, correct project attribution.
- [x] **Multi-subject retrieval blending** (`retrieveBlended`): "X vs Y" reserves
      per-subject slots so both sides are represented, not one-side domination.
- [ ] Hybrid retrieval (BM25 + embeddings).
- [ ] PDF / docx / image (OCR) extraction.
- [ ] Incremental re-index (watch mode) instead of full rebuild.

## ⬜ Phase 2 — Persona Engine
- [ ] Rubric files per persona (PM / engineer / reviewer) instead of inline prompts.
- [ ] Multimodal artifact input (screenshots/UI → real reactions).
- [ ] "Your taste" store: capture + retrieve the user's stated preferences / past calls.
- [ ] Self-initiated loops via cron (walk project → flag changes → one strong opinion).

## 🟡 Phase 3 — Station service + web client (started)
- [x] Zero-dep Node web server (`brain/src/server.mjs`) wrapping the brain:
      `GET /api/projects`, `GET /api/search`, `POST /api/ask` (persona-aware).
- [x] On-brand single-page web UI (rail-green/amber, train) — projects sidebar,
      search, persona modes (Answer / PM / Engineer / First-time user), cited
      sources. Works on Windows + Mac via browser. Run: `npm run serve` → :4576.
- [ ] Auth + per-user workspace.
- [ ] Chat threads / history (currently one-shot ask).
- [ ] Migrate to a TS service + proper build when it outgrows a single file.

## ⬜ Phase 4 — Clients + connectors + managed runtime
- [ ] RN desktop / macOS client (deeper filesystem access).
- [ ] Connectors: Google Drive, Asana, Jira, Notion (links back into the brain).
- [ ] Managed OpenClaw-per-user in the cloud; BYO-machine/server option.

## Known next action
Phase 1 hygiene + blending done; Phase 3 web UI stood up (visible product exists).
Next fork: **Phase 2 Persona Engine** (rubric files + multimodal artifact input so it
reacts to real screenshots) vs. deepening Phase 3 (chat threads + auth so it's multi-user).
Lean Phase 2 — the persona critique is the differentiator; the shell now exists to show it.
